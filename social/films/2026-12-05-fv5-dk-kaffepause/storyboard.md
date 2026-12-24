2026-12-05, round FV5-DK. DRAFT storyboard for review. **Not approved. Nothing is scheduled, posted or published.**

# FV5-DK "Kaffepause": storyboard, sound and render

The Danish version of FV5 "Fika" (PR #309), made with the same page and tools: one HTML page drawn frame by frame
(`source/film.html`, FV5's page with Danish text, invented ApS names and a small drawn Dannebrog), `source/render.js`
(FV2's renderer: Playwright's Chromium, one screenshot per frame, ffmpeg), FV5's synthesized sound (`source/sound.py`,
unchanged cue times) and ffmpeg `loudnorm`. No paid generation, no samples, no voice (in the silent version;
the voiced version, below, adds an AI voice), no downloaded images.

Changes to the page besides the words: the two headings of scene 1 are on from the first frame (no fade-in), so frame 0
is a finished title card; the step pills of scene 4 are centred for the longer Danish words; "Prøvekørsel først." is one
line at 88 px; "Kaffepause." is 132 px and "Hyggeligt." 150 px so they fit the width.

| File | Format | Length | Size | Loudness |
| --- | --- | --- | --- | --- |
| krusgraph-fv5-dk-kaffepause-9x16.mp4 | 1080x1920, 30 fps, H.264 + AAC 192 kb/s | 35.5 s (FV5: 35.5 s) | 6.9 MB | -12.9 LUFS integrated, peak -0.9 dBFS |
| krusgraph-fv5-dk-kaffepause-9x16-vo.mp4 (round FV5-VO) | 1080x1920, 30 fps, H.264 + AAC 192 kb/s, AI voiceover | 35.5 s | 6.9 MB | -16.5 LUFS integrated, true peak -1.4 dBTP |
| cover-9x16.jpg | 1080x1920, the frame at 25.0 s: "Kaffepause.", the cup with the flag and the line below, all inside the middle 3:4 area (y 240 to 1680) | | | |

## Scene by scene (total 35.5 s)

| # | Time | Text on screen | Flag |
| --- | --- | --- | --- |
| 1 | 0.0–3.6 s | "Alpha ApS, ordrekontoret" / "Hvilken kunde fik lovet **hvilken dato?**" / CRM: kunder / ERP: ordrer, lovede leveringsdatoer | |
| 2 | 3.6–7.0 s | "Begge ligger allerede i **Fabric.**" / "Spejlet eller indlæst dér af jeres team. Krusgraph læser dem i Fabric; den henter ikke fra CRM eller ERP." / customers *fra CRM*, sales_orders *fra ERP*, order_lines *fra ERP* | |
| 3 | 7.0–11.4 s | "Bare spørg." / "Spørg om hvad som helst…" then typed: "En Power BI-rapport: kunde, ordre, lovet leveringsdato." | |
| 4 | 11.4–17.2 s | "Den finder **tabellerne.**" / "Fundet i sales_lh: customers, sales_orders, order_lines." / "Hver ordre er koblet til sin kunde via customer_id. Kontrolleret på rækkerne." / Dine data ✓ Kontrol ✓ Beslut ✓ | |
| 5 | 17.2–22.6 s | "Prøvekørsel **først.**" / "Intet er oprettet endnu." / "Med dit ja opretter den:" / Pipeline, kører én gang: alpha_orders / Semantisk model: Alpha ordrer / Power BI-rapport: Lovede datoer / Ret navne, Ja, byg / "Ja, byg." | |
| 6 | 22.6–26.0 s | "**Kaffepause.**" / "Imens bygger Krusgraph i dit Fabric-workspace, med dit eget login." | On the cup, about 50 x 42 px |
| 7 | 26.0–31.0 s | "Tilbage. **Færdig.**" / Datapipeline: oprettet, kørt én gang / Semantisk model: dit dataprodukt / Power BI-rapport: Lovede datoer / Kunde, Ordre, Lovet: Beta ApS 10021 12. dec., Gamma ApS 10022 15. dec., Delta ApS 10023 19. dec. / "Læst tilbage og sammenlignet med prøvekørslen." | |
| 8 | 31.0–35.5 s | "Krusgraph" / "Spørg. Tjek navnene. Sig ja." / krusgraph.com / fine print / "Lige tilpas mange klik." / last: "**Hyggeligt.**" (33.4 s) | 51 x 42 px before krusgraph.com |

Fine print: "Demo på syntetiske data; Alpha ApS og dens kunder er opdigtede. Krusgraph er uafhængig og ikke tilknyttet
Microsoft." In the voiced version a third line follows: "AI-genereret stemme." (the block moved up 35 px, from y 1440 to
1405, so it ends where it did).

