2026-12-05, round FV5-DE. DRAFT storyboard for the founder's review. **Not approved. Nothing is scheduled, posted or published.**

# FV5-DE "Kaffeepause": storyboard, sound and render

The German (Germany) version of FV5 "Fika" (`social/films/2026-12-05-fv5-fika/`, PR #309), made the same way: FV5's
`source/film.html` with German text and a 1.0 s title card in front, FV5's `source/render.js` (Playwright's Chromium,
one screenshot per frame, ffmpeg), FV5's `source/sound.py` (numpy, no samples) with every cue shifted by the title card
and a soft pad under it, and ffmpeg `loudnorm` with a limiter. No paid generation, no samples, no voice in the silent version (the voiced
version, below, adds an AI voice).

| File | Format | Length | Size | Loudness |
| --- | --- | --- | --- | --- |
| krusgraph-fv5-de-kaffeepause-9x16.mp4 | 1080x1920, 30 fps, H.264 + AAC 192 kb/s | 36.5 s (FV5 35.5 s + 1.0 s title card) | 7.0 MB | -12.9 LUFS integrated, true peak -1.4 dBFS |
| krusgraph-fv5-de-kaffeepause-9x16-vo.mp4 (round FV5-VO) | 1080x1920, 30 fps, H.264 + AAC 192 kb/s, AI voiceover | 36.5 s | 7.2 MB | -16.6 LUFS integrated, true peak -1.3 dBTP |
| cover-9x16.jpg | 1080x1920, frame 0: the title card | | | |

**Frame 0 and the cover.** Frame 0 is the finished title card (mark, "Krusgraph", "Kaffeepause.", a cup, "Ein
Power-BI-Bericht aus Ihren Tabellen in Fabric."), fully drawn, not faded in. It fades out from 0.7 to 1.15 s while
scene 1 comes in. The cover is the same frame; all of its text and the cup lie between y 380 and 1320, inside the
middle 3:4 area (y 240 to 1680) that a 3:4 or 4:5 crop keeps. Checked by extracting frame 0 and the cover and looking
at both.

## Scene by scene (total 36.5 s; times on the film)

| # | Time | Picture | Text on screen | Sound |
| --- | --- | --- | --- | --- |
| 0 | 0.0–1.0 s | Krusgraph mark, a drawn coffee cup | "Krusgraph" / "**Kaffeepause.**" / "Ein Power-BI-Bericht aus Ihren Tabellen in Fabric." | Soft pad, A minor, fading in |
| 1 | 1.0–4.6 s | Two neutral boxes: people icon (CRM), box icon (ERP) | "Alpha GmbH, Auftragsannahme" / "Welchem Kunden wurde welcher **Termin zugesagt?**" / CRM: Kunden / ERP: Aufträge, zugesagte Liefertermine | Pad, A minor |
| 2 | 4.6–8.0 s | Lakehouse card `sales_lh`; three table chips drop in | "Beide liegen schon in **Fabric.**" / "Von Ihrem Team dorthin gespiegelt oder geladen. Krusgraph liest sie in Fabric und holt nichts aus dem CRM oder dem ERP." / customers *aus dem CRM*, sales_orders *aus dem ERP*, order_lines *aus dem ERP* | Pad, F |
| 3 | 8.0–12.4 s | Chat box; the request is typed and sent (tap 11.45 s); three mascots | "Fragen Sie **einfach.**" / "Einen Power-BI-Bericht: Kunde, Auftrag, zugesagter Liefertermin." | Kick and arpeggio; typing ticks; tap |
| 4 | 12.4–18.2 s | Two reply bubbles; three step pills tick | "Krusgraph findet die **Tabellen.**" / "Gefunden in sales_lh: customers, sales_orders, order_lines." / "Jeder Auftrag ist über customer_id mit seinem Kunden verknüpft. An den Zeilen geprüft." / Ihre Daten ✓ Prüfen ✓ Entscheiden ✓ | Hats; three ticks |
| 5 | 18.2–23.6 s | Dry-run card; "Ja, erstellen" tapped at 22.1 s | "Zuerst ein **Probelauf.**" / "Noch wird nichts erstellt." / "Mit Ihrem Ja wird erstellt:" / Pipeline, läuft einmal: alpha_orders / Semantisches Modell: Alpha Aufträge / Power-BI-Bericht: Zugesagte Termine / Namen ändern / Ja, erstellen / bubble "Ja, erstellen." | Pad; tap |
| 6 | 23.6–27.0 s | Coffee cup with steam; builder mascot | "**Kaffeepause.**" / "Währenddessen baut Krusgraph in Ihrem Fabric-Arbeitsbereich, mit Ihrer eigenen Anmeldung." | Drums stop; slow arpeggio; cup clink |
| 7 | 27.0–32.0 s | Three item cards tick; report table (invented customers) | "Zurück. **Fertig.**" / Datenpipeline: erstellt, einmal gelaufen / Semantisches Modell: Ihr Datenprodukt / Power-BI-Bericht: Zugesagte Termine / Kunde, Auftrag, Zugesagt: Beta GmbH 10021 12.12., Gamma GmbH 10022 15.12., Delta GmbH 10023 19.12. / "Zurückgelesen und mit dem Probelauf verglichen." | Whoosh and boom; ticks |
| 8 | 32.0–36.5 s | Mark, two mascots | "Krusgraph" / "Fragen. Namen prüfen. Ja sagen." / "Nicht mehr Klicks als nötig." / last "**Passt.**" (34.4 s) / krusgraph.com / fine print | F to C; chime on "Passt."; fade out |

Fine print: "Demo mit synthetischen Daten; die Alpha GmbH und ihre Kunden sind erfunden. Krusgraph ist unabhängig und
steht in keiner Verbindung zu Microsoft." In the voiced version a fourth line follows: "Stimme KI-generiert." (the block
moved up 35 px, from y 1385 to 1350, so it ends close to where it did).

