2026-12-05, round FV5. DRAFT storyboard for the founder's review. **Not approved. Nothing is scheduled, posted or published.**

# FV5 "Fika": storyboard, sound and render

Made in the same format and with the same tools as FV2–FV4 (PR #158, `social/films/2026-11-22-*`): one HTML page drawn
frame by frame (`source/film.html`, FV2's page with this film's scenes), `source/render.js` (FV2's renderer: Playwright's
Chromium, one screenshot per frame, ffmpeg), a sound synthesized with numpy (`source/sound.py`, FV2's instruments) and
ffmpeg `loudnorm`. No paid generation, no samples, no voice.

| File | Format | Length | Size | Loudness |
| --- | --- | --- | --- | --- |
| krusgraph-fv5-fika-9x16.mp4 | 1080x1920, 30 fps, H.264 + AAC 192 kb/s | 35.5 s | 6.8 MB | -12.9 LUFS integrated, true peak -0.9 dBFS |
| cover-9x16.jpg | 1080x1920, the frame at 28.5 s ("Back. Done.", the three items and the report) | | | |

## Scene by scene (total 35.5 s)

| # | Time (length) | Picture | Text on screen | Sound |
| --- | --- | --- | --- | --- |
| 1 | 0.0–3.6 s (3.6) | Dark background with soft glows; two neutral drawn boxes: a people icon (CRM) and a box icon (ERP) | "Alpha AB, order desk" / "Which customer was promised **which date?**" / CRM: customers / ERP: orders, promised delivery dates | Pad, A minor |
| 2 | 3.6–7.0 s (3.4) | A drawn lakehouse card `sales_lh` (cylinder icon); three table chips drop in: customers *from CRM*, sales_orders *from ERP*, order_lines *from ERP* | "Both are already in **Fabric.**" / "Mirrored or loaded there by your team. Krusgraph reads them in Fabric; it does not fetch from the CRM or the ERP." | Pad, F |
| 3 | 7.0–11.4 s (4.4) | A chat box; the request is typed; the send button is tapped (ripple at 10.45 s); three mascots hop below | "Just ask." / "A Power BI report: customer, order, promised delivery date." | Kick and plucked arpeggio start; typing ticks 8.0–10.1 s; tap at 10.45 s |
| 4 | 11.4–17.2 s (5.8) | Two reply bubbles with the Krusgraph mark; three step pills tick one by one | "It finds the **tables.**" / "Found in sales_lh: customers, sales_orders, order_lines." / "Each order links to its customer by customer_id. Checked on the rows." / Your data ✓ Check ✓ Decide ✓ | Hats join; ticks at 15.0, 15.5, 16.0 s |
| 5 | 17.2–22.6 s (5.4) | A dry-run card: three rows with drawn icons and names; buttons Change names and Yes, build; "Yes, build" tapped at 21.1 s; his bubble "Yes, build." | "Dry run **first.**" / "Nothing is created yet. With your yes, it creates:" / Pipeline, runs once: alpha_orders / Semantic model: Alpha orders / Power BI report: Promised dates | Pad, A minor; tap at 21.1 s |
| 6 | 22.6–26.0 s (3.4) | A drawn coffee cup with rising steam; the builder mascot at work | "**Fika.**" / "Meanwhile, Krusgraph builds in your Fabric workspace, with your own sign-in." | Drums stop; slow soft arpeggio on Cmaj7; a cup clink at 23.0 s |
| 7 | 26.0–31.0 s (5.0) | Three item cards tick; a report card with a three-row table (invented customers) | "Back. **Done.**" / Data pipeline: created, ran once / Semantic model: your data product / Power BI report: Promised dates / Customer, Order, Promised: Beta AB 10021 12 Dec, Gamma AB 10022 15 Dec, Delta AB 10023 19 Dec / "Read back and compared with the dry run." | Whoosh into a low boom at 26.0 s; louder kick; ticks at 27.4, 27.7, 28.0 s |
| 8 | 31.0–35.5 s (4.5) | Krusgraph mark, two mascots | "Krusgraph" / "Ask. Check the names. Say yes." / krusgraph.com / fine print / "Just enough clicks." / last: "**Lagom.**" (33.4 s) | F to C; a soft chime on "Lagom."; fade out |

Fine print: "Demo on synthetic data; Alpha AB and its customers are invented. Krusgraph is independent and not
affiliated with Microsoft."

## Gates

| Gate | Result |
| --- | --- |
| Safe area | Text and cards between y 300 and 1500 and x 60 to 1020; the bottom 420 px hold only the glow |
| Frames looked at | Contact sheet every 1 s and stills at 2.5, 6, 10.3, 16, 21.5, 24.5, 30 and 35 s. Not watched on a phone yet |
| Wording | None of the banned words in `tools/docs_lint.py` or the round's list (checked with grep on every file of this folder); no time, number, saving or comparison claimed; no customer, person or employer; no Microsoft partnership, certification or GA; no Claude mention |
| Logos | None. Every icon is drawn for the film; no Microsoft, Fabric, SAP or CRM vendor icon. The Krusgraph mark and mascots are our own |
| Sound | Synthesized; **nobody has listened to it yet**, it was only measured |

## Render again

From the repository root, with Playwright's Chromium and ffmpeg:

```bash
D=social/films/2026-12-05-fv5-fika
node $D/source/render.js silent.mp4
python3 $D/source/sound.py sound.wav
ffmpeg -y -i silent.mp4 -i sound.wav -filter_complex "[1]loudnorm=I=-14:TP=-1.5:LRA=11[a]" -map 0:v -map "[a]" -c:v copy -c:a aac -b:a 192k -shortest $D/krusgraph-fv5-fika-9x16.mp4
ffmpeg -y -ss 28.5 -i $D/krusgraph-fv5-fika-9x16.mp4 -frames:v 1 -q:v 3 $D/cover-9x16.jpg
```

With a licensed music track instead of the synthesized one (`musik.mp3`):

```bash
ffmpeg -y -i silent.mp4 -i musik.mp3 -filter_complex "[1]atrim=0:35.5,afade=t=in:d=0.5,afade=t=out:st=33.5:d=2,loudnorm=I=-14:TP=-1.5[a]" -map 0:v -map "[a]" -c:v copy -c:a aac -b:a 192k -shortest $D/krusgraph-fv5-fika-9x16.mp4
```
