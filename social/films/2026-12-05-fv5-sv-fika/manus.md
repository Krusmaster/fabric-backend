2026-12-05, round FV5-SV. DRAFT film script for the founder's review. **Not approved. Nothing is scheduled, posted or published.**

# FV5-SV "Fika": manus

The Swedish version of FV5 "Fika" (`social/films/2026-12-05-fv5-fika/`, PR #309) for the Swedish market. **Language:
Swedish**, B2B tone with "du" (normal in Swedish B2B). Same story, scenes, timing (35.5 s), sound and render as FV5;
only the words change. Made with the same method as FV5-DK and FV5-CH (round FV5-VO): a silent version with on-screen
text and a synthesized sound, and a voiced version with an AI voice, both 9:16.

## Swedish key words

| FV5 (English) | FV5-SV (Swedish) | Why |
| --- | --- | --- |
| Fika. | **Fika.** | Already Swedish |
| Just enough clicks. / Lagom. | **Inte fler klick än det behövs.** / **Lagom.** | "Lagom" is the Swedish word itself; the line before it says what it means in plain Swedish |
| Dry run | **Provkörning** | Plain Swedish |
| Yes, build / Change names | **Ja, bygg** / **Ändra namn** | |
| Back. Done. | **Tillbaka. Klart.** | |
| Your data, Check, Decide | **Dina data, Kontroll, Beslut** | The guided path's step pills |
| Fabric workspace, with your own sign-in | **Fabric-arbetsyta, med din egen inloggning** | "Arbetsyta" is the word in Fabric's Swedish interface |
| Read back and compared with the dry run. | **Läst tillbaka och jämfört med provkörningen.** | |
| Alpha AB, Beta AB, Gamma AB, Delta AB | unchanged | Invented; AB is already Swedish |

Table names (`sales_lh`, `customers`, `sales_orders`, `order_lines`, `customer_id`, `alpha_orders`) stay as they are:
they are names in a lakehouse, not prose. The created report and model get Swedish names ("Utlovade datum",
"Alpha order"), as a Swedish user would name them.

## Scenes in short

| # | Time | On screen |
| --- | --- | --- |
| 1 | 0.0–3.6 s | "Alpha AB, orderkontoret" / "Vilken kund lovades vilket datum?" (on from the first frame) / CRM: kunder / ERP: order, utlovade leveransdatum |
| 2 | 3.6–7.0 s | "Båda ligger redan i Fabric." / "Speglade eller inlästa där av ert team. Krusgraph läser dem i Fabric; den hämtar inte från CRM eller ERP." / `sales_lh`: customers *från CRM*, sales_orders *från ERP*, order_lines *från ERP* |
| 3 | 7.0–11.4 s | "Fråga bara." / placeholder "Fråga vad som helst…" / typed and sent: "En Power BI-rapport: kund, order, utlovat leveransdatum." |
| 4 | 11.4–17.2 s | "Den hittar tabellerna." / "Hittade i sales_lh: customers, sales_orders, order_lines." / "Varje order kopplas till sin kund via customer_id. Kontrollerat på raderna." / Dina data ✓ Kontroll ✓ Beslut ✓ |
| 5 | 17.2–22.6 s | "Provkörning först." / "Inget skapas än." / "Med ditt ja skapar den:" / Pipeline, körs en gång: alpha_orders / Semantisk modell: Alpha order / Power BI-rapport: Utlovade datum / Ändra namn, **Ja, bygg** (tapped) / bubble "Ja, bygg." |
| 6 | 22.6–26.0 s | "Fika." A coffee cup / "Under tiden bygger Krusgraph i din Fabric-arbetsyta, med din egen inloggning." |
| 7 | 26.0–31.0 s | "Tillbaka. Klart." / Datapipeline: skapad, körd en gång / Semantisk modell: din dataprodukt / Power BI-rapport: Utlovade datum / report "Utlovade datum": Kund, Order, Utlovat: Beta AB 10021 12 dec., Gamma AB 10022 15 dec., Delta AB 10023 19 dec. / "Läst tillbaka och jämfört med provkörningen." |
| 8 | 31.0–35.5 s | Krusgraph mark / "Krusgraph" / "Fråga. Kolla namnen. Säg ja." / krusgraph.com / fine print / "Inte fler klick än det behövs." / last **"Lagom."** (33.4 s) |

Fine print (scene 8): "Demo på syntetiska data; Alpha AB och dess kunder är påhittade. Krusgraph är oberoende och inte
knutet till Microsoft. Rösten är AI-genererad." It is the same in both versions (the page holds one fine print).

## Voiceover

`krusgraph-fv5-sv-fika-9x16-vo.mp4` carries a spoken voiceover; `krusgraph-fv5-sv-fika-9x16.mp4` is silent apart from
the synthesized sound. **Rösten är AI-genererad.** The voice is **"Bertil"**, a synthetic Swedish narrator voice from
the ElevenLabs voice library, generated with the model **eleven_v4** (`source/vo-sv.mp3`, 30.2 s). It is not a
recording of a person and no real person is imitated.

What is said, one sentence per scene (times on the film, from `source/mix_vo.py`):

| # | Scene | Spoken | Voice on the film |
| --- | --- | --- | --- |
| 1 | 0.0–3.6 s | "Vilken kund lovades vilket leveransdatum?" | 0.25–3.17 s |
| 2 | 3.6–7.0 s | "Kunder och order ligger redan i Fabric." | 3.85–6.38 s |
| 3 | 7.0–11.4 s | "Fråga bara efter en Power BI-rapport." | 7.25–9.56 s |
| 4 | 11.4–17.2 s | "Krusgraph hittar tabellerna och kontrollerar kopplingen på raderna." | 11.65–15.17 s |
| 5 | 17.2–22.6 s | "Först en provkörning: Inget skapas än. Du kollar namnen och säger ja." | 17.35–22.29 s (pauses shortened to 0.30 s) |
| 6 | 22.6–26.0 s | "Sen: fika." | 22.85–24.09 s |
| 7 | 26.0–31.0 s | "Tillbaka. Klart. Pipeline, modell och rapport, jämförda med provkörningen." | 26.08–31.21 s (pauses shortened to 0.20 s) |
| 8 | 31.0–35.5 s | "Inte fler klick än det behövs. Lagom." | 31.50–34.41 s ("Lagom." at 33.54 s, with the word on screen) |

The tempo of the voice is not changed. The spoken lines say nothing the film does not already show.

## What backs each claim (as in FV5, checked in the repository on 5 December 2026)

| Claim in the film | Backed by |
| --- | --- |
| The tables are already in Fabric; Krusgraph does not fetch from the CRM or ERP | README and the server's instructions: Krusgraph reads tables in Fabric (lakehouse, warehouse, SQL database, mirrored database) |
| "Den hittar tabellerna" | `start` reads the sources itself and suggests one by name rules (SM5, `docs/SMOOTH/PLAN.md`) |
| "Varje order kopplas till sin kund via customer_id. Kontrollerat på raderna." | `plan_backend` infers keys and relationships by fixed rules; `validate_plan` counts them on the rows |
| Dina data, Kontroll, Beslut; provkörning before anything is created | The guided path's steps (SM2); every creating tool answers with a dry run and changes Fabric only with `dry_run=false` after the person's yes |
| "Pipeline, körs en gång" | `create_pipeline` creates notebooks and a pipeline; it runs only with `run_once` and the confirm code of its dry run |
| Semantisk modell, Power BI-rapport | `create_semantic_model`; `create_report` binds a report to the model |
| "Läst tillbaka och jämfört med provkörningen." | `verify_build` reads back what was built and compares it with the dry run, by rules |
| "med din egen inloggning" | Krusgraph runs with the signed-in user's own Microsoft sign-in and permissions |

No claim of time, speed, saving, cost or comparison is made, in Swedish or English. The film does not say that nothing
leaves Fabric or that rows are never read; it names no partnership or certification and no price. No logos, no real
company, person or employer.

## What the founder approves

1. **The Swedish**: every line on screen, the spoken lines and the captions.
2. **The voice**: "Bertil" (eleven_v4); listen to the voiced version on a phone. Nobody has listened to it yet; it was
   measured.
3. The open points of FV5 apply unchanged: one lakehouse framing, the illustrative report picture, the fika is not a
   time, "körd en gång", and the sound has only been measured, not listened to.

Voiced file: `krusgraph-fv5-sv-fika-9x16-vo.mp4`, sha256 `542d75a49d83c58519b701267f407864d3944be5874f5d5047507bea45218fd0`.

File: `krusgraph-fv5-sv-fika-9x16.mp4`, sha256 `5a2447f61ee9396e60c19917a660f502e64242b94ac8db79b9e2ac58d118eb35`.
