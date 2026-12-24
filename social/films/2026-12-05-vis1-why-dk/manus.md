2026-12-05, round VIS1. DRAFT for the founder's review. **Not approved. Nothing is scheduled, posted or published.**

# VIS1 "Why" (Danish): manus

One of nine films of round VIS1: three stories (vision, why, open), each in German (DE), Swiss standard German (CH) and Danish (DK). This is **why** in **Danish** (du form; the invented company is Alpha ApS). 9:16, 1080x1920, 30 fps, 33.3 s. A voiced version and a silent version with the same picture and the same short texts on screen.

The idea: why Krusgraph is made. The links between tables are where reports go wrong (a total that doubles after a join); a proposal has to be checkable on the rows and have a rule to point at, and a person decides.

## Voice

**AI-genereret stemme.** The voice is **"Isabella"** (voice_id `gIfqD5jrnhkFu8ENVbXC`, listed as "Isabella - Warm, Calm & Cozy" in the ElevenLabs voice library), generated with the model **eleven_v4** (`vo-dk.mp3`, 21.3 s, take 1 of one generation): a Danish voice (the same voice as FV5-DK). The speech is AI-generated, not a recording of someone reading this text, and the film imitates no real person. The line "AI-genereret stemme." is in the fine print of the end card of the voiced version and in captions.txt.

**The Danish has to be checked by a native speaker before anything is posted** (nobody has listened to the voice; it was placed and measured).

## What is said, and where

| # | Scene | Spoken | Voice on the film | In English |
| --- | --- | --- | --- | --- |
| 1 | 0.0–3.2 s | "Hvor går rapporter galt?" | 0.35–1.92 s | Where do reports go wrong? |
| 2 | 3.2–7.2 s | "Ofte i koblingerne mellem tabeller." | 3.55–6.52 s | Often at the links between tables. |
| 3 | 7.2–14.7 s | "Kobl ordrer med deres ordrelinjer og læg ordrebeløbet sammen, så tælles hvert beløb én gang per linje." | 7.55–14.07 s | Link orders to their lines and add up the order value, and every value counts once per line. |
| 4 | 14.7–19.1 s | "Summen fordobles, og den ligner stadig et tal." | 15.05–18.14 s | The total doubles, and it still looks like a number. |
| 5 | 19.1–25.5 s | "Derfor kan hvert forslag fra Krusgraph tælles efter på rækkerne, og det peger på sin regel." | 19.45–24.83 s | That is why every proposal from Krusgraph can be counted on the rows, and it names its rule. |
| 6 | 25.5–28.9 s | "Og et menneske beslutter." | 25.85–27.51 s | And a person decides. |
| 7 | 28.9–33.3 s | (no voice) | | End card |

The whole text as sent to the voice model (54 words): "Hvor går rapporter galt? Ofte i koblingerne mellem tabeller. Kobl ordrer med deres ordrelinjer og læg ordrebeløbet sammen, så tælles hvert beløb én gang per linje. Summen fordobles, og den ligner stadig et tal. Derfor kan hvert forslag fra Krusgraph tælles efter på rækkerne, og det peger på sin regel. Og et menneske beslutter."

The tempo of the voice is not changed; each sentence is placed in its own scene (`../2026-12-05-vis1-source/timings.py`).

## Text on screen

| # | Scene | On screen |
| --- | --- | --- |
| 1 | 0.0–3.2 s | "Hvor går rapporter galt?" / "Rapport · Alpha ApS" / "Omsætning" / "Sum 1.200" / "?" |
| 2 | 3.2–7.2 s | "Ofte i koblingerne mellem tabeller." / "Lakehouse: orders, order_lines" / "én ordre, flere ordrelinjer" |
| 3 | 7.2–14.7 s | "Et join tæller hvert ordrebeløb pr. linje." / "Ordrer: Ordre, Beløb; 1001 100, 1002 200, 1003 300; Σ 600" / "Efter joinet: 1001 100, 1001 100, 1002 200, 1002 200, 1003 300, 1003 300; Σ 1.200" |
| 4 | 14.7–19.1 s | "Summen fordobles." / "Og den ligner stadig et tal." / "600 i ordrerne" / "1.200 i rapporten" |
| 5 | 19.1–25.5 s | "Hvert forslag: kan tælles efter, med regel." / "Kobling: order_lines.order_id → orders" / "Regel R1" / "6 af 6 linjer finder deres ordre" / "Ordrebeløbet ligger på ordren: læg sammen før joinet." |
| 6 | 25.5–28.9 s | "Og et menneske beslutter." / "Afvis" / "Godkend" |
| 7 | 28.9–33.3 s | "Krusgraph" / "Tæl, før der lægges sammen." / "Tæl først. Byg så." / "krusgraph.com" / "Illustration med syntetiske data; Alpha ApS er opdigtet. Krusgraph er uafhængig og ikke tilknyttet Microsoft." / (voiced version only) AI-genereret stemme. |

On every scene but the end card: "Krusgraph" with our own mark, top left, and the flow strip at the bottom, OneLake on the left and the flow going right: OneLake → Lakehouse- tabeller → Koblinger → Pipeline → Semantisk model → Rapport.

## What backs each claim (checked in the repository on 5 December 2026)

| In the film | Backed by |
| --- | --- |
| A join repeats the order value once per line; the total doubles | Arithmetic on the film's own six invented rows (three orders of 100, 200, 300 with two lines each: 600 becomes 1 200). The trap is described in `docs/REQUIREMENTS-TO-FABRIC.md` (R2) and "doubled totals" is a step of `start` |
| Every proposal can be counted on the rows and names its rule | Every inferred key or relationship carries the rule that produced it (K0-K5, R0-R5); `validate_plan` counts keys and references against the rows |
| "The order value sits on the order: sum before the join" | The doubled-totals step of the guided path (`start`) and the report film of 7 December (`social/calendar/2026-12-07/05-short-report-once-per-order`) |
| A person decides | Ambiguous columns are reported, never guessed; nothing is created without the person's yes (dry run first) |

No time, speed, saving or price is stated. The numbers on screen (1 204, 3 480, 600, 1 200) are invented, on synthetic data, and the fine print says so. No customer, person or employer is named. No Microsoft company logo and no logo of another brand.

## What the founder approves

1. The Danish wording, on screen and spoken (a native speaker reads and listens).
2. The voice and its level against the sound, on a phone.
3. The use of Microsoft's Fabric icons in a film (storyboard.md, "Icons").
4. The example: three invented orders with two lines each, so the total exactly doubles; with other data it is multiplied by the number of lines.

Files: `krusgraph-vis1-why-dk-9x16-vo.mp4` sha256 `660ce427121eb707ad5e576c5a3c3763dee54af6d70b18dbb9e26de517c69ecc`; `krusgraph-vis1-why-dk-9x16.mp4` sha256 `8d33afc9e8a54291a9f13d15f717d7cff8396efc7a306503e2510ac91caad23c`.
