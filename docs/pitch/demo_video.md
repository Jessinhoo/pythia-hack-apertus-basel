# Demo video: screen recording of the real app, voice-over by Jack

Goal from the audit (04.12.): a real screen recording with sound, at most 2 minutes, that shows the
read-back («Rückfrage»), the answer to a recommendation question («Empfehlung») and the handover
(«Übergabe»). Jack speaks the voice-over. This replaces the earlier plan with mock-up screens and
cloned voices.

## 1. Record the screen (about 3 minutes including warm-up)

On the machine that runs the demo, with the real backend (Apertus on CSCS, `LLM_MODE=remote`) and Flix
as `STT_MODEL_DE`:

```bash
./src/scripts/run_demo.sh
```

In a second terminal:

```bash
node docs/pitch/record_demo.js http://127.0.0.1:8501
```

- Writes `demo_recording/demo.webm` (1440×900, no sound) and `demo_recording/markers.json` (seconds from
  the start for each step). `demo_recording/` is gitignored.
- Before recording, the script uploads the audio once without recording, so Flix is loaded (the first
  German audio takes about a minute on CPU).
- Default question: `src/eval/audio_mundart/BE01_S030.mp3`, Lea in Bernese German, synthetic voice
  (ElevenLabs): «Grüessech. D Lea het scho tuusigzwöihundert Franke Franchise zaut, ihri Franchise isch
  zwöituusigföifhundert. Itz isch e Rächnig über zwöituusig Franke cho. Was mues si da zale?»
  Own recording instead (better: a real voice): pass it as second argument,
  `node docs/pitch/record_demo.js http://127.0.0.1:8501 /path/to/question.m4a`. Then adapt the
  sentence about the amounts in the voice-over.
- Check before using it: the tag above the answers must name Apertus, not «Mock». A recording with
  the mock backend must not be shown as the demo (sheet rule 8).

What the recording shows (test run in the cloud session, mock backend, Flix on CPU, 66 s):

| Step (`markers.json`) | Test run | On screen |
|---|---|---|
| `start` | 0:02 | App start page |
| `audio_uploaded` | 0:05 | Audio is uploaded, Flix transcribes |
| `read_back_shown` | 0:24 | Transcript in the field, «Ich habe verstanden: Rechnung 2'000 Franken, Franchise 2'500 Franken, bereits bezahlte Franchise 1'200 Franken. Stimmt das?» |
| `answer_1_shown` | 0:29 | After «Ja, rechnen»: CHF 1'370, cost bar |
| `calculation_open` | 0:37 | «So rechne ich» opened, source below |
| `answer_2_shown` | 0:46 | «Weli Franchise sött ich näh?»: factors, priminfo.admin.ch, CSS customer centre, no recommendation |
| `answer_3_shown` | 1:00 | «Ich möchte meine Krankenkasse kündigen …»: handover to the customer service centre |
| `end` | 1:06 | |

Times differ on another machine; take them from `markers.json`.

## 2. Voice-over (Jack, German, about 160 words)

Read along while `demo.webm` plays. Each block starts at the step named on the left.

| From | Text |
|---|---|
| `start` | Lea, 26, hat ihre erste Abrechnung bekommen. Es ist Abend, der Kundendienst ist zu. Sie fragt Pythia, auf Berndeutsch. |
| `audio_uploaded` | Die Spracherkennung Flix ist ein offenes Modell für Schweizerdeutsch und läuft auf unserem eigenen Server. Sie schreibt den Dialekt auf Hochdeutsch, aus Zahlwörtern werden Ziffern. |
| `read_back_shown` | Bevor gerechnet wird, fragt Pythia nach: Habe ich die Beträge richtig verstanden? Lea bestätigt. |
| `answer_1_shown` | Apertus liest die Beträge, gerechnet wird im Code: 1'300 Franken Franchise, dazu 10 Prozent Selbstbehalt auf 700 Franken. Total 1'370 Franken, mit Rechenweg und Quelle zum Nachprüfen. |
| `answer_2_shown` (start of typing, about 8 s earlier) | Fragt Lea, welche Franchise sie nehmen soll, empfiehlt Pythia nichts. Sie nennt die Punkte für den Entscheid und den nächsten Schritt: den Prämienvergleich des Bundes und die Beratung der CSS. |
| `answer_3_shown` (start of typing, about 10 s earlier) | Was Pythia nicht darf, gibt sie ab. Eine Kündigung geht an das Kundenservice-Center, mit Nummer und Öffnungszeiten. |
| `end` | Pythia: verständlich, nachprüfbar, in der Schweiz. Gebaut auf Apertus. |

If Jack needs longer than the recording, hold the last frame (step 3 adds 5 s).

Note to show on screen (or in the video description): «Frage mit synthetischer Stimme (ElevenLabs),
Antworten live aus der App» (drop the first part if the question is a real recording).

## 3. Put picture and sound together

Record the voice-over as `voice.m4a` (phone or Mac, quiet room), then:

```bash
ffmpeg -i demo_recording/demo.webm -i voice.m4a -vf "tpad=stop_mode=clone:stop_duration=5" -c:v libx264 -pix_fmt yuv420p -c:a aac -shortest Pythia_Demo.mp4
```

Check: at most 2:00, sound in sync with the steps, no «Mock» tag, no personal data on screen. Upload to
the Drive folder for the demo video, not to the public repo.
