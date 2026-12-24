2026-12-06, round VIS2-SV. DRAFT for the founder's review. **Not approved. Nothing is scheduled, posted or published.**

# VIS2-SV "Vision" (Swedish): storyboard, sound and render

Made with the shared source of round VIS1 (`../2026-12-05-vis1-source/`: `film.html`, `texts.js` with every word per language, `timings.py`, `sound.py`, `mix_vo.py`, `render.js`, `build.sh`, `icons/`), to which round VIS2-SV added Swedish (`sv`). Built with `bash social/films/2026-12-05-vis1-source/build.sh vision sv`. The picture, the sound and the mix are the same as in the other languages; only the words and the voice change.

White theme: a light grey-white background, system sans-serif (Segoe UI where it is installed, otherwise Inter, SIL OFL; rendered here with Inter), white rounded cards with soft shadows, one blue accent. OneLake is on the left of the flow strip and the flow goes right.

| File | Format | Length | Size | Loudness |
| --- | --- | --- | --- | --- |
| krusgraph-vis1-vision-sv-9x16-vo.mp4 | 1080x1920, 30 fps, H.264 + AAC 192 kb/s, AI voice | 34.7 s | 2.9 MB | -16.2 LUFS integrated, true peak -1.3 dBTP |
| krusgraph-vis1-vision-sv-9x16.mp4 (no voice, same picture and texts) | 1080x1920, 30 fps, H.264 + AAC 192 kb/s | 34.7 s | 2.9 MB | -15.9 LUFS integrated, true peak -3.1 dBTP |
| cover-9x16.jpg | 1080x1920; mark, title, subtitle, flow strip and krusgraph.com between y 300 and 1500 (inside the middle 3:4 area, y 240 to 1680); the first frame of each MP4 is a finished title card as well | | | |
| krusgraph-vis1-vision-sv.sv.vtt | WebVTT of the spoken text, 8 cues | | | |
| vo-sv.mp3 | the voice as generated (take 1) | 24.5 s | | |

## Scene by scene (total 34.7 s)

| # | Time | Text on screen | Flow strip | Sound |
| --- | --- | --- | --- | --- |
| 1 | 0.0–3.2 s | "Du ber om en rapport." / "Alpha AB · Din fråga" / "En rapport: försäljning per kund." | none highlighted | Pad, arpeggio; tap at 2.0 s |
| 2 | 3.2–7.2 s | "Krusgraph läser dina tabeller i OneLake." / "OneLake" / "Lakehouse: customers, orders, order_lines" | Lakehouse-tabeller highlighted | Light kick starts |
| 3 | 7.2–13.4 s | "Fasta regler. Räknat på raderna." / "Nyckel: customers.customer_id" / "Regel K2" / "1 204 av 1 204 unika" / "Koppling: orders.customer_id → customers" / "Regel R1" / "3 480 av 3 480 rader hittar sin kund" | Kopplingar highlighted | Ticks at 2.5 and 4.2 s |
| 4 | 13.4–19.9 s | "Först en provkörning." / "Inget skapas än." / "Provkörning: skulle skapa" / "Pipeline: alpha_forsaljning" / "Semantisk modell: Alpha Försäljning" / "Rapport: Försäljning per kund" | none highlighted |  |
| 5 | 19.9–22.9 s | "Du säger ja." / "Ändra namn" / "Ja, bygg" | none highlighted | Tap at 1.2 s |
| 6 | 22.9–30.3 s | "Byggt. Jämfört med provkörningen." / "Pipeline · skapad: alpha_forsaljning" / "Semantisk modell · skapad: Alpha Försäljning" / "Rapport · skapad: Försäljning per kund" / "Kvitto: 3 av 3 som i provkörningen" | Rapport highlighted | Ticks at 0.8, 1.5, 2.2 s; chime at 3.2 s |
| 7 | 30.3–34.7 s | "Krusgraph" / "Fråga. Kolla. Säg ja." / "Räkna först. Bygg sedan." / "krusgraph.com" / "Illustration med syntetiska data; Alpha AB är påhittat. Krusgraph är oberoende och inte knutet till Microsoft." / (voiced version only) "Rösten är AI-genererad." | hidden | Chime; fade out |

Scene times inside a scene are counted from its start. The voice starts 0.35 s into its scene; in the voiced version the sound is ducked 11 dB under it. Both versions are set to -16 LUFS integrated, true peak at most -1.5 dBTP (ffmpeg loudnorm, two passes, linear), then encoded as AAC. The tempo of the voice is never changed.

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

Drawn for the film, neutral, not Microsoft's: the link glyph ("Kopplingar"), the data product box, the file and the compass. The package has no icon for a link between tables or for an open file format. No Microsoft company logo, no logo of SAP, Salesforce, Apache or any other brand; the Krusgraph mark is our own.

## Gates

| Gate | Result |
| --- | --- |
| First frame | Frame 0 extracted from both MP4s and looked at: the finished title card (headline, card and flow strip), not empty or white |
| Cover | Looked at: title, subtitle, flow strip and krusgraph.com between y 300 and 1500, inside the middle 3:4 area |
| Safe area | Text and cards between y 300 and 1500 and x 36 to 1044 |
| Frames looked at | Seven frames per film, one per scene (2.8, 6.8, 10.8, 17.0, 22.5, 26.5, 33.9 s) of the voiced version; nothing empty, cut off or overlapping, the Swedish texts fit their cards. Not watched on a phone |
| Voice | Placed by the word times ElevenLabs returned; each sentence starts and ends inside its own scene (asserted in `mix_vo.py`). ffmpeg `silencedetect` (-35 dB, 0.2 s) on the voice track as `mix_vo.py` places it (the sound bed of the mix never drops below -35 dB, so the mix itself cannot show it): speech in every voiced scene (scene 1 0.0-3.2: speech 1.4 s; scene 2 3.2-7.2: speech 2.6 s; scene 3 7.2-13.4: speech 5.1 s; scene 4 13.4-19.9: speech 4.6 s; scene 5 19.9-22.9: speech 1.1 s; scene 6 22.9-30.3: speech 5.9 s). Nobody has listened to it |
| Language | Written in Swedish for Swedish readers, du form; to be read and heard by the founder |
| Wording | No time, speed, saving, cost or price is claimed; no partnership, certification, "proven", "integrated with" or "together with"; no person or employer is named. The direction film says "planerad, inte byggd än" on every scene. `tools/docs_lint.py` covers the English site and docs, so the Swedish text here was checked by grep for the banned words and their Swedish counterparts |
