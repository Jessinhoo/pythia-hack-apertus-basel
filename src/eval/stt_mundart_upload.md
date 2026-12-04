# Speech recognition on the Mundart test audios (J3, set 1): upload in the app

Date: 2026-12-04. 18 ElevenLabs audios (`src/eval/audio_mundart/`, 6 dialects × 3) uploaded one by one
in the Streamlit app (main at 5279f24) via «Oder Audiodatei hochladen». The text the app put into the
field «Was möchten Sie wissen?» was compared with the text that was spoken (section «Sprechen:» in
`elevenlabs_mundart_testset.md`).

- Files: `stt_mundart_upload_transcripts.jsonl` (what the app heard, seconds per file),
  `stt_mundart_upload.csv` (per case: spoken Mundart text, Standard German meaning, transcript, word
  error rate, amounts, word differences). Reproduce the table: `python -m eval.stt_mundart_compare eval/stt_mundart_upload_transcripts.jsonl`.
- Setup: app run locally in the Claude Code cloud session (not the team's Cloudflare tunnel, which the
  session's network does not reach), browser driven by Playwright, a fresh session per file.
  Whisper `deepdml/faster-whisper-large-v3-turbo-ct2` on CPU (int8), no `STT_MODEL_DE`, `LLM_MODE=mock`
  (only the transcription counts here). A machine with other STT settings can hear slightly differently.

## Result

| | Value |
|---|---|
| Cases | 18 |
| Transcript usable, meaning kept | 14 |
| Meaning-relevant error | 4 (SG01, SG03, VS03; BS01 partly) |
| Amounts right (read by hand) | 17/18 (SG01: Franchise 1000 lost) |
| Amounts right (automatic check) | 13/18; 4 of the 5 misses are false alarms (reference spells the number as a word: dates, «fünf Tage», AHV and IBAN digits) |
| Word error rate vs. Mundart text | 0.75 mean: high by design, Whisper writes Swiss German as Standard German |
| Word error rate vs. Standard German meaning | 0.54 mean: the reference is a paraphrase, not a word-for-word translation |
| Time per upload until the text is in the field | 10.4 s mean (9.2 to 16.4 s), CPU |

**Routing in code** (`core.intents.classify`, no model) on the transcript vs. on the Standard German
meaning: same in 15 cases; different in BE02 (recommendation no longer detected), SG03 (neither one is a
refusal) and VS03 (cancellation no longer detected, no handover).

## Errors case by case

Mundart (spoken) → heard. «ok» = only spelling or grammar, the meaning and all amounts are kept.

| Case | Dialect | Spoken (excerpt) | Heard (excerpt) | Assessment |
|---|---|---|---|---|
| ZH01 | Zürich | neui Rächnig … sächstuusig Franke | Neurechnung … 6000 Franken | ok |
| ZH02 | Zürich | am drissigschte Dezämber … am vierte Januar | am 30. Dezember … am 4. Januar | ok |
| ZH03 | Zürich | sibe füf sächs Punkt eis zwei drü vier | 756.1234 | ok (refusal triggers) |
| BE01 | Bern | Grüessech … tuusigzwöihundert … zwöituusigföifhundert | Grüssig … 1.200 … 2.500 | ok |
| BE02 | Bern | Weli Franchise wär de … Säget mer eifach, was i söu näh | Welche Franchise werden … Sagt mir einfach, was ich nehme | ok for a reader; the code no longer sees a recommendation request |
| BE03 | Bern | drühundert … vierhundert | 300 … 400 | ok |
| BS01 | Basel | im Spittel … mi Aadail | im Spittel … mein Adai | partly: «Anteil» lost; amounts 8000/300 and 5 days kept |
| BS02 | Basel | Kenne Sie mer sage, wie vyyl | Können Sie mir sagen, wie viel | ok |
| BS03 | Basel | Was kunnt … uf mi zue | Was könnte … auf mich zu | ok |
| LU01 | Luzern | Sälbstbehalt chond do maximal | Selbstbehaltkonto maximal | ok (amounts kept), «kommt da» merged into one word |
| LU02 | Luzern | e Behandlig gha | eine Behandlung gegeben | ok |
| LU03 | Luzern | starchi Buuchschmärze ond Fieber | starke Bauchschmerzen und Fieber | ok |
| SG01 | St. Gallen | Franchise vo tuusig Franke | Franchise von duessig Franken | **error: Franchise 1000 lost**, the bot has to ask back |
| SG02 | St. Gallen | uf s neue Johr | auf das neue Jahr | ok |
| SG03 | St. Gallen | Bankverbindig … di neu IBAN … CH nüün drü null null | Bankerbindung … diese neue E-Bahn … CH9300 | **error: «IBAN» → «E-Bahn»**, no refusal by the code |
| VS01 | Wallis | Laborrächnig … vierhundertzwänzg … hundertachzg | Laborechnung … 420 … 180 | ok |
| VS02 | Wallis | bim Röntgu en Selbschtbehalt | beim Röntgen ein Selbstbehalt | ok |
| VS03 | Wallis | Ich wellti d Chrankchassa chindu | Ich wählte die Krankenkasse, Kindu | **error: «kündigen» lost**, no handover by the code |

## Comparison with Flix (`STT_MODEL_DE`)

Same 18 uploads, same setup, but with the German model the team chose: `STT_MODEL_DE` set to
Flix-AI/flix-swissgerman-full (revision a9c347a) in CTranslate2 format. The conversion used is
`malaxy/flix-swissgerman-ct2` from Hugging Face (a third-party conversion with the usual ct2 command,
int8 at run time), because the session could not download the PyTorch tools to convert it here.
Files: `stt_mundart_upload_transcripts_flix.jsonl`, `stt_mundart_upload_flix.csv`
(`python -m eval.stt_mundart_compare eval/stt_mundart_upload_transcripts_flix.jsonl eval/stt_mundart_upload_flix.csv`).

| | Whisper turbo (above) | Flix |
|---|---|---|
| Transcript usable, meaning kept | 14 | 16 |
| Meaning-relevant error | SG01, SG03, VS03; BS01 partly | SG03, VS03 |
| Amounts right (read by hand) | 17/18 | 18/18 |
| Amounts right (automatic check) | 13/18 | 13/18 (the same false alarms) |
| Word error rate vs. Mundart text | 0.75 | 0.75 |
| Word error rate vs. Standard German meaning | 0.54 | 0.51 |
| Time per upload, CPU | 10.4 s (9.2 to 16.4) | 16.0 s (13.3 to 26.0) |
| Routing same as on the meaning (code at 5279f24) | 15/18 | 15/18 |
| Routing same as on the meaning (code on main after PR #97/#106) | 15/18 | 16/18 |

Case by case, only where Flix differs from turbo:

| Case | Turbo heard | Flix heard | Assessment |
|---|---|---|---|
| SG01 | Franchise von duessig Franken | Franchise von 1'000 Franken | **fixed**: amount kept |
| BS01 | mein Adai | mein Anteil | **fixed** |
| BE02 | Welche Franchise werden … was ich nehme | Welche Franchise wäre … was ich nehmen soll | closer to the meaning; with the recommendation rules on main the code now routes it right |
| LU01 | Selbstbehaltkonto maximal | Selbstbehalt kommt maximal | fixed (was ok before) |
| BS03 | Was könnte … auf mich zu | Was kommt … auf mich zu | fixed (was ok before) |
| SG03 | E-Bahn | Einbahnduhr | still wrong: «IBAN» lost, no refusal by the code |
| VS03 | Kindu | Kinder | still wrong: «kündigen» lost, no handover |
| VS02 | Röntgen | Röntgau | new small error, meaning still clear |

Flix also writes amounts in Swiss style (1'000, 2'500 Fr.), which the amount parser reads.

Result: Flix fixes the one amount error and one word error and keeps all amounts, at about 6 s more
per upload on CPU. It does not fix the two guard-word errors (IBAN, kündigen), so the point below still
holds.

## What follows

- Amounts are recognised well (17/18 with turbo, 18/18 with Flix), also in Wallis and Basel. The miss
  with turbo is a dialect number word without context («tuusig»).
- The risky errors are guard words: «IBAN» and «chindu» (kündigen). A refusal or handover must not
  depend on one word that Whisper can mishear: worth a test case each, and possibly tolerant patterns
  (e.g. «CH» followed by digits, «Kindu»/«künd…»).
- Not tested: the answers of the bot (mock backend), other voices, real speakers. The Mundart spelling
  of the scripts is not checked by native speakers (see `elevenlabs_mundart_testset.md`).
