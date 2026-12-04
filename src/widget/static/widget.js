// Chat widget (JE3): push-to-talk, chat, bill upload, cost bar, handover card.
// Talks to POST /api/turn (docs/schnittstellen.md, section 6). All text from the
// server goes into the page via textContent, never as HTML.
"use strict";

(() => {
  const API = "/api/turn";
  const MAX_FILE_BYTES = 10 * 1024 * 1024;
  const MAX_RECORD_MS = 60000;
  const MIN_RECORD_MS = 600;

  const T = {
    notice: "Ich bin Pythia, ein KI-Assistent (Prototyp). Ich erkläre Franchise und Selbstbehalt und rechne mit Ihnen nach. Ich gebe keine persönliche Empfehlung. Bitte nennen Sie keine Versichertennummer oder andere Personendaten.",
    chips: [
      "Was ist der Unterschied zwischen Franchise und Selbstbehalt?",
      "Rechnung 1000 Franken, Franchise 300. Was zahle ich?",
      "Welche Franchise empfehlen Sie mir?",
      "Ich möchte mit einer Person sprechen.",
    ],
    you: "Sie",
    bot: "Pythia",
    heard: "Gehört",
    heardMock: "Gehört (Mock)",
    uploaded: "Abrechnung hochgeladen",
    yes: "Ja, stimmt",
    no: "Nein, korrigieren",
    sources: (n) => `Quellen (${n})`,
    calcSource: "Rechner",
    status: {
      answered: ["Quelle geprüft", "tag--ok"],
      clarify: ["Rückfrage", ""],
      refused: ["Keine Personendaten", "tag--stop"],
      handover: ["Übergabe", ""],
      abstained: ["Keine Quelle", "tag--warn"],
      needs_review: ["Nicht bestätigt", "tag--warn"],
    },
    review: "Mindestens ein Zitat steht so nicht in den Quellen. Bitte prüfen Sie die Antwort.",
    error: "Die Antwort konnte nicht erstellt werden. Bitte versuchen Sie es noch einmal.",
    tooBig: "Die Datei ist grösser als 10 MB.",
    notPdf: "Bitte laden Sie die Abrechnung als PDF hoch.",
    noMic: "Das Mikrofon ist hier nicht verfügbar. Bitte schreiben Sie Ihre Frage oder erlauben Sie den Zugriff aufs Mikrofon.",
    tooShort: "Zu kurz. Bitte halten Sie die Taste gedrückt, solange Sie sprechen.",
    recording: (s) => `Aufnahme ${s} s · loslassen zum Senden`,
    pttIdle: "Gedrückt halten und sprechen",
    costs: {
      title: "Ihre Kostenbeteiligung",
      headline: (you, ins) => [`Sie bezahlen `, `CHF ${you}`, ` · Versicherung CHF ${ins}`],
      bill: (c) => `Rechnung CHF ${c}`,
      franchise: "Franchise",
      selbstbehalt: "Selbstbehalt 10 %",
      spital: "Spitalbeitrag",
      insurer: "Versicherung",
      year: "Stand im Kalenderjahr",
      franchiseYear: (used, total) => [`Franchise`, `CHF ${used} von ${total}`],
      sbYear: (used, cap) => [`Selbstbehalt`, `CHF ${used} von max. ${cap}`],
      note: "Vereinfachtes Beispiel nach KVG. Nicht enthalten: Mutterschaft, Prävention und andere Ausnahmen.",
    },
    bill: { total: "Total", note: "Beispielabrechnung (Mock). Personendaten werden nicht angezeigt." },
    handover: {
      offered: "Persönliche Beratung",
      title: "Weiter an",
      contact: "Kontakt",
      hours: "Erreichbar",
      summary: "Zusammenfassung für die Beratung (ohne Personendaten)",
      copy: "Zusammenfassung kopieren",
      copied: "Kopiert",
    },
  };

  // --- DOM helpers ---------------------------------------------------------------
  function el(tag, attrs = {}, children = []) {
    const node = document.createElement(tag);
    for (const [key, value] of Object.entries(attrs)) {
      if (value === undefined || value === null || value === false) continue;
      if (key === "class") node.className = value;
      else if (key === "text") node.textContent = value;
      else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
      else node.setAttribute(key, value === true ? "" : String(value));
    }
    for (const child of [].concat(children)) {
      if (child === null || child === undefined || child === false) continue;
      node.append(child instanceof Node ? child : document.createTextNode(String(child)));
    }
    return node;
  }
  const icon = (name) => el("span", { class: `icon icon--${name}`, "aria-hidden": "true" });
  const chf = (value) => {
    const n = Number(value) || 0;
    const fixed = Math.abs(n % 1) < 0.005 ? n.toFixed(0) : n.toFixed(2);
    return fixed.replace(/\B(?=(\d{3})+(?!\d))/g, "'");
  };

  const $ = (sel) => document.querySelector(sel);
  const log = $("#log");
  const chips = $("#chips");
  const statusLine = $("#status");
  const form = $("#composer");
  const input = $("#text");
  const fileInput = $("#file");
  const ptt = $("#ptt");
  const widget = $("#pythia");
  const launcher = $(".launcher");

  let sessionId = null;
  let busy = false;

  // --- Messages ------------------------------------------------------------------
  function scrollDown() {
    log.scrollTop = log.scrollHeight;
  }

  function addUser(content, label = T.you) {
    const bubble = content instanceof Node ? content : el("div", { class: "bubble", text: content });
    log.append(el("div", { class: "msg msg--user" }, [el("span", { class: "msg__label", text: label }), bubble]));
    scrollDown();
  }

  function addBot(children) {
    const node = el("div", { class: "msg msg--bot" }, [el("span", { class: "msg__label", text: T.bot }), ...children]);
    log.append(node);
    // A long answer (cards) is shown from its start, a short one keeps the log at the bottom.
    if (node.offsetHeight > log.clientHeight - 16) log.scrollTop = node.offsetTop - log.offsetTop - 8;
    else scrollDown();
    return node;
  }

  function typing() {
    return addBot([el("div", { class: "bubble typing", "aria-label": "Pythia antwortet" }, [el("span"), el("span"), el("span")])]);
  }

  function sourcesBlock(citations) {
    if (!citations || !citations.length) return null;
    const items = citations.map((c) =>
      el("li", {}, [
        el("strong", { text: c.source && c.source.startsWith("calc") ? T.calcSource : documentName(c.source) }),
        c.location && !c.source.startsWith("calc") ? `, ${c.location}` : "",
        c.quote ? el("q", { text: c.quote }) : null,
      ]),
    );
    return el("details", { class: "sources" }, [el("summary", { text: T.sources(citations.length) }), el("ul", {}, items)]);
  }

  function documentName(source) {
    const file = String(source || "").split("#")[0];
    if (file.startsWith("kvg_kostenbeteiligung_de")) return "Kostenbeteiligung KVG (BAG, paraphrasiert)";
    if (file.startsWith("kvg_participation_fr")) return "Participation aux coûts LAMal (OFSP, paraphrasé)";
    return file;
  }

  function billCard(bill) {
    const rows = bill.positions.map((p) => el("tr", {}, [el("td", { text: p.label }), el("td", { text: `CHF ${chf(p.amount)}` })]));
    return el("section", { class: "card bill", "aria-label": bill.title }, [
      el("h3", {}, [icon("doc"), bill.title]),
      el("table", {}, [
        el("tbody", {}, rows),
        el("tfoot", {}, [el("tr", {}, [el("td", { text: T.bill.total }), el("td", { text: `CHF ${chf(bill.total)}` })])]),
      ]),
      bill.mock ? el("p", { class: "card__note", text: T.bill.note }) : null,
    ]);
  }

  function costCard(calc) {
    const C = T.costs;
    const parts = [
      ["franchise", C.franchise, calc.franchise_part],
      ["selbstbehalt", C.selbstbehalt, calc.selbstbehalt_part],
      ["spital", C.spital, calc.spitalbeitrag_part],
      ["insurer", C.insurer, calc.insurer_total],
    ].filter(([key, , value]) => key === "insurer" || value > 0);
    const total = Math.max(calc.costs, 0.01);
    const bar = el("div", { class: "costbar__bar", "aria-hidden": "true" },
      parts.filter(([, , v]) => v > 0).map(([key, , value]) =>
        el("span", { class: `costbar__seg seg--${key}`, style: `flex: ${value / total} 0 0` })));
    const legend = el("ul", { class: "costbar__legend" }, parts.map(([key, label, value]) =>
      el("li", {}, [el("span", { class: `swatch seg--${key}`, "aria-hidden": "true" }), label,
        el("span", { class: "amount", text: `CHF ${chf(value)}` })])));
    const [h1, h2, h3] = C.headline(chf(calc.customer_total), chf(calc.insurer_total));

    const year = [];
    if (calc.franchise !== undefined) {
      const usedF = (calc.franchise_used_before || 0) + calc.franchise_part;
      const [label, value] = C.franchiseYear(chf(usedF), chf(calc.franchise));
      year.push(meterRow(label, value, calc.franchise ? usedF / calc.franchise : 1));
    }
    if (calc.selbstbehalt_cap !== undefined) {
      const usedS = (calc.selbstbehalt_used_before || 0) + calc.selbstbehalt_part;
      const [label, value] = C.sbYear(chf(usedS), chf(calc.selbstbehalt_cap));
      year.push(meterRow(label, value, usedS / calc.selbstbehalt_cap));
    }
    return el("section", { class: "card costbar", "aria-label": C.title }, [
      el("h3", { text: C.title }),
      el("p", { class: "costbar__headline" }, [h1, el("strong", { text: h2 }), h3]),
      el("p", { class: "card__note", text: C.bill(chf(calc.costs)) }),
      bar,
      legend,
      year.length ? el("div", { class: "costbar__year", "aria-label": C.year }, [el("strong", { text: C.year }), ...year]) : null,
      el("p", { class: "card__note", text: C.note }),
    ]);
  }

  function meterRow(label, value, ratio) {
    const pct = Math.round(Math.min(Math.max(ratio, 0), 1) * 100);
    return el("div", {}, [
      el("p", {}, [el("span", { text: label }), el("span", { text: value })]),
      el("div", { class: "meter", role: "img", "aria-label": `${label}: ${value}` }, [el("span", { style: `width:${pct}%` })]),
    ]);
  }

  function handoverCard(h) {
    const H = T.handover;
    const copyBtn = el("button", { class: "btn btn--secondary", type: "button", text: H.copy });
    copyBtn.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(h.summary);
        copyBtn.textContent = H.copied;
      } catch {
        copyBtn.disabled = true;
      }
    });
    return el("section", { class: "card handover", "aria-label": h.title }, [
      el("h3", {}, [icon("person"), h.offered ? `${H.offered}: ${h.title}` : `${H.title} ${h.title}`]),
      el("p", { text: h.reason }),
      el("dl", {}, [el("dt", { text: H.contact }), el("dd", { text: h.contact }), el("dt", { text: H.hours }), el("dd", { text: h.hours })]),
      el("p", { class: "card__note", text: H.summary }),
      el("p", { class: "handover__summary", text: h.summary }),
      copyBtn,
    ]);
  }

  function render(result) {
    const [label, cls] = T.status[result.status] || [result.status, ""];
    const tags = [el("span", { class: `tag ${cls}`, text: label })];
    if (result.meta && result.meta.backend === "mock") tags.push(el("span", { class: "tag", text: "Mock" }));
    const children = [el("div", { class: "msg__tags" }, tags)];
    if (result.status === "needs_review") children.push(el("div", { class: "review", role: "note" }, [icon("warn"), T.review]));
    if (result.bill) children.push(billCard(result.bill));
    children.push(el("div", { class: "bubble", text: result.answer }));
    if (result.calc) children.push(costCard(result.calc));
    if (result.handover) children.push(handoverCard(result.handover));
    children.push(sourcesBlock(result.citations));
    if (result.needs_confirmation) {
      children.push(el("div", { class: "quick" }, [
        el("button", { class: "btn", type: "button", text: T.yes, onclick: (e) => quickReply(e, "Ja") }),
        el("button", { class: "btn btn--secondary", type: "button", text: T.no, onclick: (e) => quickReply(e, "Nein") }),
      ]));
    }
    addBot(children);
  }

  function quickReply(event, text) {
    event.currentTarget.parentElement.remove();
    sendText(text);
  }

  // --- Requests ------------------------------------------------------------------
  async function send(payload) {
    if (busy) return;
    setBusy(true);
    statusLine.textContent = "";
    const pending = typing();
    try {
      const response = await fetch(API, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: sessionId, ...payload }),
      });
      const data = await response.json().catch(() => ({}));
      pending.remove();
      if (!response.ok) throw new Error(data.error || response.status);
      sessionId = data.session_id || sessionId;
      if (data.transcript) addUser(data.transcript.text, data.transcript.model === "mock" ? T.heardMock : T.heard);
      render(data);
    } catch (err) {
      pending.remove();
      console.warn("turn failed", err);
      statusLine.textContent = T.error;
    } finally {
      setBusy(false);
    }
  }

  function setBusy(value) {
    busy = value;
    for (const node of widget.querySelectorAll(".composer button, .chip")) node.disabled = value;
    ptt.disabled = value && !recorder;
  }

  function sendText(text) {
    const clean = text.trim();
    if (!clean || busy) return;
    chips.replaceChildren();
    addUser(clean);
    send({ text: clean });
  }

  function toBase64(blob) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result).split(",")[1] || "");
      reader.onerror = () => reject(reader.error);
      reader.readAsDataURL(blob);
    });
  }

  // --- Text input ----------------------------------------------------------------
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const text = input.value;
    input.value = "";
    autosize();
    sendText(text);
  });
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      form.requestSubmit();
    }
  });
  function autosize() {
    input.style.height = "auto";
    input.style.height = `${Math.min(input.scrollHeight, 128)}px`;
  }
  input.addEventListener("input", autosize);

  // --- Upload --------------------------------------------------------------------
  widget.querySelector('[data-action="upload"]').addEventListener("click", () => fileInput.click());
  fileInput.addEventListener("change", async () => {
    const file = fileInput.files && fileInput.files[0];
    fileInput.value = "";
    if (!file || busy) return;
    if (file.size > MAX_FILE_BYTES) return void (statusLine.textContent = T.tooBig);
    if (!/\.pdf$/i.test(file.name) && file.type !== "application/pdf") return void (statusLine.textContent = T.notPdf);
    chips.replaceChildren();
    addUser(el("div", { class: "bubble bubble--file" }, [icon("doc"), file.name]), T.uploaded);
    const b64 = await toBase64(file);
    send({ file: { b64, name: file.name, mime: file.type || "application/pdf" } });
  });

  // --- Push-to-talk ----------------------------------------------------------------
  let recorder = null;
  let stream = null;
  let chunks = [];
  let startedAt = 0;
  let timer = null;

  function pickMime() {
    if (!window.MediaRecorder) return "";
    for (const type of ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg"]) {
      if (MediaRecorder.isTypeSupported(type)) return type;
    }
    return "";
  }

  async function startRecording() {
    if (busy || recorder) return;
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || !window.MediaRecorder) {
      statusLine.textContent = T.noMic;
      return;
    }
    statusLine.textContent = "";
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } });
    } catch {
      statusLine.textContent = T.noMic;
      return;
    }
    const mime = pickMime();
    recorder = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
    chunks = [];
    recorder.addEventListener("dataavailable", (e) => e.data.size && chunks.push(e.data));
    recorder.addEventListener("stop", onRecorded);
    recorder.start();
    startedAt = Date.now();
    ptt.setAttribute("aria-pressed", "true");
    updateTimer();
    timer = setInterval(updateTimer, 250);
  }

  function updateTimer() {
    const seconds = Math.floor((Date.now() - startedAt) / 1000);
    ptt.querySelector(".ptt__label").textContent = T.recording(seconds);
    if (Date.now() - startedAt >= MAX_RECORD_MS) stopRecording();
  }

  function stopRecording() {
    if (!recorder) return;
    clearInterval(timer);
    if (recorder.state !== "inactive") recorder.stop();
  }

  async function onRecorded() {
    const duration = Date.now() - startedAt;
    const type = recorder.mimeType || "audio/webm";
    stream.getTracks().forEach((track) => track.stop());
    recorder = null;
    stream = null;
    ptt.setAttribute("aria-pressed", "false");
    ptt.querySelector(".ptt__label").textContent = T.pttIdle;
    const blob = new Blob(chunks, { type });
    chunks = [];
    if (duration < MIN_RECORD_MS || !blob.size) {
      statusLine.textContent = T.tooShort;
      return;
    }
    chips.replaceChildren();
    const b64 = await toBase64(blob);
    send({ audio: { b64, mime: type } });
  }

  ptt.setAttribute("aria-pressed", "false");
  ptt.addEventListener("pointerdown", (event) => {
    if (event.button !== 0) return;
    ptt.setPointerCapture(event.pointerId);
    startRecording();
  });
  for (const type of ["pointerup", "pointercancel", "lostpointercapture"]) ptt.addEventListener(type, stopRecording);
  ptt.addEventListener("contextmenu", (event) => event.preventDefault());
  ptt.addEventListener("keydown", (event) => {
    if ((event.key === " " || event.key === "Enter") && !event.repeat) {
      event.preventDefault();
      startRecording();
    }
  });
  ptt.addEventListener("keyup", (event) => {
    if (event.key === " " || event.key === "Enter") {
      event.preventDefault();
      stopRecording();
    }
  });

  // --- Open, close, reset ------------------------------------------------------------
  function open() {
    widget.hidden = false;
    launcher.hidden = true;
    launcher.setAttribute("aria-expanded", "true");
    input.focus({ preventScroll: true });
  }
  function close() {
    stopRecording();
    widget.hidden = true;
    launcher.hidden = false;
    launcher.setAttribute("aria-expanded", "false");
    launcher.focus();
  }
  function start() {
    log.replaceChildren();
    addBot([el("div", { class: "bubble bubble--notice", text: T.notice })]);
    chips.replaceChildren(...T.chips.map((text) =>
      el("button", { class: "chip", type: "button", text, onclick: () => sendText(text) })));
    statusLine.textContent = "";
  }
  async function reset() {
    if (sessionId) {
      fetch("/api/reset", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ session_id: sessionId }) })
        .catch(() => {});
    }
    sessionId = null;
    start();
  }

  launcher.addEventListener("click", open);
  for (const node of document.querySelectorAll("[data-open-widget]")) node.addEventListener("click", open);
  widget.querySelector('[data-action="close"]').addEventListener("click", close);
  widget.querySelector('[data-action="reset"]').addEventListener("click", reset);
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !widget.hidden) close();
  });

  fetch("/health").then((r) => r.json()).then((h) => {
    $("#backend-tag").textContent = h.backend === "mock" ? "Mock" : "Apertus";
  }).catch(() => {});

  start();
  if (new URLSearchParams(location.search).has("closed")) close();
})();
