2026-12-05, round FV5-CH. DRAFT film script for the founder's review. **Not approved. Nothing is scheduled, posted or published.**

# FV5-CH "Kafipause": manus

The Swiss version of FV5 "Fika" (PR #309, branch `claude/fv5-fika-film`, `social/films/2026-12-05-fv5-fika/`): the same
story, scenes, timing, picture and sound, with the on-screen text in **Swiss standard German** for a B2B audience in
German-speaking Switzerland. Swiss conventions: no sharp s (Eszett) anywhere, always "ss" (the film happens to need none), "Sie"
form, Swiss usage where there is one ("Innendienst", "Auftrag", "Termin"). Two Swiss German words carry the joke, as
"Fika." and "Lagom." did in FV5: **"Kafipause."** in scene 6 and **"Gäbig."** as the very last word. Silent film with
on-screen text and a synthesized sound, 9:16, 35.5 s (the same length as FV5).

**Grundaren kontrollerar dialektorden.**

## Swiss German words (dialect) in the film

| Word | Where | Meaning | Note |
| --- | --- | --- | --- |
| **Kafipause** | Scene 6, headline; cover | Coffee break (Swiss German "Kafi" = Kaffee, coffee). Stands in for "Fika." | Understood all over German-speaking Switzerland. An alternative with more local colour is "Znüni" (the mid-morning break, literally "at nine"), but it names a time of day, so Kafipause was kept |
| **Gäbig** | Scene 8, last word | Handy, practical, convenient; "just right and easy" (Bernese and wider Swiss German). Stands in for "Lagom." | An adjective, so "Gäbig." alone reads as "Handy." / "Neat."; it is not the same as lagom ("just the right amount"), which is why "Gerade genug Klicks." comes first |
| **Kafi** | Inside "Kafipause" | Coffee | Not used on its own |

Everything else is Swiss standard German (Schweizer Hochdeutsch), not dialect.

**The idea (the founder's).** Someone in the sales office (Innendienst) of an invented company, Alpha AG, who is not
technical, wants to see which customer (from the CRM) was promised which delivery date (from the ERP). He asks in a chat
for a Power BI report. Krusgraph finds the tables, checks the link, shows a dry run with the names, he says "Ja,
erstellen", goes for a Kafipause, and when he is back the pipeline, the semantic model (his data product) and the report
are there.

## Scenes in short (German on screen, English in brackets)

| # | Time | On screen |
| --- | --- | --- |
| 1 | 0.0–3.6 s | Finished title card from the first frame: "Alpha AG, Innendienst" / "Welchem Kunden wurde welcher Termin zugesagt?" (Which customer was promised which date?). Two neutral boxes pop in: CRM "Kunden" (customers), ERP "Aufträge, zugesagte Liefertermine" (orders, promised delivery dates) |
| 2 | 3.6–7.0 s | "Beides liegt schon in Fabric." (Both are already in Fabric.) / "Von Ihrem Team gespiegelt oder geladen. Krusgraph liest die Tabellen in Fabric und greift nicht auf das CRM oder das ERP zu." (Mirrored or loaded there by your team. Krusgraph reads the tables in Fabric and does not access the CRM or the ERP.) Three tables drop into `sales_lh`: customers *aus dem CRM*, sales_orders *aus dem ERP*, order_lines *aus dem ERP* |
| 3 | 7.0–11.4 s | "Einfach fragen." (Just ask.) Placeholder "Ihre Frage…"; typed and sent: "Ein Power BI-Bericht: Kunde, Auftrag, zugesagter Liefertermin." |
| 4 | 11.4–17.2 s | "Krusgraph findet die Tabellen." / "Gefunden in sales_lh: customers, sales_orders, order_lines." / "Jeder Auftrag ist über customer_id mit seinem Kunden verknüpft. An den Zeilen geprüft." (Each order links to its customer by customer_id. Checked on the rows.) / pills "Ihre Daten", "Prüfen", "Entscheiden" ticked |
| 5 | 17.2–22.6 s | "Zuerst ein Probelauf." (Dry run first.) / "Noch wird nichts erstellt." / "Mit Ihrem Ja erstellt Krusgraph:" / "Pipeline, läuft einmal: alpha_orders" / "Semantisches Modell: Alpha Aufträge" / "Power BI-Bericht: Zugesagte Termine" / buttons "Namen ändern" and **"Ja, erstellen"**; he taps it; his bubble "Ja, erstellen." |
| 6 | 22.6–26.0 s | "**Kafipause.**" A coffee cup. "Inzwischen baut Krusgraph in Ihrem Fabric-Arbeitsbereich, mit Ihrer eigenen Anmeldung." (Meanwhile Krusgraph builds in your Fabric workspace, with your own sign-in.) |
| 7 | 26.0–31.0 s | "Zurück. Fertig." (Back. Done.) / "Datenpipeline: erstellt, einmal gelaufen" / "Semantisches Modell: Ihr Datenprodukt" / "Power BI-Bericht: Zugesagte Termine"; the report "Zugesagte Termine": Kunde / Auftrag / Zugesagt: Beta AG 10021 12. Dez., Gamma AG 10022 15. Dez., Delta AG 10023 19. Dez. (invented) / "Zurückgelesen und mit dem Probelauf verglichen." (Read back and compared with the dry run.) |
| 8 | 31.0–35.5 s | Logo, "Krusgraph", "Fragen. Namen prüfen. Ja sagen." (Ask. Check the names. Say yes.), krusgraph.com, fine print, "Gerade genug Klicks." (Just enough clicks.) and last **"Gäbig."** |

Fine print (scene 8): "Demo mit synthetischen Daten; Alpha AG und ihre Kunden sind erfunden. Krusgraph ist unabhängig
und nicht mit Microsoft verbunden. Stimme KI-generiert." (Demo on synthetic data; Alpha AG and its customers are
invented. Krusgraph is independent and not affiliated with Microsoft. AI-generated voice.) The last line was added in
round FV5-VO, only in the voiced version.

## Voiceover (round FV5-VO, 2026-12-05)

A second version, `krusgraph-fv5-ch-kafipause-9x16-vo.mp4`, carries a spoken voiceover; the silent version stays as
it was. **Stimme KI-generiert.** The voice is **"Lea Voss"**, a synthetic voice from the ElevenLabs voice library,
generated with the model **eleven_v4** in standard German (`source/vo-ch.mp3`, 29.8 s). It is not a recording of a
person and no real person is imitated. The founder checks the German and listens to it before anything is posted.

What is said, one sentence per scene (times on the film, from `source/mix_vo.py`):

| # | Scene | Spoken | Voice on the film |
| --- | --- | --- | --- |
| 1 | 0.0–3.6 s | "Welchem Kunden wurde welcher Termin zugesagt?" | 0.25–2.95 s |
| 2 | 3.6–7.0 s | "Kunden und Aufträge liegen schon in Fabric." | 3.85–6.36 s |
| 3 | 7.0–11.4 s | "Fragen Sie einfach nach einem Power-BI-Bericht." | 7.25–9.87 s |
| 4 | 11.4–17.2 s | "Krusgraph findet die Tabellen und prüft die Verknüpfung an den Zeilen." | 11.65–15.31 s |
| 5 | 17.2–22.6 s | "Zuerst ein Probelauf: Noch wird nichts erstellt. Sie prüfen die Namen und sagen Ja." | 17.35–22.54 s (pauses shortened to 0.22 s) |
| 6 | 22.6–26.0 s | "Dann: Kafipause." | 22.85–24.42 s |
| 7 | 26.0–31.0 s | "Zurück. Fertig. Pipeline, Modell und Bericht, mit dem Probelauf verglichen." | 26.12–31.15 s (pauses shortened to 0.20 s; ends 0.15 s into scene 8) |
| 8 | 31.0–35.5 s | "Gerade genug Klicks. Gäbig." | 31.70–34.06 s ("Gäbig." with the word on screen) |

The tempo of the voice is not changed. The voice says "Power-BI-Bericht" and "Fragen Sie einfach", the screen
"Power BI-Bericht" and "Einfach fragen."; the spoken lines are shorter than the on-screen text and say nothing the
film does not already show.

Cover (`cover-9x16.jpg`, drawn by `cover()` in `source/film.html`, not a frame of the film): the Krusgraph mark,
"Krusgraph", "**Kafipause.**", "Ein Power BI-Bericht aus Ihren Fabric-Tabellen." (A Power BI report from your Fabric
tables.), "Fragen. Namen prüfen. Ja sagen.", krusgraph.com, three mascots. All of it lies between y 300 and 1500, inside
the middle 3:4 area (y 240 to 1680) that Instagram's profile grid shows.

Product words follow Microsoft's German UI: "Semantisches Modell", "Power BI-Bericht", "Datenpipeline",
"Arbeitsbereich". "Probelauf" is our word for dry run (Microsoft has none for it).

## What backs each claim (as in FV5, checked in the repository on 5 December 2026)

| Claim in the film | Backed by |
| --- | --- |
| The tables are already in Fabric; Krusgraph does not access the CRM or ERP | README and the server's instructions: Krusgraph reads tables in Fabric (lakehouse, warehouse, SQL database, mirrored database) |
| "Krusgraph findet die Tabellen" | `start` reads the sources itself and suggests one by name rules (SM5, `docs/SMOOTH/PLAN.md`) |
| "Jeder Auftrag ist über customer_id mit seinem Kunden verknüpft. An den Zeilen geprüft." | `plan_backend` infers keys and relationships by fixed rules; `validate_plan` counts them on the rows. Both "Tested end to end" in `fabric_backend/tool_status.py` |
| Ihre Daten, Prüfen, Entscheiden; Probelauf before anything is created | The guided path's five steps (SM2); every creating tool answers with a dry run and changes Fabric only with `dry_run=false` after the person's yes |
| "Pipeline, läuft einmal" | `create_pipeline` creates three notebooks and a pipeline; it runs only with `run_once` and the confirm code of its dry run ("Tried live") |
| Semantisches Modell, Power BI-Bericht | `create_semantic_model` ("Tried live", created live 29 October 2026); `create_report` binds a report to the model ("Tried live", the page with visuals 7 November 2026) |
| "Zurückgelesen und mit dem Probelauf verglichen." | `verify_build` reads back what was built and compares it with the dry run, by rules ("Tried live") |
| "mit Ihrer eigenen Anmeldung" | Krusgraph runs with the signed-in user's own Microsoft sign-in and permissions |

No time, number, saving or comparison is claimed. No logos: every icon is drawn for the film (as in FV2), the Krusgraph
mark and mascots are our own. No real person, customer or employer.

## What the founder approves

1. **The dialect words**: "Kafipause." and "Gäbig." (table above), and whether a Swiss reader takes "Gäbig." as the
   punchline it is meant to be. Ideally a native speaker from Bern or Zurich reads the film once.
2. The German wording, especially "Innendienst" for the order desk, "Probelauf" for dry run, "Gerade genug Klicks." for
   "Just enough clicks." and "nicht mit Microsoft verbunden" for "not affiliated with Microsoft".
3. FV5's own open points still hold here: one lakehouse rather than two sources; the report picture is illustrative;
   "Kafipause" is not a time (the film states no duration); "einmal gelaufen" (the full chain has not been filmed on a
   real workspace; each tool is "Tried live" on its own).
4. The cover (`cover-9x16.jpg`) and that the film now opens on a finished title card (FV5 faded in from a dark frame).
5. Watch and listen on a phone (the sound is FV5's, unchanged; nobody has listened to it yet, it was only measured).
6. Whether a Swiss post should carry the English caption as well, or only the German one.

Voiced file: `krusgraph-fv5-ch-kafipause-9x16-vo.mp4`, sha256 `a65a6cf942ea06535dc65a736ca28374058ef29a47beba2bcd5cfc8080c35b40`.

File: `krusgraph-fv5-ch-kafipause-9x16.mp4`, sha256 `5e593387ceb91ec07f4d27880e920ee3d3405098a7312c20687b6009e227a7ec`.
