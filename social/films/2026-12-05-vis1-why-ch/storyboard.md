2026-12-05, round VIS1. DRAFT for the founder's review. **Not approved. Nothing is scheduled, posted or published.**

# VIS1 "Why" (Swiss standard German): storyboard, sound and render

Made with the tools of FV2–FV5 (PR #158, PR #309): one HTML page drawn frame by frame, Playwright's Chromium taking one screenshot per frame, ffmpeg, a synthesized sound (numpy, no samples) and ffmpeg `loudnorm`. The source is shared by the nine films of the round: `../2026-12-05-vis1-source/` (`film.html`, `texts.js` with every word per language, `timings.py`, `sound.py`, `mix_vo.py`, `render.js`, `build.sh`, `icons/`).

White theme: a light grey-white background, system sans-serif (Segoe UI where it is installed, otherwise Inter, SIL OFL; rendered here with Inter), white rounded cards with soft shadows, one blue accent. OneLake is on the left of the flow strip and the flow goes right.

| File | Format | Length | Size | Loudness |
| --- | --- | --- | --- | --- |
| krusgraph-vis1-why-ch-9x16-vo.mp4 | 1080x1920, 30 fps, H.264 + AAC 192 kb/s, AI voice | 34.4 s | 3.0 MB | -15.8 LUFS integrated, true peak -1.7 dBTP |
| krusgraph-vis1-why-ch-9x16.mp4 (no voice, same picture and texts) | 1080x1920, 30 fps, H.264 + AAC 192 kb/s | 34.4 s | 3.0 MB | -16.0 LUFS integrated, true peak -1.8 dBTP |
| cover-9x16.jpg | 1080x1920; mark, title, subtitle, flow strip and krusgraph.com between y 300 and 1500 (inside the middle 3:4 area, y 240 to 1680) | | | |
| krusgraph-vis1-why-ch.de.vtt | WebVTT of the spoken text, 8 cues | | | |
| vo-ch.mp3 | the voice as generated (take 1) | 24.0 s | | |

## Scene by scene (total 34.4 s)

| # | Time | Text on screen | Flow strip | Sound |
| --- | --- | --- | --- | --- |
| 1 | 0.0–3.2 s | Wo werden Berichte falsch? / Bericht · Alpha AG / Umsatz / Summe 1’200 / ? | Bericht highlighted | Pad, arpeggio; tick at 1.2 s |
| 2 | 3.2–7.0 s | Oft an den Verknüpfungen zwischen Tabellen. / Lakehouse: orders, order_lines / ein Auftrag, mehrere Positionen | Verknüpfungen highlighted | Light kick starts |
| 3 | 7.0–15.5 s | Der Join zählt jeden Auftragswert pro Position. / Aufträge: Auftrag, Wert; 1001 100, 1002 200, 1003 300; Σ 600 / Nach dem Join: 1001 100, 1001 100, 1002 200, 1002 200, 1003 300, 1003 300; Σ 1’200 | Verknüpfungen highlighted | Low tone at 2.5 s |
| 4 | 15.5–20.0 s | Die Summe verdoppelt sich. / Und sieht immer noch wie eine Zahl aus. / 600 in den Aufträgen / 1’200 im Bericht | Bericht highlighted | Low tone at 1.1 s |
| 5 | 20.0–26.6 s | Jeder Vorschlag: kontrollierbar, mit Regel. / Verknüpfung: order_lines.order_id → orders / Regel R1 / 6 von 6 Positionen finden ihren Auftrag / Der Auftragswert liegt auf dem Auftrag: vor dem Join summieren. | Verknüpfungen highlighted | Tick at 2.8 s |
| 6 | 26.6–30.0 s | Und ein Mensch entscheidet. / Ablehnen / Annehmen | Verknüpfungen highlighted | Tap at 1.5 s, tick at 1.9 s |
| 7 | 30.0–34.4 s | Krusgraph / Zählen, bevor summiert wird. / Erst zählen. Dann bauen. / krusgraph.com / Illustration mit synthetischen Daten; Alpha AG ist erfunden. Krusgraph ist unabhängig und nicht mit Microsoft verbunden. / (voiced version only) Stimme KI-generiert. | hidden | Chime; fade out |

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
