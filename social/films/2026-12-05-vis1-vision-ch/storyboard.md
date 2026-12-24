2026-12-05, round VIS1. DRAFT for the founder's review. **Not approved. Nothing is scheduled, posted or published.**

# VIS1 "Vision" (Swiss standard German): storyboard, sound and render

Made with the tools of FV2–FV5 (PR #158, PR #309): one HTML page drawn frame by frame, Playwright's Chromium taking one screenshot per frame, ffmpeg, a synthesized sound (numpy, no samples) and ffmpeg `loudnorm`. The source is shared by the nine films of the round: `../2026-12-05-vis1-source/` (`film.html`, `texts.js` with every word per language, `timings.py`, `sound.py`, `mix_vo.py`, `render.js`, `build.sh`, `icons/`).

White theme: a light grey-white background, system sans-serif (Segoe UI where it is installed, otherwise Inter, SIL OFL; rendered here with Inter), white rounded cards with soft shadows, one blue accent. OneLake is on the left of the flow strip and the flow goes right.

| File | Format | Length | Size | Loudness |
| --- | --- | --- | --- | --- |
| krusgraph-vis1-vision-ch-9x16-vo.mp4 | 1080x1920, 30 fps, H.264 + AAC 192 kb/s, AI voice | 35.0 s | 3.0 MB | -16.0 LUFS integrated, true peak -1.5 dBTP |
| krusgraph-vis1-vision-ch-9x16.mp4 (no voice, same picture and texts) | 1080x1920, 30 fps, H.264 + AAC 192 kb/s | 35.0 s | 3.0 MB | -15.9 LUFS integrated, true peak -2.0 dBTP |
| cover-9x16.jpg | 1080x1920; mark, title, subtitle, flow strip and krusgraph.com between y 300 and 1500 (inside the middle 3:4 area, y 240 to 1680) | | | |
| krusgraph-vis1-vision-ch.de.vtt | WebVTT of the spoken text, 11 cues | | | |
| vo-ch.mp3 | the voice as generated (take 1) | 24.1 s | | |

## Scene by scene (total 35.0 s)

| # | Time | Text on screen | Flow strip | Sound |
| --- | --- | --- | --- | --- |
| 1 | 0.0–3.2 s | Sie fragen nach einem Bericht. / Alpha AG · Ihre Frage / Ein Bericht: Umsatz pro Kunde. | none highlighted | Pad, arpeggio; tap at 2.0 s |
| 2 | 3.2–7.2 s | Krusgraph liest Ihre Tabellen in OneLake. / OneLake / Lakehouse: customers, orders, order_lines | Lakehouse- Tabellen highlighted | Light kick starts |
| 3 | 7.2–13.7 s | Feste Regeln. An den Zeilen gezählt. / Schlüssel: customers.customer_id / Regel K2 / 1’204 von 1’204 eindeutig / Verknüpfung: orders.customer_id → customers / Regel R1 / 3’480 von 3’480 Zeilen finden ihren Kunden | Verknüpfungen highlighted | Ticks at 2.5 and 4.2 s |
| 4 | 13.7–19.8 s | Zuerst ein Probelauf. / Noch wird nichts erstellt. / Probelauf: würde erstellen / Pipeline: alpha_umsatz / Semantisches Modell: Alpha Umsatz / Bericht: Umsatz pro Kunde | none highlighted |  |
| 5 | 19.8–22.8 s | Sie sagen Ja. / Namen ändern / Ja, erstellen | none highlighted | Tap at 1.2 s |
| 6 | 22.8–30.6 s | Gebaut. Mit dem Probelauf verglichen. / Pipeline · erstellt: alpha_umsatz / Semantisches Modell · erstellt: Alpha Umsatz / Bericht · erstellt: Umsatz pro Kunde / Quittung: 3 von 3 wie im Probelauf | Bericht highlighted | Ticks at 0.8, 1.5, 2.2 s; chime at 3.2 s |
| 7 | 30.6–35.0 s | Krusgraph / Fragen. Kontrollieren. Ja sagen. / Erst zählen. Dann bauen. / krusgraph.com / Illustration mit synthetischen Daten; Alpha AG ist erfunden. Krusgraph ist unabhängig und nicht mit Microsoft verbunden. / (voiced version only) Stimme KI-generiert. | hidden | Chime; fade out |

Scene times inside a scene are counted from its start. The voice starts 0.35 s into its scene; in the voiced version the sound is ducked 11 dB under it. Both versions are set to -16 LUFS integrated, true peak at most -1.5 dBTP (ffmpeg loudnorm, two passes, linear), then encoded as AAC.

## Icons

Microsoft Fabric icons used unchanged for educational purposes; Krusgraph is independent of Microsoft.

The files in `../2026-12-05-vis1-source/icons/` are byte-for-byte copies from the npm package `@fabric-msft/svg-icons@12.0.0` (the version the repository already pins in `workload/Workload/package-lock.json`; nothing was downloaded for this round). They are shown with `<img>`, scaled evenly, never recoloured, cropped, distorted or dimmed, and each stands next to its name in text. Terms: Microsoft Learn, "Microsoft Fabric product, experience, and item icons" (https://learn.microsoft.com/fabric/fundamentals/icons). Microsoft, Microsoft Fabric, OneLake and Power BI are trademarks of the Microsoft group of companies.

| Icon file | Shown as | Where (across the three stories) |
| --- | --- | --- |
| `one_lake_48_color.svg` | OneLake | flow strip, first tile; vision scene 2 |
| `lakehouse_64_item.svg` | Lakehouse | flow strip "Lakehouse tables"; the table cards |
| `pipeline_64_item.svg` | Pipeline | flow strip; vision scenes 4 and 6 |
| `semantic_model_64_item.svg` | Semantic model | flow strip; vision scenes 4 and 6 |
| `report_64_item.svg` | Report | flow strip; vision scenes 4 and 6; why scene 1 |

Drawn for the film, neutral, not Microsoft's: the link glyph ("Verknüpfungen"), the data product box, the file and the compass. The package has no icon for a link between tables or for an open file format. No Microsoft company logo, no logo of SAP, Salesforce, Apache or any other brand; the Krusgraph mark is our own.

## Gates

| Gate | Result |
| --- | --- |
| First frame | Frame 0 extracted from both MP4s and looked at: the finished title card (headline, card and flow strip), not empty or white |
| Cover | Looked at with the 1080x1440 middle area drawn on it: every line of text and the strip inside it |
| Safe area | Text and cards between y 300 and 1500 and x 36 to 1044 |
| Frames looked at | Six frames per film, one per scene; nothing empty, cut off or overlapping. Not watched on a phone |
| Voice | Placed by the word times; each sentence starts and ends inside its own scene (asserted in `mix_vo.py`). Nobody has listened to it |
| Swiss spelling | No sharp s (U+00DF) in any text of this film (grep) |
| Wording | No time, speed, saving or price is claimed and none of the words the round rules ban is used; the direction film says "planned, not built yet" on every scene. `tools/docs_lint.py` covers the English site and docs, so the text here was checked by grep for the banned words and their German and Danish counterparts |
