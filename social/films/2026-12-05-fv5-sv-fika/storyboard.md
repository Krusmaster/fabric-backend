2026-12-05, round FV5-SV. DRAFT storyboard for the founder's review. **Not approved. Nothing is scheduled, posted or published.**

# FV5-SV "Fika": storyboard, sound and render

The Swedish version of FV5 "Fika" (PR #309), made with the same page and tools: one HTML page drawn frame by frame
(`source/film.html`, FV5's page with Swedish text), `source/render.js` (FV2's renderer: Playwright's Chromium, one
screenshot per frame, ffmpeg), FV5's synthesized sound (`source/sound.py`, unchanged cue times) and ffmpeg `loudnorm`.
The voiced version adds an AI voice with `source/mix_vo.py`, the method of FV5-DK and FV5-CH. No samples, no
downloaded images.

Changes to the page besides the words: the two headings of scene 1 are on from the first frame (no fade-in), so frame 0
is a finished title card; the step pills of scene 4 are moved for the Swedish words; "Provkörning först." is one line
at 88 px; "Inte fler klick än det behövs." is 58 px so it fits on one line; the fine print has a third line and starts
35 px higher (y 1405), as in FV5-DK.

| File | Format | Length | Size | Loudness |
| --- | --- | --- | --- | --- |
| krusgraph-fv5-sv-fika-9x16.mp4 | 1080x1920, 30 fps, H.264 + AAC 192 kb/s | 35.5 s | 6.9 MB | -12.9 LUFS integrated, true peak -1.2 dBTP |
| krusgraph-fv5-sv-fika-9x16-vo.mp4 | 1080x1920, 30 fps, H.264 + AAC 192 kb/s, AI voiceover | 35.5 s | 6.8 MB | -16.2 LUFS integrated, true peak -1.4 dBTP |
| cover-9x16.jpg | 1080x1920, the frame at 25.0 s: "Fika.", the cup and the line below, a finished card inside the middle 3:4 area | | | |

## Scene by scene (total 35.5 s)

| # | Time | Text on screen | Voice (voiced version) |
| --- | --- | --- | --- |
| 1 | 0.0–3.6 s | "Alpha AB, orderkontoret" / "Vilken kund lovades **vilket datum?**" / CRM: kunder / ERP: order, utlovade leveransdatum | "Vilken kund lovades vilket leveransdatum?" |
| 2 | 3.6–7.0 s | "Båda ligger redan i **Fabric.**" / "Speglade eller inlästa där av ert team. Krusgraph läser dem i Fabric; den hämtar inte från CRM eller ERP." / customers *från CRM*, sales_orders *från ERP*, order_lines *från ERP* | "Kunder och order ligger redan i Fabric." |
| 3 | 7.0–11.4 s | "Fråga bara." / "Fråga vad som helst…" then typed: "En Power BI-rapport: kund, order, utlovat leveransdatum." | "Fråga bara efter en Power BI-rapport." |
| 4 | 11.4–17.2 s | "Den hittar **tabellerna.**" / "Hittade i sales_lh: customers, sales_orders, order_lines." / "Varje order kopplas till sin kund via customer_id. Kontrollerat på raderna." / Dina data ✓ Kontroll ✓ Beslut ✓ | "Krusgraph hittar tabellerna och kontrollerar kopplingen på raderna." |
| 5 | 17.2–22.6 s | "Provkörning **först.**" / "Inget skapas än." / "Med ditt ja skapar den:" / Pipeline, körs en gång: alpha_orders / Semantisk modell: Alpha order / Power BI-rapport: Utlovade datum / Ändra namn, Ja, bygg / "Ja, bygg." | "Först en provkörning: Inget skapas än. Du kollar namnen och säger ja." |
| 6 | 22.6–26.0 s | "**Fika.**" / "Under tiden bygger Krusgraph i din Fabric-arbetsyta, med din egen inloggning." | "Sen: fika." |
| 7 | 26.0–31.0 s | "Tillbaka. **Klart.**" / Datapipeline: skapad, körd en gång / Semantisk modell: din dataprodukt / Power BI-rapport: Utlovade datum / Kund, Order, Utlovat: Beta AB 10021 12 dec., Gamma AB 10022 15 dec., Delta AB 10023 19 dec. / "Läst tillbaka och jämfört med provkörningen." | "Tillbaka. Klart. Pipeline, modell och rapport, jämförda med provkörningen." |
| 8 | 31.0–35.5 s | "Krusgraph" / "Fråga. Kolla namnen. Säg ja." / krusgraph.com / fine print / "Inte fler klick än det behövs." / last: "**Lagom.**" (33.4 s) | "Inte fler klick än det behövs. Lagom." |

Fine print: "Demo på syntetiska data; Alpha AB och dess kunder är påhittade. Krusgraph är oberoende och inte knutet till
Microsoft. Rösten är AI-genererad."

## Voiceover

"Bertil", a synthetic Swedish narrator voice from the ElevenLabs library, model eleven_v4 (`source/vo-sv.mp3`, 30.2 s;
see manus.md for what is said where). `source/mix_vo.py` cuts the voice at its pauses (ffmpeg silencedetect, -40 dB,
pauses of 0.15 s or more), places one sentence per scene shortly after the scene starts, shortens pauses inside a
sentence where it needs the room (scene 5 to 0.30 s, scene 7 to 0.20 s) and never changes the tempo. "Lagom." lands at
33.54 s, with the word on screen. The sound is ducked 11 dB under the voice, and the whole mix is set to about -16 LUFS
integrated, true peak at most -1.5 dBFS before AAC (ffmpeg loudnorm, two passes, linear; measured on the MP4: -16.2
LUFS, -1.4 dBTP).

## Gates

| Gate | Result |
| --- | --- |
| First frame | Frame 0 extracted and looked at: the finished title card of scene 1, not empty |
| Cover | Extracted and looked at: "Fika.", cup and line inside the middle 3:4 area |
| Frames looked at | Stills at 0, 6, 10.3, 16.5, 21.5, 24.5, 30 and 35 s: no text cut off or overflowing. Not watched on a phone yet |
| Speech | silencedetect (-40 dB) on the placed voice track: speech in every scene from 1 to 8 |
| Wording | No claim of time, speed, saving, cost or comparison; not "nothing leaves Fabric", not "never reads rows"; no partnership, certification or price; no real customer, person or employer |
| Logos | None. Every icon is drawn for the film; the Krusgraph mark and mascots are our own |
| Sound | FV5's synthesized sound, unchanged; only measured, not listened to |

## Render again

From the repository root, with Playwright's Chromium, numpy and ffmpeg:

```bash
D=social/films/2026-12-05-fv5-sv-fika
node $D/source/render.js silent.mp4
python3 $D/source/sound.py sound.wav
ffmpeg -y -i silent.mp4 -i sound.wav -filter_complex "[1]loudnorm=I=-14:TP=-1.5:LRA=11[a]" -map 0:v -map "[a]" -c:v copy -c:a aac -b:a 192k -ar 48000 -shortest $D/krusgraph-fv5-sv-fika-9x16.mp4
python3 $D/source/mix_vo.py sound.wav $D/source/vo-sv.mp3 mix.wav
ffmpeg -y -i silent.mp4 -i mix.wav -map 0:v -map 1:a -c:v copy -c:a aac -b:a 192k -ar 48000 -shortest $D/krusgraph-fv5-sv-fika-9x16-vo.mp4
ffmpeg -y -ss 25.0 -i $D/krusgraph-fv5-sv-fika-9x16.mp4 -frames:v 1 -q:v 3 $D/cover-9x16.jpg
```
