2026-12-05, round VIS1. DRAFT for the founder's review. **Not approved. Nothing is scheduled, posted or published.**

# VIS1 "Vision" (Danish): manus

One of nine films of round VIS1: three stories (vision, why, open), each in German (DE), Swiss standard German (CH) and Danish (DK). This is **vision** in **Danish** (du form; the invented company is Alpha ApS). 9:16, 1080x1920, 30 fps, 34.4 s. A voiced version and a silent version with the same picture and the same short texts on screen.

The idea: you ask for a report; Krusgraph reads the tables in OneLake, proposes keys and links by fixed rules and counts them on the rows; a dry run where nothing is created; the person says yes; pipeline, semantic model and report are built and compared with the dry run, which is the receipt.

## Voice

**AI-genereret stemme.** The voice is **"Isabella"** (voice_id `gIfqD5jrnhkFu8ENVbXC`, listed as "Isabella - Warm, Calm & Cozy" in the ElevenLabs voice library), generated with the model **eleven_v4** (`vo-dk.mp3`, 22.3 s, take 1 of one generation): a Danish voice (the same voice as FV5-DK). The speech is AI-generated, not a recording of someone reading this text, and the film imitates no real person. The line "AI-genereret stemme." is in the fine print of the end card of the voiced version and in captions.txt.

**The Danish has to be checked by a native speaker before anything is posted** (nobody has listened to the voice; it was placed and measured).

## What is said, and where

| # | Scene | Spoken | Voice on the film | In English |
| --- | --- | --- | --- | --- |
| 1 | 0.0–3.2 s | "Du beder om en rapport." | 0.35–1.99 s | You ask for a report. |
| 2 | 3.2–7.2 s | "Krusgraph læser dine tabeller i OneLake." | 3.55–6.38 s | Krusgraph reads your tables in OneLake. |
| 3 | 7.2–13.2 s | "Nøgler og koblinger foreslås efter faste regler og tælles efter på rækkerne." | 7.55–12.51 s | Keys and links are proposed by fixed rules and counted on the rows. |
| 4 | 13.2–19.8 s | "Så en prøvekørsel: Du ser, hvad der ville blive oprettet. Intet er oprettet endnu." | 13.55–19.14 s | Then a dry run: you see what would be created. Nothing is created yet. |
| 5 | 19.8–22.8 s | "Du siger ja." | 20.15–21.19 s | You say yes. |
| 6 | 22.8–30.0 s | "Pipeline, semantisk model og rapport bygges og sammenlignes med prøvekørslen. Det er din kvittering." | 23.15–29.32 s | Pipeline, semantic model and report are built and compared with the dry run. That is your receipt. |
| 7 | 30.0–34.4 s | (no voice) | | End card |

The whole text as sent to the voice model (54 words): "Du beder om en rapport. Krusgraph læser dine tabeller i OneLake. Nøgler og koblinger foreslås efter faste regler og tælles efter på rækkerne. Så en prøvekørsel: Du ser, hvad der ville blive oprettet. Intet er oprettet endnu. Du siger ja. Pipeline, semantisk model og rapport bygges og sammenlignes med prøvekørslen. Det er din kvittering."

The tempo of the voice is not changed; each sentence is placed in its own scene (`../2026-12-05-vis1-source/timings.py`).

## Text on screen

| # | Scene | On screen |
| --- | --- | --- |
| 1 | 0.0–3.2 s | "Du beder om en rapport." / "Alpha ApS · Dit spørgsmål" / "En rapport: omsætning pr. kunde." |
| 2 | 3.2–7.2 s | "Krusgraph læser dine tabeller i OneLake." / "OneLake" / "Lakehouse: customers, orders, order_lines" |
| 3 | 7.2–13.2 s | "Faste regler. Talt på rækkerne." / "Nøgle: customers.customer_id" / "Regel K2" / "1.204 af 1.204 entydige" / "Kobling: orders.customer_id → customers" / "Regel R1" / "3.480 af 3.480 rækker finder deres kunde" |
| 4 | 13.2–19.8 s | "Først en prøvekørsel." / "Intet er oprettet endnu." / "Prøvekørsel: ville oprette" / "Pipeline: alpha_omsaetning" / "Semantisk model: Alpha Omsætning" / "Rapport: Omsætning pr. kunde" |
| 5 | 19.8–22.8 s | "Du siger ja." / "Ret navne" / "Ja, opret" |
| 6 | 22.8–30.0 s | "Bygget. Sammenlignet med prøvekørslen." / "Pipeline · oprettet: alpha_omsaetning" / "Semantisk model · oprettet: Alpha Omsætning" / "Rapport · oprettet: Omsætning pr. kunde" / "Kvittering: 3 af 3 som i prøvekørslen" |
| 7 | 30.0–34.4 s | "Krusgraph" / "Spørg. Kontrollér. Sig ja." / "Tæl først. Byg så." / "krusgraph.com" / "Illustration med syntetiske data; Alpha ApS er opdigtet. Krusgraph er uafhængig og ikke tilknyttet Microsoft." / (voiced version only) AI-genereret stemme. |

On every scene but the end card: "Krusgraph" with our own mark, top left, and the flow strip at the bottom, OneLake on the left and the flow going right: OneLake → Lakehouse- tabeller → Koblinger → Pipeline → Semantisk model → Rapport.

## What backs each claim (checked in the repository on 5 December 2026)

| In the film | Backed by |
| --- | --- |
| Krusgraph reads the tables in OneLake | README and the server instructions: Krusgraph reads tables in Fabric (lakehouse, warehouse, SQL database, mirrored database), with the signed-in user's own sign-in; those tables are stored in OneLake |
| Keys and links by fixed rules, counted on the rows; "Rule K2", "Rule R1" | `plan_backend` infers keys (K0-K5) and relationships (R0-R5) by fixed rules, README "Inference rules": K2 is `<table>_id`/`<singular>_id` as key, R1 is a column `<singular>_id` pointing at that table's single key; `validate_plan` counts them on the rows |
| Dry run first, nothing is created; you say yes | Every creating tool answers with a dry run and changes Fabric only with `dry_run=false` |
| Pipeline, semantic model and report are built | `create_pipeline`, `create_semantic_model`, `create_report` (`fabric_backend/tool_status.py`) |
| Compared with the dry run; the "receipt" | `verify_build` reads back what was built and compares it with the dry run, by rules |

No time, speed, saving or price is stated. The numbers on screen (1 204, 3 480, 600, 1 200) are invented, on synthetic data, and the fine print says so. No customer, person or employer is named. No Microsoft company logo and no logo of another brand.

## What the founder approves

1. The Danish wording, on screen and spoken (a native speaker reads and listens).
2. The voice and its level against the sound, on a phone.
3. The use of Microsoft's Fabric icons in a film (storyboard.md, "Icons").
4. "Pipeline, semantic model and report are built": each tool is tried on its own; the whole chain has not been filmed on a real workspace, the picture is an illustration.

Files: `krusgraph-vis1-vision-dk-9x16-vo.mp4` sha256 `22646f76a9b97c8aacb7b762c41637c696000985b66dad0f02c6215b5f289cbe`; `krusgraph-vis1-vision-dk-9x16.mp4` sha256 `b7831908b96b7048089ec0e2c4e9b8907a4b406d20fdf520d7838542b03c699c`.
