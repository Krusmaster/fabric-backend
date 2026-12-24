2026-12-06, round VIS2-SV. DRAFT for the founder's review. **Not approved. Nothing is scheduled, posted or published.**

# VIS2-SV "Vision" (Swedish): manus

The Swedish version of the VIS1 film **vision** (`../2026-12-05-vis1-vision-dk/`, `-de/`, `-ch/`; round VIS1), made by round VIS2-SV with the same shared source (`../2026-12-05-vis1-source/`, where `texts.js` now has `sv`). Swedish, du form; the invented company is Alpha AB; "kvitto" for the receipt. Natural Swedish, not a word-for-word translation of the Danish or German. 9:16, 1080x1920, 30 fps, 34.7 s. A voiced version and a silent version with the same picture and the same short texts on screen.

The idea: you ask for a report; Krusgraph reads the tables in OneLake, proposes keys and links by fixed rules and counts them on the rows; a dry run where nothing is created; the person says yes; pipeline, semantic model and report are built and compared with the dry run, which is the receipt.

## Voice

**Rösten är AI-genererad.** The voice is **"Bertil"** (voice_id `1YQIr4lPAfxMwOCTwqAb`, listed as "Bertil - Swedish Documentary Narrator" in the ElevenLabs voice library), generated with the model **eleven_v4** (`vo-sv.mp3`, 24.5 s, take 1 of one generation (two takes), never regenerated): a Swedish narrator voice, the same voice as the Swedish fika film (FV5-SV). The speech is synthetic, AI-generated, not a recording of someone reading this text, and the film imitates no real person. The line "Rösten är AI-genererad." is in the fine print of the end card of the voiced version and in captions.txt.

The take was picked by where its pauses fall: every sentence ends in a silence (ffmpeg `silencedetect`, -40 dB) so each can be placed in its own scene. Nobody has listened to it yet.

## What is said, and where

| # | Scene | Spoken | Voice on the film | In English |
| --- | --- | --- | --- | --- |
| 1 | 0.0–3.2 s | "Du ber om en rapport." | 0.35–1.86 s | You ask for a report. |
| 2 | 3.2–7.2 s | "Krusgraph läser dina tabeller i OneLake." | 3.55–6.32 s | Krusgraph reads your tables in OneLake. |
| 3 | 7.2–13.4 s | "Nycklar och kopplingar föreslås efter fasta regler och räknas efter på raderna." | 7.55–12.79 s | Keys and links are proposed by fixed rules and counted on the rows. |
| 4 | 13.4–19.9 s | "Sedan en provkörning: du ser vad som skulle skapas. Inget har skapats än." | 13.75–19.28 s | Then a dry run: you see what would be created. Nothing has been created yet. |
| 5 | 19.9–22.9 s | "Du säger ja." | 20.25–21.50 s | You say yes. |
| 6 | 22.9–30.3 s | "Pipeline, semantisk modell och rapport byggs och jämförs med provkörningen. Det är ditt kvitto." | 23.25–29.67 s | Pipeline, semantic model and report are built and compared with the dry run. That is your receipt. |
| 7 | 30.3–34.7 s | (no voice) | | End card |

The whole text as sent to the voice model (53 words): "Du ber om en rapport. Krusgraph läser dina tabeller i OneLake. Nycklar och kopplingar föreslås efter fasta regler och räknas efter på raderna. Sedan en provkörning: du ser vad som skulle skapas. Inget har skapats än. Du säger ja. Pipeline, semantisk modell och rapport byggs och jämförs med provkörningen. Det är ditt kvitto."

The tempo of the voice is not changed; each sentence is placed in its own scene (`../2026-12-05-vis1-source/timings.py`). Speech was checked in every voiced scene with ffmpeg `silencedetect` on the voice as placed in the film (storyboard.md, "Gates").

## Text on screen