## Voiceover version (round FV5-VO, 2026-12-05)

`krusgraph-fv5-de-kaffeepause-9x16-vo.mp4` is the same film with an AI voiceover: "Bertil", a synthetic Swedish narrator
voice from the ElevenLabs library reading the German with a Swedish accent on purpose, model eleven_v4
(`source/vo-de.mp3`; see manus.md for what is said where). The silent `krusgraph-fv5-de-kaffeepause-9x16.mp4` is kept
unchanged; `source/film.html` now holds the fine print with "Stimme KI-generiert.", so rendering the silent version
again would show it too.

`source/mix_vo.py` (the same method as FV5-CH) cuts the voice at its pauses (ffmpeg silencedetect, -40 dB, pauses of
0.15 s or more), places one sentence per scene shortly after the scene starts and after the 1.0 s title card, shortens
pauses inside a sentence where it needs the room (scenes 5 and 7) and never changes the tempo. The sound is ducked
11 dB under the voice, and the whole mix is set to about -16 LUFS integrated, true peak at most -1.5 dBFS before AAC
(ffmpeg loudnorm, two passes, linear; measured on the MP4: -16.6 LUFS, -1.3 dBTP). Nobody has listened to it yet; it
was measured, and silencedetect found speech in every scene from 1 to 8.

## Gates

| Gate | Result |
| --- | --- |
| Safe area | Text and cards between y 300 and 1500 and x 60 to 1020 (checked in the page: no text box overflows or ends below 1500); the end-card mascots sit at x 40 and 870 as in FV5 |
| Frames looked at | Contact sheet every 1 s, frame 0, the cover, stills at 2.5, 10.5, 16.5, 20, 22, 25, 28.8, 30.5 and 36.3 s. Not watched on a phone yet |
| Wording | No time, number, saving or comparison; none of bewährt, integriert mit, zusammen mit, sicherer, zertifiziert, Partner; no real customer, person or employer; no Claude mention |
| Cities | Heidelberg and München only in the captions and hashtags; no skyline, landmark or city picture |
| Logos | None. Every icon is drawn for the film; the Krusgraph mark and mascots are our own |
| Sound | Synthesized; **nobody has listened to it yet**, it was only measured |

## Render again

From the repository root, with Playwright's Chromium and ffmpeg:

```bash
D=social/films/2026-12-05-fv5-de-kaffeepause
node $D/source/render.js silent.mp4
python3 $D/source/sound.py sound.wav
ffmpeg -y -i silent.mp4 -i sound.wav -filter_complex "[1]loudnorm=I=-14:TP=-1.5:LRA=11,alimiter=limit=0.8:level=false[a]" -map 0:v -map "[a]" -c:v copy -c:a aac -b:a 192k -ar 48000 -shortest $D/krusgraph-fv5-de-kaffeepause-9x16.mp4
# the voiced version (round FV5-VO)
python3 $D/source/mix_vo.py sound.wav $D/source/vo-de.mp3 mix.wav
ffmpeg -y -i silent.mp4 -i mix.wav -map 0:v -map 1:a -c:v copy -c:a aac -b:a 192k -ar 48000 -shortest $D/krusgraph-fv5-de-kaffeepause-9x16-vo.mp4
ffmpeg -y -ss 0 -i $D/krusgraph-fv5-de-kaffeepause-9x16.mp4 -frames:v 1 -q:v 3 $D/cover-9x16.jpg
```