## Voiceover version (round FV5-VO, 2026-12-05)

`krusgraph-fv5-dk-kaffepause-9x16-vo.mp4` is the same film with an AI voiceover: "Isabella", a synthetic Danish
(Copenhagen) voice from the ElevenLabs library, model eleven_v4 (`source/vo-dk.mp3`; see manus.md for what is said
where). The silent `krusgraph-fv5-dk-kaffepause-9x16.mp4` is kept unchanged; `source/film.html` now holds the fine print
with "AI-genereret stemme.", so rendering the silent version again would show it too.

`source/mix_vo.py` (the same method as FV5-CH) cuts the voice at its pauses (ffmpeg silencedetect, -40 dB, pauses of
0.15 s or more), places one sentence per scene shortly after the scene starts, shortens pauses inside a sentence where
it needs the room (scene 7) and never changes the tempo. The sound is ducked 11 dB under the voice, and the whole mix
is set to about -16 LUFS integrated, true peak at most -1.5 dBFS before AAC (ffmpeg loudnorm, two passes, linear;
measured on the MP4: -16.5 LUFS, -1.4 dBTP). Nobody has listened to it yet; it was measured, and silencedetect found
speech in every scene from 1 to 8.

## Gates

| Gate | Result |
| --- | --- |
| First frame | Frame 0 extracted and looked at: the finished title card of scene 1, not empty |
| Cover | Extracted and looked at: title, cup and flag inside the middle 3:4 area |
| End card | Frame at 35.2 s looked at: flag visible, small, does not compete with "Hyggeligt." |
| Frames looked at | Stills at 0, 6, 10.3, 16.5, 21.5, 24.5, 30 and 35 s. Not watched on a phone yet |
| Wording | No claim of time, numbers, money or comparison; no banned word of `tools/docs_lint.py` in this folder, nor a Danish word for one; no real customer, person or employer; no Claude mention |
| Logos | None. Every icon and the flag are drawn for the film; the Krusgraph mark and mascots are our own |
| Danish | **Not yet read by a Danish speaker.** Danskan kontrolleras av en dansktalande före publicering |
| Sound | FV5's synthesized sound, unchanged; only measured, not listened to |

## Render again

From the repository root, with Playwright's Chromium and ffmpeg:

```bash
D=social/films/2026-12-05-fv5-dk-kaffepause
node $D/source/render.js silent.mp4
python3 $D/source/sound.py sound.wav
ffmpeg -y -i silent.mp4 -i sound.wav -filter_complex "[1]loudnorm=I=-14:TP=-1.5:LRA=11[a]" -map 0:v -map "[a]" -c:v copy -c:a aac -b:a 192k -shortest $D/krusgraph-fv5-dk-kaffepause-9x16.mp4
# the voiced version (round FV5-VO)
python3 $D/source/mix_vo.py sound.wav $D/source/vo-dk.mp3 mix.wav
ffmpeg -y -i silent.mp4 -i mix.wav -map 0:v -map 1:a -c:v copy -c:a aac -b:a 192k -ar 48000 -shortest $D/krusgraph-fv5-dk-kaffepause-9x16-vo.mp4
ffmpeg -y -ss 25.0 -i $D/krusgraph-fv5-dk-kaffepause-9x16.mp4 -frames:v 1 -q:v 3 $D/cover-9x16.jpg
```
