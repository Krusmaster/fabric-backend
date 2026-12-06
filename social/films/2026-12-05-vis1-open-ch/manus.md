2026-12-05, round VIS1. DRAFT for Gustav's review. **Not approved. Nothing is scheduled, posted or published.**

# VIS1 "Open" (Swiss standard German): manus

One of nine films of round VIS1: three stories (vision, why, open), each in German (DE), Swiss standard German (CH) and Danish (DK). This is **open** in **Swiss standard German** (Sie form; the invented company is Alpha AG). 9:16, 1080x1920, 30 fps, 36.5 s. A voiced version and a silent version with the same picture and the same short texts on screen.

The idea: not being locked to one platform, as a **direction** (README Roadmap and the Vision page, round EXP0). Every scene carries the pill "Richtung · geplant, noch nicht gebaut" and what is planned is drawn dashed and marked "geplant". No date is given.

## Voice

**Stimme KI-generiert.** The voice is **"Lea Voss"** (voice_id `BWfLElHIfDtE09FrC6tz`, listed as "Lea Voss - Science & Technology" in the ElevenLabs voice library), generated with the model **eleven_v4** (`vo-ch.mp3`, 22.8 s, take 1 of one generation): a German voice (the same voice as FV5-CH); it speaks standard German, not dialect. The speech is AI-generated, not a recording of someone reading this text, and the film imitates no real person. The line "Stimme KI-generiert." is in the fine print of the end card of the voiced version and in captions.txt.

**The Swiss standard German has to be checked by a native speaker before anything is posted** (nobody has listened to the voice; it was placed and measured).

## What is said, and where

| # | Scene | Spoken | Voice on the film | In English |
| --- | --- | --- | --- | --- |
| 1 | 0.0–5.4 s | "Was Sie über Ihre Daten herausfinden, soll Sie nicht an eine Plattform binden." | 0.35–4.74 s | What you find out about your data should not tie you to one platform. |
| 2 | 5.4–10.8 s | "Für Krusgraph ist das eine Richtung: geplant, noch nicht gebaut." | 5.75–10.11 s | For Krusgraph that is a direction: planned, not built yet. |
| 3 | 10.8–16.6 s | "Die Idee: Ontologie und Datenprodukt in offenen Formaten exportieren." | 11.15–15.91 s | The idea: export the ontology and the data product in open formats. |
| 4 | 16.6–23.5 s | "Jede Datei trägt die Regel hinter jedem Schlüssel und jeder Verknüpfung und die gezählten Zeilen." | 16.95–22.86 s | Each file carries the rule behind every key and every link, and the counted rows. |
| 5 | 23.5–27.7 s | "Eine Quittung, die Sie mitnehmen können." | 23.85–25.95 s | A receipt you can take with you. |
| 6 | 27.7–32.1 s | (no voice) | | What exists today, as text on screen |
| 7 | 32.1–36.5 s | (no voice) | | End card |

The whole text as sent to the voice model (53 words): "Was Sie über Ihre Daten herausfinden, soll Sie nicht an eine Plattform binden. Für Krusgraph ist das eine Richtung: geplant, noch nicht gebaut. Die Idee: Ontologie und Datenprodukt in offenen Formaten exportieren. Jede Datei trägt die Regel hinter jedem Schlüssel und jeder Verknüpfung und die gezählten Zeilen. Eine Quittung, die Sie mitnehmen können."

The tempo of the voice is not changed; each sentence is placed in its own scene (`../2026-12-05-vis1-source/timings.py`).

## Text on screen

| # | Scene | On screen |
| --- | --- | --- |
| 1 | 0.0–5.4 s | "Nicht an eine Plattform gebunden." / "eine Plattform" / "Ihr kontrollierter Plan" / "Schlüssel, Verknüpfungen, Regeln" |
| 2 | 5.4–10.8 s | "Eine Richtung für Krusgraph." / "Geplant" / "Noch nicht gebaut" |
| 3 | 10.8–16.6 s | "Die Idee: Export in offenen Formaten." / "Ontologie" / "Datenprodukt" / "Ontologie · Ossie (YAML) (geplant)" / "Datenprodukt · ODPS (geplant)" / "daraus: OWL · SHACL · LinkML" |
| 4 | 16.6–23.5 s | "Jede Datei trägt Regel und gezählte Zeilen." / "Skizze · geplant" / "Verknüpfung: orders.customer_id → customers" / "Regel: R1" / "gezählt: 3’480 von 3’480" |
| 5 | 23.5–27.7 s | "Eine Quittung zum Mitnehmen." / "Fabric" / "andere Plattform, andere Organisation" / "plan.yaml (geplant)" |
| 6 | 27.7–32.1 s | "Heute schon da:" / "Ossie-Export und -Import (YAML)" / "Ontologie als OWL-Entwurf (Turtle)" / "Datenvertrag nach ODCS" / "dbt-Schema" |
| 7 | 32.1–36.5 s | "Krusgraph" / "Richtung, noch nicht gebaut." / "krusgraph.com" / "Illustration mit synthetischen Daten; Alpha AG ist erfunden. Krusgraph ist unabhängig und nicht mit Microsoft oder der Apache Software Foundation verbunden." / (voiced version only) Stimme KI-generiert. |

On every scene but the end card: "Krusgraph" with our own mark, top left, and the flow strip at the bottom, OneLake on the left and the flow going right: OneLake → Lakehouse- Tabellen → Verknüpfungen → Ontologie → Datenprodukt → Offene Formate. Top right on every scene, end card included: "Richtung · geplant, noch nicht gebaut".

## What backs each claim (checked in the repository on 5 December 2026)

| In the film | Backed by |
| --- | --- |
| Direction: planned, not built yet | README "Roadmap" and the Vision page, section "Portability: no lock-in to one platform" (round EXP0, PR #310, branch `claude/exp0-portability-vision`, not merged when this was written) |
| Planned: ontology as Ossie (YAML) with the rule and the counted rows, data product description in ODPS, from there OWL, SHACL, LinkML | The same section, "What is planned". Shown dashed and marked "planned" in every scene |
| Exists today: Ossie export and import, OWL draft in Turtle, ODCS data contract, dbt schema | The same section, "What exists today": `docs/OSSIE.md`, `ontology_draft`, `docs/DATA-CONTRACT.md`, `dbt_schema` |
| "A receipt you can take with you" | The planned export only; the file shown ("plan.yaml", "sketch · planned") is an illustration, no such file is written today |

No time, speed, saving or price is stated. The numbers on screen (1 204, 3 480, 600, 1 200) are invented, on synthetic data, and the fine print says so. No customer, person or employer is named. No Microsoft company logo and no logo of another brand.

## What Gustav approves

1. The Swiss standard German wording, on screen and spoken (a native speaker reads and listens).
2. The voice and its level against the sound, on a phone.
3. The use of Microsoft's Fabric icons in a film (storyboard.md, "Icons").
4. That the film may be shown before PR #310 (EXP0) is merged, since it describes that page; and the wording of the direction ("planned, not built yet").

Files: `krusgraph-vis1-open-ch-9x16-vo.mp4` sha256 `5c716c00c0d1272bc13e8b825c745ee7d796fb2fee95e794facc721d1cba7a78`; `krusgraph-vis1-open-ch-9x16.mp4` sha256 `46439269f6e700b603fa8692f90452bac4d3af99d802006f1eb299157fc9011c`.
