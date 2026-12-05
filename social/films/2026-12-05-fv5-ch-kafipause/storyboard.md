2026-12-05, round FV5-CH. DRAFT storyboard for Gustav's review. **Not approved. Nothing is scheduled, posted or published.**

# FV5-CH "Kafipause": storyboard, sound and render

FV5 "Fika" (PR #309) with the on-screen text in Swiss standard German, made with the same tools as FV2–FV5 (PR #158):
one HTML page drawn frame by frame (`source/film.html`, FV5's page with the German text), `source/render.js` (FV5's
renderer: Playwright's Chromium, one screenshot per frame, ffmpeg; plus a `--cover` mode), FV5's synthesized sound
unchanged (`source/sound.py`, numpy) and ffmpeg `loudnorm`. No paid generation, no samples, no voice.

Changes from FV5 besides the language: scene 1's title is fully visible on the first frame (FV5 faded in from a dark
frame), and its two boxes pop in at 0.6 and 0.9 s; the step pills of scene 4 sit closer together for the longer German
words; the dry-run headline is 84 px on one line; the Kafipause mascot sits 20 px lower under the three-line subtitle;
the cover is drawn by `cover()` instead of taken from a frame.

| File | Format | Length | Size | Loudness |
| --- | --- | --- | --- | --- |
| krusgraph-fv5-ch-kafipause-9x16.mp4 | 1080x1920, 30 fps, H.264 + AAC 192 kb/s | 35.5 s | 7.0 MB | -12.9 LUFS integrated, peak -0.9 dBFS |
| cover-9x16.jpg | 1080x1920; mark, "Krusgraph", "Kafipause.", subtitle, krusgraph.com and mascots between y 300 and 1500 (inside the middle 3:4 crop, y 240 to 1680) | | | |

## Scene by scene (total 35.5 s, the same times as FV5)

| # | Time | Text on screen | Sound |
| --- | --- | --- | --- |
| 1 | 0.0–3.6 s | "Alpha AG, Innendienst" / "Welchem Kunden wurde welcher **Termin zugesagt?**" (on frame 0) / CRM: Kunden / ERP: Aufträge, zugesagte Liefertermine | Pad, A minor |
| 2 | 3.6–7.0 s | "Beides liegt schon in **Fabric.**" / "Von Ihrem Team gespiegelt oder geladen. Krusgraph liest die Tabellen in Fabric und greift nicht auf das CRM oder das ERP zu." / sales_lh: customers *aus dem CRM*, sales_orders *aus dem ERP*, order_lines *aus dem ERP* | Pad, F |
| 3 | 7.0–11.4 s | "Einfach fragen." / "Ihre Frage…" then typed "Ein Power BI-Bericht: Kunde, Auftrag, zugesagter Liefertermin." | Kick and arpeggio; typing ticks 8.0–10.1 s; tap at 10.45 s |
| 4 | 11.4–17.2 s | "Krusgraph findet die **Tabellen.**" / "Gefunden in sales_lh: customers, sales_orders, order_lines." / "Jeder Auftrag ist über customer_id mit seinem Kunden verknüpft. An den Zeilen geprüft." / Ihre Daten ✓ Prüfen ✓ Entscheiden ✓ | Hats; ticks at 15.0, 15.5, 16.0 s |
| 5 | 17.2–22.6 s | "Zuerst ein **Probelauf.**" / "Noch wird nichts erstellt." / "Mit Ihrem Ja erstellt Krusgraph:" / Pipeline, läuft einmal: alpha_orders / Semantisches Modell: Alpha Aufträge / Power BI-Bericht: Zugesagte Termine / Namen ändern, Ja, erstellen / "Ja, erstellen." | Pad; tap at 21.1 s |
| 6 | 22.6–26.0 s | "**Kafipause.**" / "Inzwischen baut Krusgraph in Ihrem Fabric-Arbeitsbereich, mit Ihrer eigenen Anmeldung." | Drums stop; soft arpeggio; cup clink at 23.0 s |
| 7 | 26.0–31.0 s | "Zurück. **Fertig.**" / Datenpipeline: erstellt, einmal gelaufen / Semantisches Modell: Ihr Datenprodukt / Power BI-Bericht: Zugesagte Termine / Kunde, Auftrag, Zugesagt: Beta AG 10021 12. Dez., Gamma AG 10022 15. Dez., Delta AG 10023 19. Dez. / "Zurückgelesen und mit dem Probelauf verglichen." | Whoosh and boom at 26.0 s; ticks at 27.4, 27.7, 28.0 s |
| 8 | 31.0–35.5 s | "Krusgraph" / "Fragen. Namen prüfen. Ja sagen." / krusgraph.com / fine print / "Gerade genug Klicks." / last "**Gäbig.**" (33.4 s) | F to C; chime on "Gäbig."; fade out |

Fine print: "Demo mit synthetischen Daten; Alpha AG und ihre Kunden sind erfunden. Krusgraph ist unabhängig und nicht
mit Microsoft verbunden."

## Gates

| Gate | Result |
| --- | --- |
| First frame | Frame 0 extracted from the MP4 and looked at: the finished title card ("Alpha AG, Innendienst" and the question) on the dark background, not empty or white |
| Cover | Looked at with the 1080x1440 middle crop drawn on it: every line of text and the mascots inside the crop |
| Safe area | Text and cards between y 300 and 1500 and x 60 to 1020, as FV5 |
| Frames looked at | Contact sheet every 1 s and stills at 0, 2.5, 6, 10.3, 16, 21.5, 24.5, 30 and 35 s. Not watched on a phone yet |
| Swiss spelling | No sharp s (Eszett, U+00DF) in any file of this folder (grep) |
| Wording | `tools/docs_lint.py` covers only English, on the site and docs, so the German text was checked by grep on every file of this folder for the English banned words and their German counterparts (bewährt, bewiesen, nachgewiesen, integriert, zusammen mit, gemeinsam mit, sicherer, zertifiziert, Partner, offiziell, empfohlen, schneller, spart, Einsparung, Kosten, Minuten, Sekunden, Stunden, garantiert): none. No time, number, saving or comparison claimed; no customer, person or employer; no Microsoft partnership or certification; no Claude mention |
| Logos | None, as FV5 |
| Sound | FV5's, unchanged; **nobody has listened to it yet**, it was only measured |

## Render again

From the repository root, with Playwright's Chromium and ffmpeg:

```bash
D=social/films/2026-12-05-fv5-ch-kafipause
node $D/source/render.js silent.mp4
python3 $D/source/sound.py sound.wav
ffmpeg -y -i silent.mp4 -i sound.wav -filter_complex "[1]loudnorm=I=-14:TP=-1.5:LRA=11[a]" -map 0:v -map "[a]" -c:v copy -c:a aac -b:a 192k -shortest $D/krusgraph-fv5-ch-kafipause-9x16.mp4
node $D/source/render.js cover.png --cover
ffmpeg -y -i cover.png -q:v 3 $D/cover-9x16.jpg
```
