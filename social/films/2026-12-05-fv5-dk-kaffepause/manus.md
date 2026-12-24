2026-12-05, round FV5-DK. DRAFT film script for review. **Not approved. Nothing is scheduled, posted or published.**

# FV5-DK "Kaffepause": manus

The Danish version of FV5 "Fika" (`social/films/2026-12-05-fv5-fika/`, PR #309) for the Danish market. **Language:
Danish (rigsdansk)**, B2B tone with "du" (normal in Danish B2B). Same story, scenes, timing (35.5 s), sound and render as
FV5; only the words, the invented names and a small Danish flag change. Silent film with on-screen text and a
synthesized sound, 9:16.

**Danskan kontrolleras av en dansktalande före publicering.**

## Danish key words

| FV5 (English) | FV5-DK (Danish) | Why |
| --- | --- | --- |
| Fika. | **Kaffepause.** | The everyday Danish word for the same break; "fika" is Swedish and not used in Denmark |
| Lagom. (last word) | **Hyggeligt.** | Carries the same warmth and is the Danish word people abroad know, as "lagom" is for Sweden. "Lagom" means "just right"; the line before it, "Lige tilpas mange klik.", now carries that meaning, so the last word can carry the mood. Alternative: **"Tilpas."** (closer to "lagom" in meaning, cooler in tone) |
| Just enough clicks. | **Lige tilpas mange klik.** | "Lige tilpas" is the everyday Danish "just right" |
| Dry run | **Prøvekørsel** | Plain Danish; "tørkørsel" is also used, but is more technical |
| Yes, build | **Ja, byg** | |
| Change names | **Ret navne** | |
| Back. Done. | **Tilbage. Færdig.** | |
| Your data, Check, Decide | **Dine data, Kontrol, Beslut** | The guided path's step pills |
| with your own sign-in | **med dit eget login** | "Login" is the usual Danish IT word |
| Read back and compared with the dry run. | **Læst tilbage og sammenlignet med prøvekørslen.** | |
| Alpha AB, Beta AB, Gamma AB, Delta AB | **Alpha ApS, Beta ApS, Gamma ApS, Delta ApS** | Invented; ApS is the Danish private limited company |

Table names (`sales_lh`, `customers`, `sales_orders`, `order_lines`, `customer_id`, `alpha_orders`) stay as they are:
they are names in a lakehouse, not prose. The created report and model get Danish names ("Lovede datoer",
"Alpha ordrer"), as a Danish user would name them.

## Scenes in short

| # | Time | On screen |
| --- | --- | --- |
| 1 | 0.0–3.6 s | "Alpha ApS, ordrekontoret" / "Hvilken kunde fik lovet hvilken dato?" (on from the first frame) / CRM: kunder / ERP: ordrer, lovede leveringsdatoer |
| 2 | 3.6–7.0 s | "Begge ligger allerede i Fabric." / "Spejlet eller indlæst dér af jeres team. Krusgraph læser dem i Fabric; den henter ikke fra CRM eller ERP." / `sales_lh`: customers *fra CRM*, sales_orders *fra ERP*, order_lines *fra ERP* |
| 3 | 7.0–11.4 s | "Bare spørg." / placeholder "Spørg om hvad som helst…" / typed and sent: "En Power BI-rapport: kunde, ordre, lovet leveringsdato." |
| 4 | 11.4–17.2 s | "Den finder tabellerne." / "Fundet i sales_lh: customers, sales_orders, order_lines." / "Hver ordre er koblet til sin kunde via customer_id. Kontrolleret på rækkerne." / Dine data ✓ Kontrol ✓ Beslut ✓ |
| 5 | 17.2–22.6 s | "Prøvekørsel først." / "Intet er oprettet endnu." / "Med dit ja opretter den:" / Pipeline, kører én gang: alpha_orders / Semantisk model: Alpha ordrer / Power BI-rapport: Lovede datoer / Ret navne, **Ja, byg** (tapped) / bubble "Ja, byg." |
| 6 | 22.6–26.0 s | "Kaffepause." A coffee cup with **a small Dannebrog** on it / "Imens bygger Krusgraph i dit Fabric-workspace, med dit eget login." |
| 7 | 26.0–31.0 s | "Tilbage. Færdig." / Datapipeline: oprettet, kørt én gang / Semantisk model: dit dataprodukt / Power BI-rapport: Lovede datoer / report "Lovede datoer": Kunde, Ordre, Lovet: Beta ApS 10021 12. dec., Gamma ApS 10022 15. dec., Delta ApS 10023 19. dec. / "Læst tilbage og sammenlignet med prøvekørslen." |
| 8 | 31.0–35.5 s | Krusgraph mark / "Krusgraph" / "Spørg. Tjek navnene. Sig ja." / **a small Dannebrog** before krusgraph.com / fine print / "Lige tilpas mange klik." / last **"Hyggeligt."** (33.4 s) |

Fine print (scene 8): "Demo på syntetiske data; Alpha ApS og dens kunder er opdigtede. Krusgraph er uafhængig og ikke
tilknyttet Microsoft. AI-genereret stemme." The last line was added in round FV5-VO, only in the voiced version.

## Voiceover (round FV5-VO, 2026-12-05)

A second version, `krusgraph-fv5-dk-kaffepause-9x16-vo.mp4`, carries a spoken voiceover; the silent version stays as
it was. **AI-genereret stemme.** The voice is **"Isabella"**, a synthetic Danish (Copenhagen) voice from the ElevenLabs
voice library, generated with the model **eleven_v4** (`source/vo-dk.mp3`, 28.8 s). It is not a recording of a person
and no real person is imitated. A Danish speaker checks the Danish and listens to it before anything is posted.

What is said, one sentence per scene (times on the film, from `source/mix_vo.py`):

| # | Scene | Spoken | Voice on the film |
| --- | --- | --- | --- |
| 1 | 0.0–3.6 s | "Hvilken kunde fik lovet hvilken leveringsdato?" | 0.25–2.77 s |
| 2 | 3.6–7.0 s | "Kunder og ordrer ligger allerede i Fabric." | 3.85–6.29 s |
| 3 | 7.0–11.4 s | "Bare spørg om en Power BI-rapport." | 7.25–9.02 s |
| 4 | 11.4–17.2 s | "Krusgraph finder tabellerne og kontrollerer koblingen på rækkerne." | 11.65–14.98 s |
| 5 | 17.2–22.6 s | "Først en prøvekørsel: Intet er oprettet endnu. Du tjekker navnene og siger ja." | 17.35–22.28 s |
| 6 | 22.6–26.0 s | "Så: kaffepause." | 22.85–24.24 s |
| 7 | 26.0–31.0 s | "Tilbage. Færdig. Pipeline, model og rapport, sammenlignet med prøvekørslen." | 26.15–30.79 s (pauses shortened to 0.22 s) |
| 8 | 31.0–35.5 s | "Lige tilpas mange klik. Hyggeligt." | 31.56–33.97 s ("Hyggeligt." with the word on screen) |

The tempo of the voice is not changed. The spoken lines are shorter than the on-screen text and say nothing the film
does not already show.

## The flag

Drawn in the film's own SVG, no image file: red `#C8102E` with a white Nordic cross, 3:1:4.5 across and 3:1:3 down
(8.5 x 7). Two places, both small and still (no waving):

- Scene 6: on the side of the coffee cup, about 50 x 42 px, tilted 4 degrees like a printed mug.
- Scene 8: 51 x 42 px before "krusgraph.com".

## What backs each claim (as in FV5, checked in the repository on 5 December 2026)

| Claim in the film | Backed by |
| --- | --- |
| The tables are already in Fabric; Krusgraph does not fetch from the CRM or ERP | README and the server's instructions: Krusgraph reads tables in Fabric (lakehouse, warehouse, SQL database, mirrored database) |
| "Den finder tabellerne" | `start` reads the sources itself and suggests one by name rules (SM5, `docs/SMOOTH/PLAN.md`) |
| "Hver ordre er koblet til sin kunde via customer_id. Kontrolleret på rækkerne." | `plan_backend` infers keys and relationships by fixed rules; `validate_plan` counts them on the rows |
| Dine data, Kontrol, Beslut; prøvekørsel before anything is created | The guided path's steps (SM2); every creating tool answers with a dry run and changes Fabric only with `dry_run=false` after the person's yes |
| "Pipeline, kører én gang" | `create_pipeline` creates notebooks and a pipeline; it runs only with `run_once` and the confirm code of its dry run |
| Semantisk model, Power BI-rapport | `create_semantic_model`; `create_report` binds a report to the model |
| "Læst tilbage og sammenlignet med prøvekørslen." | `verify_build` reads back what was built and compares it with the dry run, by rules |
| "med dit eget login" | Krusgraph runs with the signed-in user's own Microsoft sign-in and permissions |

No claim of time, numbers, money or comparison is made, in Danish or English. None of the words the docs lint bans, nor a
Danish word for them, is used. No logos, no real company or person.

## What needs a yes before anyone posts

1. **The Danish**: a Danish speaker reads every line on screen and the captions (see the list above).
2. **"Hyggeligt." or "Tilpas."** as the last word.
3. **The flag**: size and the two places (cup and end card).
4. The open points of FV5 apply unchanged: one lakehouse framing, the illustrative report picture, the coffee break is
   not a time, "kørt én gang", and the sound has only been measured, not listened to.

Voiced file: `krusgraph-fv5-dk-kaffepause-9x16-vo.mp4`, sha256 `8f1141d7f34fbbaf869ac48b4bc0d82897f1e4ab4b5e71528a05198bfdd1e112`.

File: `krusgraph-fv5-dk-kaffepause-9x16.mp4`, sha256 `bc58872d6c8cfd8c94a37f116a1cab9f5729acc3d81b832626bce6e86e4a4620`.