| # | Scene | On screen |
| --- | --- | --- |
| 1 | 0.0–3.2 s | "Du ber om en rapport." / "Alpha AB · Din fråga" / "En rapport: försäljning per kund." |
| 2 | 3.2–7.2 s | "Krusgraph läser dina tabeller i OneLake." / "OneLake" / "Lakehouse: customers, orders, order_lines" |
| 3 | 7.2–13.4 s | "Fasta regler. Räknat på raderna." / "Nyckel: customers.customer_id" / "Regel K2" / "1 204 av 1 204 unika" / "Koppling: orders.customer_id → customers" / "Regel R1" / "3 480 av 3 480 rader hittar sin kund" |
| 4 | 13.4–19.9 s | "Först en provkörning." / "Inget skapas än." / "Provkörning: skulle skapa" / "Pipeline: alpha_forsaljning" / "Semantisk modell: Alpha Försäljning" / "Rapport: Försäljning per kund" |
| 5 | 19.9–22.9 s | "Du säger ja." / "Ändra namn" / "Ja, bygg" |
| 6 | 22.9–30.3 s | "Byggt. Jämfört med provkörningen." / "Pipeline · skapad: alpha_forsaljning" / "Semantisk modell · skapad: Alpha Försäljning" / "Rapport · skapad: Försäljning per kund" / "Kvitto: 3 av 3 som i provkörningen" |
| 7 | 30.3–34.7 s | "Krusgraph" / "Fråga. Kolla. Säg ja." / "Räkna först. Bygg sedan." / "krusgraph.com" / "Illustration med syntetiska data; Alpha AB är påhittat. Krusgraph är oberoende och inte knutet till Microsoft." / (voiced version only) "Rösten är AI-genererad." |

On every scene but the end card: "Krusgraph" with our own mark, top left, and the flow strip at the bottom, OneLake on the left and the flow going right: OneLake → Lakehouse-tabeller → Kopplingar → Pipeline → Semantisk modell → Rapport.

## What backs each claim (checked in the repository on 6 December 2026)

| In the film | Backed by |
| --- | --- |
| Krusgraph reads the tables in OneLake | README and the server instructions: Krusgraph reads tables in Fabric (lakehouse, warehouse, SQL database, mirrored database), with the signed-in user's own sign-in; those tables are stored in OneLake |
| Keys and links by fixed rules, counted on the rows; "Rule K2", "Rule R1" | `plan_backend` infers keys (K0-K5) and relationships (R0-R5) by fixed rules, README "Inference rules": K2 is `<table>_id`/`<singular>_id` as key, R1 is a column `<singular>_id` pointing at that table's single key; `validate_plan` counts them on the rows |
| Dry run first, nothing is created; you say yes | Every creating tool answers with a dry run and changes Fabric only with `dry_run=false` |
| Pipeline, semantic model and report are built | `create_pipeline`, `create_semantic_model`, `create_report` (`fabric_backend/tool_status.py`) |
| Compared with the dry run; the "receipt" | `verify_build` reads back what was built and compares it with the dry run, by rules |

No time, speed, saving or price is stated. The numbers on screen (1 204, 3 480, 600, 1 200, shown with a space as Swedish writes them) are invented, on synthetic data, and the fine print says so. No customer, person or employer is named. No Microsoft company logo and no logo of another brand.

## What the founder approves

1. The Swedish wording, on screen and spoken (the founder reads and listens).
2. The voice and its level against the sound, on a phone.
3. The use of Microsoft's Fabric icons in a film (storyboard.md, "Icons").
4. "Pipeline, semantic model and report are built": each tool is tried on its own; the whole chain has not been filmed on a real workspace, the picture is an illustration.

Files: `krusgraph-vis1-vision-sv-9x16-vo.mp4` sha256 `d1783e0f4f79185dfa6eccb6be85456b5c529a90b42252fa3d573563cb591644`; `krusgraph-vis1-vision-sv-9x16.mp4` sha256 `a140ec966089885771bb768465d0adc7cb1c890b3205ea6a3fc752297c59d99e`.
