2026-12-05, round VIS1. DRAFT for Gustav's review. **Not approved. Nothing is scheduled, posted or published.**

# VIS1 "Open" (Danish): manus

One of nine films of round VIS1: three stories (vision, why, open), each in German (DE), Swiss standard German (CH) and Danish (DK). This is **open** in **Danish** (du form; the invented company is Alpha ApS). 9:16, 1080x1920, 30 fps, 35.9 s. A voiced version and a silent version with the same picture and the same short texts on screen.

The idea: not being locked to one platform, as a **direction** (README Roadmap and the Vision page, round EXP0). Every scene carries the pill "Retning · planlagt, ikke bygget endnu" and what is planned is drawn dashed and marked "planlagt". No date is given.

## Voice

**AI-genereret stemme.** The voice is **"Isabella"** (voice_id `gIfqD5jrnhkFu8ENVbXC`, listed as "Isabella - Warm, Calm & Cozy" in the ElevenLabs voice library), generated with the model **eleven_v4** (`vo-dk.mp3`, 21.1 s, take 1 of one generation): a Danish voice (the same voice as FV5-DK). The speech is AI-generated, not a recording of someone reading this text, and the film imitates no real person. The line "AI-genereret stemme." is in the fine print of the end card of the voiced version and in captions.txt.

**The Danish has to be checked by a native speaker before anything is posted** (nobody has listened to the voice; it was placed and measured).

## What is said, and where

| # | Scene | Spoken | Voice on the film | In English |
| --- | --- | --- | --- | --- |
| 1 | 0.0–5.4 s | "Det, du finder ud af om dine data, skal ikke binde dig til én platform." | 0.35–4.75 s | What you find out about your data should not tie you to one platform. |
| 2 | 5.4–10.6 s | "For Krusgraph er det en retning: planlagt, ikke bygget endnu." | 5.75–9.95 s | For Krusgraph that is a direction: planned, not built yet. |
| 3 | 10.6–16.9 s | "Idéen: at eksportere ontologien og dataproduktet i åbne formater." | 10.95–16.23 s | The idea: export the ontology and the data product in open formats. |
| 4 | 16.9–22.9 s | "Hver fil bærer reglen bag hver nøgle og kobling og de rækker, der blev talt." | 17.25–22.25 s | Each file carries the rule behind every key and every link, and the counted rows. |
| 5 | 22.9–27.1 s | "En kvittering, du kan tage med." | 23.25–24.88 s | A receipt you can take with you. |
| 6 | 27.1–31.5 s | (no voice) | | What exists today, as text on screen |
| 7 | 31.5–35.9 s | (no voice) | | End card |

The whole text as sent to the voice model (55 words): "Det, du finder ud af om dine data, skal ikke binde dig til én platform. For Krusgraph er det en retning: planlagt, ikke bygget endnu. Idéen: at eksportere ontologien og dataproduktet i åbne formater. Hver fil bærer reglen bag hver nøgle og kobling og de rækker, der blev talt. En kvittering, du kan tage med."

The tempo of the voice is not changed; each sentence is placed in its own scene (`../2026-12-05-vis1-source/timings.py`).

## Text on screen

| # | Scene | On screen |
| --- | --- | --- |
| 1 | 0.0–5.4 s | "Ikke bundet til én platform." / "én platform" / "Din kontrollerede plan" / "Nøgler, koblinger, regler" |
| 2 | 5.4–10.6 s | "En retning for Krusgraph." / "Planlagt" / "Ikke bygget endnu" |
| 3 | 10.6–16.9 s | "Idéen: eksport i åbne formater." / "Ontologi" / "Dataprodukt" / "Ontologi · Ossie (YAML) (planlagt)" / "Dataprodukt · ODPS (planlagt)" / "derfra: OWL · SHACL · LinkML" |
| 4 | 16.9–22.9 s | "Hver fil bærer reglen og de talte rækker." / "Skitse · planlagt" / "kobling: orders.customer_id → customers" / "regel: R1" / "talt: 3.480 af 3.480" |
| 5 | 22.9–27.1 s | "En kvittering, du kan tage med." / "Fabric" / "en anden platform, en anden organisation" / "plan.yaml (planlagt)" |
| 6 | 27.1–31.5 s | "Findes i dag:" / "Ossie-eksport og -import (YAML)" / "Ontologi som OWL-udkast (Turtle)" / "Datakontrakt efter ODCS" / "dbt-skema" |
| 7 | 31.5–35.9 s | "Krusgraph" / "Retning, ikke bygget endnu." / "krusgraph.com" / "Illustration med syntetiske data; Alpha ApS er opdigtet. Krusgraph er uafhængig og ikke tilknyttet Microsoft eller Apache Software Foundation." / (voiced version only) AI-genereret stemme. |

On every scene but the end card: "Krusgraph" with our own mark, top left, and the flow strip at the bottom, OneLake on the left and the flow going right: OneLake → Lakehouse- tabeller → Koblinger → Ontologi → Dataprodukt → Åbne formater. Top right on every scene, end card included: "Retning · planlagt, ikke bygget endnu".

## What backs each claim (checked in the repository on 5 December 2026)

| In the film | Backed by |
| --- | --- |
| Direction: planned, not built yet | README "Roadmap" and the Vision page, section "Portability: no lock-in to one platform" (round EXP0, PR #310, branch `claude/exp0-portability-vision`, not merged when this was written) |
| Planned: ontology as Ossie (YAML) with the rule and the counted rows, data product description in ODPS, from there OWL, SHACL, LinkML | The same section, "What is planned". Shown dashed and marked "planned" in every scene |
| Exists today: Ossie export and import, OWL draft in Turtle, ODCS data contract, dbt schema | The same section, "What exists today": `docs/OSSIE.md`, `ontology_draft`, `docs/DATA-CONTRACT.md`, `dbt_schema` |
| "A receipt you can take with you" | The planned export only; the file shown ("plan.yaml", "sketch · planned") is an illustration, no such file is written today |

No time, speed, saving or price is stated. The numbers on screen (1 204, 3 480, 600, 1 200) are invented, on synthetic data, and the fine print says so. No customer, person or employer is named. No Microsoft company logo and no logo of another brand.

## What Gustav approves

1. The Danish wording, on screen and spoken (a native speaker reads and listens).
2. The voice and its level against the sound, on a phone.
3. The use of Microsoft's Fabric icons in a film (storyboard.md, "Icons").
4. That the film may be shown before PR #310 (EXP0) is merged, since it describes that page; and the wording of the direction ("planned, not built yet").

Files: `krusgraph-vis1-open-dk-9x16-vo.mp4` sha256 `204d82b204e5ac682a70f1a9fea975d6e81a4cb932042cedd881b8e543bdabde`; `krusgraph-vis1-open-dk-9x16.mp4` sha256 `6dfdd6bf7b0ebafbe05e707869af0b5e909d39cd2da7bf628b8bbcb19ef095c7`.
