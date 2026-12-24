2026-12-06, round VIS2-SV. DRAFT for the founder's review. **Not approved. Nothing is scheduled, posted or published.**

# VIS2-SV "Why" (Swedish): manus

The Swedish version of the VIS1 film **why** (`../2026-12-05-vis1-why-dk/`, `-de/`, `-ch/`; round VIS1), made by round VIS2-SV with the same shared source (`../2026-12-05-vis1-source/`, where `texts.js` now has `sv`). Swedish, du form; the invented company is Alpha AB; "kvitto" for the receipt. Natural Swedish, not a word-for-word translation of the Danish or German. 9:16, 1080x1920, 30 fps, 34.1 s. A voiced version and a silent version with the same picture and the same short texts on screen.

The idea: why Krusgraph is made. The links between tables are where reports go wrong (a total that doubles after a join); a proposal has to be checkable on the rows and have a rule to point at, and a person decides.

## Voice

**Rösten är AI-genererad.** The voice is **"Bertil"** (voice_id `1YQIr4lPAfxMwOCTwqAb`, listed as "Bertil - Swedish Documentary Narrator" in the ElevenLabs voice library), generated with the model **eleven_v4** (`vo-sv.mp3`, 23.6 s, take 2 of one generation (two takes), never regenerated): a Swedish narrator voice, the same voice as the Swedish fika film (FV5-SV). The speech is synthetic, AI-generated, not a recording of someone reading this text, and the film imitates no real person. The line "Rösten är AI-genererad." is in the fine print of the end card of the voiced version and in captions.txt.

The take was picked by where its pauses fall: every sentence ends in a silence (ffmpeg `silencedetect`, -40 dB) so each can be placed in its own scene. Nobody has listened to it yet.

## What is said, and where

| # | Scene | Spoken | Voice on the film | In English |
| --- | --- | --- | --- | --- |
| 1 | 0.0–3.2 s | "Var blir rapporter fel?" | 0.35–2.21 s | Where do reports go wrong? |
| 2 | 3.2–7.0 s | "Ofta i kopplingarna mellan tabeller." | 3.55–5.80 s | Often in the links between tables. |
| 3 | 7.0–15.0 s | "Koppla ordrar till deras orderrader och summera orderbeloppet, så räknas varje belopp en gång per rad." | 7.35–14.32 s | Link orders to their order lines and sum the order amount, and every amount is counted once per line. |
| 4 | 15.0–19.5 s | "Summan fördubblas, och den ser fortfarande ut som en siffra." | 15.35–18.81 s | The total doubles, and it still looks like a number. |
| 5 | 19.5–26.3 s | "Därför går varje förslag från Krusgraph att räkna efter på raderna, och det visar sin regel." | 19.85–25.62 s | That is why every proposal from Krusgraph can be counted on the rows, and it shows its rule. |
| 6 | 26.3–29.7 s | "Och en människa bestämmer." | 26.65–28.32 s | And a person decides. |
| 7 | 29.7–34.1 s | (no voice) | | End card |

The whole text as sent to the voice model (55 words): "Var blir rapporter fel? Ofta i kopplingarna mellan tabeller. Koppla ordrar till deras orderrader och summera orderbeloppet, så räknas varje belopp en gång per rad. Summan fördubblas, och den ser fortfarande ut som en siffra. Därför går varje förslag från Krusgraph att räkna efter på raderna, och det visar sin regel. Och en människa bestämmer."

The tempo of the voice is not changed; each sentence is placed in its own scene (`../2026-12-05-vis1-source/timings.py`). Speech was checked in every voiced scene with ffmpeg `silencedetect` on the voice as placed in the film (storyboard.md, "Gates").

## Text on screen

| # | Scene | On screen |
| --- | --- | --- |
| 1 | 0.0–3.2 s | "Var blir rapporter fel?" / "Rapport · Alpha AB" / "Försäljning" / "?" / "Summa 1 200" |
| 2 | 3.2–7.0 s | "Ofta i kopplingarna mellan tabeller." / "Lakehouse: orders, order_lines" / "en order, flera orderrader" |
| 3 | 7.0–15.0 s | "Joinen räknar varje orderbelopp per rad." / "Ordrar": Order, Belopp, 1001 100, 1002 200, 1003 300, Σ 600 / "Efter joinen": each order twice, Σ 600 → 1 200 |
| 4 | 15.0–19.5 s | "Summan fördubblas." / "Och den ser fortfarande ut som en siffra." / "600 i ordrarna" / "1 200 i rapporten" |
| 5 | 19.5–26.3 s | "Varje förslag går att räkna efter, med sin regel." / "Koppling: order_lines.order_id → orders" / "Regel R1" / "6 av 6 rader hittar sin order" / "Orderbeloppet ligger på ordern: summera före joinen." |
| 6 | 26.3–29.7 s | "Och en människa bestämmer." / "Avvisa" / "Godkänn" |
| 7 | 29.7–34.1 s | "Krusgraph" / "Räkna innan du summerar." / "Räkna först. Bygg sedan." / "krusgraph.com" / "Illustration med syntetiska data; Alpha AB är påhittat. Krusgraph är oberoende och inte knutet till Microsoft." / (voiced version only) "Rösten är AI-genererad." |

On every scene but the end card: "Krusgraph" with our own mark, top left, and the flow strip at the bottom, OneLake on the left and the flow going right: OneLake → Lakehouse-tabeller → Kopplingar → Pipeline → Semantisk modell → Rapport.

## What backs each claim (checked in the repository on 6 December 2026)

| In the film | Backed by |
| --- | --- |
| A join repeats the order value once per line; the total doubles | Arithmetic on the film's own six invented rows (three orders of 100, 200, 300 with two lines each: 600 becomes 1 200). The trap is described in `docs/REQUIREMENTS-TO-FABRIC.md` (R2) and "doubled totals" is a step of `start` |
| Every proposal can be counted on the rows and names its rule | Every inferred key or relationship carries the rule that produced it (K0-K5, R0-R5); `validate_plan` counts keys and references against the rows |
| "The order value sits on the order: sum before the join" | The doubled-totals step of the guided path (`start`) and the report film of 7 December (`social/calendar/2026-12-07/05-short-report-once-per-order`) |
| A person decides | Ambiguous columns are reported, never guessed; nothing is created without the person's yes (dry run first) |

No time, speed, saving or price is stated. The numbers on screen (1 204, 3 480, 600, 1 200, shown with a space as Swedish writes them) are invented, on synthetic data, and the fine print says so. No customer, person or employer is named. No Microsoft company logo and no logo of another brand.

## What the founder approves

1. The Swedish wording, on screen and spoken (the founder reads and listens).
2. The voice and its level against the sound, on a phone.
3. The use of Microsoft's Fabric icons in a film (storyboard.md, "Icons").
4. The example: three invented orders with two lines each, so the total exactly doubles; with other data it is multiplied by the number of lines.

Files: `krusgraph-vis1-why-sv-9x16-vo.mp4` sha256 `d02c74d1f01c1311af9792ffe003a9bf40a07835030ed50b20d6c13efc7f2056`; `krusgraph-vis1-why-sv-9x16.mp4` sha256 `ac4f41b5699c7e6fdebca74b18a44123dbbc62a277c30f9d2060eba500c6726f`.
