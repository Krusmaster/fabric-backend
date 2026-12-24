2026-12-06, round VIS2-SV. DRAFT for the founder's review. **Not approved. Nothing is scheduled, posted or published.**

# VIS2-SV "Open" (Swedish): manus

The Swedish version of the VIS1 film **open** (`../2026-12-05-vis1-open-dk/`, `-de/`, `-ch/`; round VIS1), made by round VIS2-SV with the same shared source (`../2026-12-05-vis1-source/`, where `texts.js` now has `sv`). Swedish, du form; the invented company is Alpha AB; "kvitto" for the receipt. Natural Swedish, not a word-for-word translation of the Danish or German. 9:16, 1080x1920, 30 fps, 37.1 s. A voiced version and a silent version with the same picture and the same short texts on screen.

The idea: not being locked to one platform, as a **direction** (README Roadmap and the Vision page, round EXP0). Every scene carries the pill "Riktning · planerad, inte byggd än" and what is planned is drawn dashed and marked "planerad". No date is given.

## Voice

**Rösten är AI-genererad.** The voice is **"Bertil"** (voice_id `1YQIr4lPAfxMwOCTwqAb`, listed as "Bertil - Swedish Documentary Narrator" in the ElevenLabs voice library), generated with the model **eleven_v4** (`vo-sv.mp3`, 23.6 s, take 1 of one generation (two takes), never regenerated): a Swedish narrator voice, the same voice as the Swedish fika film (FV5-SV). The speech is synthetic, AI-generated, not a recording of someone reading this text, and the film imitates no real person. The line "Rösten är AI-genererad." is in the fine print of the end card of the voiced version and in captions.txt.

The take was picked by where its pauses fall: every sentence ends in a silence (ffmpeg `silencedetect`, -40 dB) so each can be placed in its own scene. Nobody has listened to it yet.

## What is said, and where

| # | Scene | Spoken | Voice on the film | In English |
| --- | --- | --- | --- | --- |
| 1 | 0.0–5.7 s | "Det du tar reda på om dina data ska inte låsa dig till en plattform." | 0.35–5.02 s | What you find out about your data should not lock you to one platform. |
| 2 | 5.7–11.2 s | "För Krusgraph är det en riktning: planerad, inte byggd än." | 6.05–10.59 s | For Krusgraph that is a direction: planned, not built yet. |
| 3 | 11.2–17.4 s | "Idén: att exportera ontologin och dataprodukten i öppna format." | 11.55–16.73 s | The idea: export the ontology and the data product in open formats. |
| 4 | 17.4–24.1 s | "Varje fil bär regeln bakom varje nyckel och koppling, och de rader som räknades." | 17.75–23.43 s | Each file carries the rule behind every key and link, and the rows that were counted. |
| 5 | 24.1–28.3 s | "Ett kvitto som du kan ta med dig." | 24.45–26.42 s | A receipt you can take with you. |
| 6 | 28.3–32.7 s | (no voice) | | What exists today, as text on screen |
| 7 | 32.7–37.1 s | (no voice) | | End card |

The whole text as sent to the voice model (56 words): "Det du tar reda på om dina data ska inte låsa dig till en plattform. För Krusgraph är det en riktning: planerad, inte byggd än. Idén: att exportera ontologin och dataprodukten i öppna format. Varje fil bär regeln bakom varje nyckel och koppling, och de rader som räknades. Ett kvitto som du kan ta med dig."

The tempo of the voice is not changed; each sentence is placed in its own scene (`../2026-12-05-vis1-source/timings.py`). Speech was checked in every voiced scene with ffmpeg `silencedetect` on the voice as placed in the film (storyboard.md, "Gates").

## Text on screen

| # | Scene | On screen |
| --- | --- | --- |
| 1 | 0.0–5.7 s | "Inte bunden till en plattform." / "en plattform" / "Din kontrollerade plan" / "Nycklar, kopplingar, regler" |
| 2 | 5.7–11.2 s | "En riktning för Krusgraph." / "Planerad" / "Inte byggd än" |
| 3 | 11.2–17.4 s | "Idén: export i öppna format." / "Ontologi" / "Dataprodukt" / "Ontologi · Ossie (YAML) (planerad)" / "Dataprodukt · ODPS (planerad)" / "därifrån: OWL · SHACL · LinkML" |
| 4 | 17.4–24.1 s | "Varje fil bär regeln och de räknade raderna." / "Skiss · planerad" / "koppling: orders.customer_id → customers" / "regel: R1" / "räknat: 3 480 av 3 480" |
| 5 | 24.1–28.3 s | "Ett kvitto du kan ta med dig." / "Fabric" / "en annan plattform, en annan organisation" / "plan.yaml (planerad)" |
| 6 | 28.3–32.7 s | "Finns i dag:" / "Ossie-export och -import (YAML)" / "Ontologi som OWL-utkast (Turtle)" / "Datakontrakt enligt ODCS" / "dbt-schema" |
| 7 | 32.7–37.1 s | "Krusgraph" / "Riktning, inte byggd än." / "krusgraph.com" / "Illustration med syntetiska data; Alpha AB är påhittat. Krusgraph är oberoende och inte knutet till Microsoft eller Apache Software Foundation." / (voiced version only) "Rösten är AI-genererad." |

On every scene but the end card: "Krusgraph" with our own mark, top left, and the flow strip at the bottom, OneLake on the left and the flow going right: OneLake → Lakehouse-tabeller → Kopplingar → Ontologi → Dataprodukt → Öppna format. Top right on every scene, end card included: "Riktning · planerad, inte byggd än". No date is given.

## What backs each claim (checked in the repository on 6 December 2026)

| In the film | Backed by |
| --- | --- |
| Direction: planned, not built yet | README "Roadmap" and the Vision page, section "Portability: no lock-in to one platform" (round EXP0, PR #310, merged) |
| Planned: ontology as Ossie (YAML) with the rule and the counted rows, data product description in ODPS, from there OWL, SHACL, LinkML | The same section, "What is planned". Shown dashed and marked "planned" in every scene |
| Exists today: Ossie export and import, OWL draft in Turtle, ODCS data contract, dbt schema | The same section, "What exists today": `docs/OSSIE.md`, `ontology_draft`, `docs/DATA-CONTRACT.md`, `dbt_schema` |
| "A receipt you can take with you" | The planned export only; the file shown ("plan.yaml", "sketch · planned") is an illustration, no such file is written today |

No time, speed, saving or price is stated. The numbers on screen (1 204, 3 480, 600, 1 200, shown with a space as Swedish writes them) are invented, on synthetic data, and the fine print says so. No customer, person or employer is named. No Microsoft company logo and no logo of another brand.

## What the founder approves

1. The Swedish wording, on screen and spoken (the founder reads and listens).
2. The voice and its level against the sound, on a phone.
3. The use of Microsoft's Fabric icons in a film (storyboard.md, "Icons").
4. The wording of the direction ("planned, not built yet"); the film describes the Vision page section of round EXP0 (PR #310, merged).

Files: `krusgraph-vis1-open-sv-9x16-vo.mp4` sha256 `e5ff89af73f1b6d96eb1291f80caeb0e53547fb74e608245a5e713c5a0fd77b9`; `krusgraph-vis1-open-sv-9x16.mp4` sha256 `118afe6ea15b3815d11271719c1506574f3e8dce061345fb7b1bed1085f5930a`.
