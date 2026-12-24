2026-12-05, round VIS1. DRAFT for the founder's review. **Not approved. Nothing is scheduled, posted or published.**

# VIS1 "Vision" (Swiss standard German): manus

One of nine films of round VIS1: three stories (vision, why, open), each in German (DE), Swiss standard German (CH) and Danish (DK). This is **vision** in **Swiss standard German** (Sie form; the invented company is Alpha AG). 9:16, 1080x1920, 30 fps, 35.0 s. A voiced version and a silent version with the same picture and the same short texts on screen.

The idea: you ask for a report; Krusgraph reads the tables in OneLake, proposes keys and links by fixed rules and counts them on the rows; a dry run where nothing is created; the person says yes; pipeline, semantic model and report are built and compared with the dry run, which is the receipt.

## Voice

**Stimme KI-generiert.** The voice is **"Lea Voss"** (voice_id `BWfLElHIfDtE09FrC6tz`, listed as "Lea Voss - Science & Technology" in the ElevenLabs voice library), generated with the model **eleven_v4** (`vo-ch.mp3`, 24.1 s, take 1 of one generation): a German voice (the same voice as FV5-CH); it speaks standard German, not dialect. The speech is AI-generated, not a recording of someone reading this text, and the film imitates no real person. The line "Stimme KI-generiert." is in the fine print of the end card of the voiced version and in captions.txt.

**The Swiss standard German has to be checked by a native speaker before anything is posted** (nobody has listened to the voice; it was placed and measured).

## What is said, and where

| # | Scene | Spoken | Voice on the film | In English |
| --- | --- | --- | --- | --- |
| 1 | 0.0–3.2 s | "Sie fragen nach einem Bericht." | 0.35–2.01 s | You ask for a report. |
| 2 | 3.2–7.2 s | "Krusgraph liest Ihre Tabellen in OneLake." | 3.55–6.01 s | Krusgraph reads your tables in OneLake. |
| 3 | 7.2–13.7 s | "Schlüssel und Verknüpfungen werden nach festen Regeln vorgeschlagen und an den Zeilen nachgezählt." | 7.55–13.07 s | Keys and links are proposed by fixed rules and counted on the rows. |
| 4 | 13.7–19.8 s | "Dann ein Probelauf: Sie sehen, was entstehen würde. Noch wird nichts erstellt." | 14.05–19.17 s | Then a dry run: you see what would be created. Nothing is created yet. |
| 5 | 19.8–22.8 s | "Sie sagen Ja." | 20.15–21.12 s | You say yes. |
| 6 | 22.8–30.6 s | "Pipeline, semantisches Modell und Bericht werden gebaut und mit dem Probelauf verglichen. Das ist Ihre Quittung." | 23.15–29.92 s | Pipeline, semantic model and report are built and compared with the dry run. That is your receipt. |
| 7 | 30.6–35.0 s | (no voice) | | End card |

The whole text as sent to the voice model (55 words): "Sie fragen nach einem Bericht. Krusgraph liest Ihre Tabellen in OneLake. Schlüssel und Verknüpfungen werden nach festen Regeln vorgeschlagen und an den Zeilen nachgezählt. Dann ein Probelauf: Sie sehen, was entstehen würde. Noch wird nichts erstellt. Sie sagen Ja. Pipeline, semantisches Modell und Bericht werden gebaut und mit dem Probelauf verglichen. Das ist Ihre Quittung."

The tempo of the voice is not changed; each sentence is placed in its own scene (`../2026-12-05-vis1-source/timings.py`).

## Text on screen

| # | Scene | On screen |
| --- | --- | --- |
| 1 | 0.0–3.2 s | "Sie fragen nach einem Bericht." / "Alpha AG · Ihre Frage" / "Ein Bericht: Umsatz pro Kunde." |
| 2 | 3.2–7.2 s | "Krusgraph liest Ihre Tabellen in OneLake." / "OneLake" / "Lakehouse: customers, orders, order_lines" |
| 3 | 7.2–13.7 s | "Feste Regeln. An den Zeilen gezählt." / "Schlüssel: customers.customer_id" / "Regel K2" / "1’204 von 1’204 eindeutig" / "Verknüpfung: orders.customer_id → customers" / "Regel R1" / "3’480 von 3’480 Zeilen finden ihren Kunden" |
| 4 | 13.7–19.8 s | "Zuerst ein Probelauf." / "Noch wird nichts erstellt." / "Probelauf: würde erstellen" / "Pipeline: alpha_umsatz" / "Semantisches Modell: Alpha Umsatz" / "Bericht: Umsatz pro Kunde" |
| 5 | 19.8–22.8 s | "Sie sagen Ja." / "Namen ändern" / "Ja, erstellen" |
| 6 | 22.8–30.6 s | "Gebaut. Mit dem Probelauf verglichen." / "Pipeline · erstellt: alpha_umsatz" / "Semantisches Modell · erstellt: Alpha Umsatz" / "Bericht · erstellt: Umsatz pro Kunde" / "Quittung: 3 von 3 wie im Probelauf" |
| 7 | 30.6–35.0 s | "Krusgraph" / "Fragen. Kontrollieren. Ja sagen." / "Erst zählen. Dann bauen." / "krusgraph.com" / "Illustration mit synthetischen Daten; Alpha AG ist erfunden. Krusgraph ist unabhängig und nicht mit Microsoft verbunden." / (voiced version only) Stimme KI-generiert. |

On every scene but the end card: "Krusgraph" with our own mark, top left, and the flow strip at the bottom, OneLake on the left and the flow going right: OneLake → Lakehouse- Tabellen → Verknüpfungen → Pipeline → Semantisches Modell → Bericht.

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

1. The Swiss standard German wording, on screen and spoken (a native speaker reads and listens).
2. The voice and its level against the sound, on a phone.
3. The use of Microsoft's Fabric icons in a film (storyboard.md, "Icons").
4. "Pipeline, semantic model and report are built": each tool is tried on its own; the whole chain has not been filmed on a real workspace, the picture is an illustration.

Files: `krusgraph-vis1-vision-ch-9x16-vo.mp4` sha256 `fcd5686f0ba16811bd0beaed9f5df93fddfc39d84d3cbb8169f4e17778e46e7f`; `krusgraph-vis1-vision-ch-9x16.mp4` sha256 `734927c033fb7bacda2e25e4e3ee436de0a2798d87658cfe7539ab84a8a08cad`.
