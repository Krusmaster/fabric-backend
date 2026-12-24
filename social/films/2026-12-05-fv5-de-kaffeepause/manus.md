2026-12-05, round FV5-DE. DRAFT film script for the founder's review. **Not approved. Nothing is scheduled, posted or published.**

# FV5-DE "Kaffeepause": manus

The German (Germany) version of FV5 "Fika" (`social/films/2026-12-05-fv5-fika/`, PR #309), for the market around
Heidelberg and München. Same story, same scenes, same pictures and the same sound; every on-screen text is in standard
German as written in Germany (Duden spelling, ß where it belongs; no Swiss ss). Silent film with on-screen text and a
synthesized sound, 9:16, **36.5 s**: FV5's 35.5 s plus a 1.0 s title card at the start, so the first frame is a finished
title card and not an empty dark frame. The title card is also the cover.

**Grundaren kontrollerar tyskan.** (The founder checks the German before anything is posted; no native speaker has read it yet.)

The cities are named only in the captions and hashtags, never in the picture: no skyline, no landmark, no real company
and no logo is shown.

## Choices

- **Sie, not du.** FV5 talks to the viewer in short imperatives ("Just ask.", "Say yes."). In German B2B text to
  order desks, controllers and IT leads in the Mittelstand, *Sie* is the expected default on LinkedIn and in the
  product; *du* reads as start-up or consumer. Imperatives keep it short anyway ("Fragen Sie einfach.", and on the
  end card the infinitive style "Fragen. Namen prüfen. Ja sagen.", which needs no pronoun).
- **"Kaffeepause." instead of "Fika."** Understood everywhere in Germany, fits the coffee cup in the picture, and does
  not pick one region. **Alternative: "Brotzeit."** (Bavarian for a snack break with bread, cheese or sausage) would land
  better in München but less in Heidelberg (Baden-Württemberg says *Vesper*), and the picture would need a Brezn or a
  board instead of the cup. Kept as an option for a München-only cut.
- **"Passt." instead of "Lagom."** South German everyday word for "that fits, that's fine, just right"; common in
  Bavaria and Baden-Württemberg alike, and as understated as *lagom*.
- **"Nicht mehr Klicks als nötig." instead of "Just enough clicks."** ("No more clicks than needed.") A natural German
  turn; the literal "Gerade genug Klicks." sounds translated.
- **"Probelauf" for dry run.** "Trockenlauf" exists but is rarer in software; "Testlauf" could be read as testing the data.
- **"Power-BI-Bericht"** is the Duden hyphenation of a compound with a multi-word name. Microsoft's German UI writes
  "Power BI-Bericht"; the founder may prefer that.
- **Table names stay English** (`sales_lh`, `customers`, `sales_orders`, `order_lines`, `customer_id`, `alpha_orders`):
  they are identifiers in the user's Fabric workspace, shown as such. The display names Krusgraph proposes ("Alpha
  Aufträge", "Zugesagte Termine") are German, as a German user would type them.
- Dates in the report are German short dates (12.12., 15.12., 19.12.).

## Regional and chosen words (with meaning)

| Word | Where | Meaning |
| --- | --- | --- |
| Kaffeepause | scene 6, title card | coffee break; standard German, used everywhere |
| Brotzeit (alternative, not used) | manus only | Bavarian: a snack break with bread, cheese, sausage; in Heidelberg one says *Vesper* |
| Passt. | last word | south German (Bavaria, Baden-Württemberg): "that fits / that's fine / just right" |
| Auftragsannahme | scene 1 | order desk (order intake); *Innendienst* is the wider sales-office word |
| Probelauf | scenes 5, 7 | dry run, literally "trial run" |
| Arbeitsbereich | scene 6 | Fabric's German term for workspace |
| Anmeldung | scene 6 | sign-in |
| Semantisches Modell | scenes 5, 7 | Fabric's German term for semantic model |
| zugesagt / Liefertermin | scenes 1, 3, 5, 7 | promised / delivery date |
| GmbH | everywhere | German limited company (as AB in Sweden); Alpha, Beta, Gamma and Delta GmbH are invented |

## Scenes in short (times on the film, title card included)

| # | Time | On screen |
| --- | --- | --- |
| 0 | 0.0–1.0 s | Title card: Krusgraph mark, "Krusgraph", "Kaffeepause.", a coffee cup, "Ein Power-BI-Bericht aus Ihren Tabellen in Fabric." (also the cover) |
| 1 | 1.0–4.6 s | "Alpha GmbH, Auftragsannahme" / "Welchem Kunden wurde welcher Termin zugesagt?" / CRM: Kunden / ERP: Aufträge, zugesagte Liefertermine |
| 2 | 4.6–8.0 s | "Beide liegen schon in Fabric." / "Von Ihrem Team dorthin gespiegelt oder geladen. Krusgraph liest sie in Fabric und holt nichts aus dem CRM oder dem ERP." / `sales_lh`: customers *aus dem CRM*, sales_orders *aus dem ERP*, order_lines *aus dem ERP* |
| 3 | 8.0–12.4 s | "Fragen Sie einfach." Typed and sent: "Einen Power-BI-Bericht: Kunde, Auftrag, zugesagter Liefertermin." (placeholder "Ihre Frage …") |
| 4 | 12.4–18.2 s | "Krusgraph findet die Tabellen." / "Gefunden in sales_lh: customers, sales_orders, order_lines." / "Jeder Auftrag ist über customer_id mit seinem Kunden verknüpft. An den Zeilen geprüft." / Ihre Daten ✓ Prüfen ✓ Entscheiden ✓ |
| 5 | 18.2–23.6 s | "Zuerst ein Probelauf." / "Noch wird nichts erstellt." / "Mit Ihrem Ja wird erstellt:" / Pipeline, läuft einmal: alpha_orders / Semantisches Modell: Alpha Aufträge / Power-BI-Bericht: Zugesagte Termine / buttons "Namen ändern", **"Ja, erstellen"**; his bubble "Ja, erstellen." |
| 6 | 23.6–27.0 s | "Kaffeepause." A coffee cup. "Währenddessen baut Krusgraph in Ihrem Fabric-Arbeitsbereich, mit Ihrer eigenen Anmeldung." |
| 7 | 27.0–32.0 s | "Zurück. Fertig." / Datenpipeline: erstellt, einmal gelaufen / Semantisches Modell: Ihr Datenprodukt / Power-BI-Bericht: Zugesagte Termine / report "Zugesagte Termine": Kunde, Auftrag, Zugesagt: Beta GmbH 10021 12.12., Gamma GmbH 10022 15.12., Delta GmbH 10023 19.12. / "Zurückgelesen und mit dem Probelauf verglichen." |
| 8 | 32.0–36.5 s | Mark, "Krusgraph", "Fragen. Namen prüfen. Ja sagen.", "Nicht mehr Klicks als nötig.", last **"Passt."**, krusgraph.com, fine print |

Fine print (scene 8): "Demo mit synthetischen Daten; die Alpha GmbH und ihre Kunden sind erfunden. Krusgraph ist
unabhängig und steht in keiner Verbindung zu Microsoft. Stimme KI-generiert." The last line was added in round FV5-VO,
only in the voiced version.

## Voiceover (round FV5-VO, 2026-12-05)

A second version, `krusgraph-fv5-de-kaffeepause-9x16-vo.mp4`, carries a spoken voiceover; the silent version stays as
it was. **Stimme KI-generiert.** The voice is **"Bertil"**, a synthetic Swedish narrator voice from the ElevenLabs voice
library, generated with the model **eleven_v4** (`source/vo-de.mp3`, 29.0 s). **A Swedish voice reading German, with a
Swedish accent on purpose** (Krusgraph is Swedish; the founder chose it). It is not a recording of a person and no real
person is imitated. The founder checks the German and listens to it before anything is posted.

What is said, one sentence per scene (times on the film, title card included, from `source/mix_vo.py`):

| # | Scene | Spoken | Voice on the film |
| --- | --- | --- | --- |
| 1 | 1.0–4.6 s | "Welchem Kunden wurde welcher Liefertermin zugesagt?" | 1.25–4.18 s (after the title card) |
| 2 | 4.6–8.0 s | "Kunden und Aufträge liegen schon in Fabric." | 4.85–7.15 s |
| 3 | 8.0–12.4 s | "Fragen Sie einfach nach einem Power-BI-Bericht." | 8.25–10.66 s |
| 4 | 12.4–18.2 s | "Krusgraph findet die Tabellen und prüft die Verknüpfung an den Zeilen." | 12.65–16.16 s |
| 5 | 18.2–23.6 s | "Zuerst ein Probelauf: Noch wird nichts erstellt. Sie prüfen die Namen und sagen Ja." | 18.45–23.40 s (pauses shortened to 0.25 s) |
| 6 | 23.6–27.0 s | "Dann: Kaffeepause." | 23.85–25.30 s |
| 7 | 27.0–32.0 s | "Zurück. Fertig. Pipeline, Modell und Bericht, mit dem Probelauf verglichen." | 27.20–31.75 s (pauses shortened to 0.22 s) |
| 8 | 32.0–36.5 s | "Nicht mehr Klicks als nötig. Passt." | 32.62–34.90 s ("Passt." with the word on screen) |

The tempo of the voice is not changed. The spoken lines are shorter than the on-screen text and say nothing the film
does not already show.

## The truth lines, FV5 to German

| FV5 (English) | FV5-DE |
| --- | --- |
| Both are already in Fabric. Mirrored or loaded there by your team. Krusgraph reads them in Fabric; it does not fetch from the CRM or the ERP. | Beide liegen schon in Fabric. Von Ihrem Team dorthin gespiegelt oder geladen. Krusgraph liest sie in Fabric und holt nichts aus dem CRM oder dem ERP. |
| Each order links to its customer by customer_id. Checked on the rows. | Jeder Auftrag ist über customer_id mit seinem Kunden verknüpft. An den Zeilen geprüft. |
| Dry run first. Nothing is created yet. With your yes, it creates: | Zuerst ein Probelauf. Noch wird nichts erstellt. Mit Ihrem Ja wird erstellt: |
| Yes, build (before the break) | Ja, erstellen (before the Kaffeepause) |
| Meanwhile, Krusgraph builds in your Fabric workspace, with your own sign-in. | Währenddessen baut Krusgraph in Ihrem Fabric-Arbeitsbereich, mit Ihrer eigenen Anmeldung. |
| Read back and compared with the dry run. (verify_build) | Zurückgelesen und mit dem Probelauf verglichen. |
| Demo on synthetic data; Alpha AB and its customers are invented. Krusgraph is independent and not affiliated with Microsoft. | Demo mit synthetischen Daten; die Alpha GmbH und ihre Kunden sind erfunden. Krusgraph ist unabhängig und steht in keiner Verbindung zu Microsoft. |

What backs each claim is FV5's table (`social/films/2026-12-05-fv5-fika/manus.md`, checked 5 December 2026); this film
claims nothing more. No time, number, saving or comparison is claimed; none of *bewährt*, *integriert mit*,
*zusammen mit*, *sicherer*, *zertifiziert* or *Partner* is used. No other company is compared or named except Microsoft
in the disclaimer and the product names Fabric and Power BI.

## What the founder approves

1. **The German**, line by line (Grundaren kontrollerar tyskan), and Sie rather than du.
2. **"Kaffeepause." or "Brotzeit."** (and with Brotzeit, a Brezn instead of the cup).
3. **"Passt."** as the closing word, and "Nicht mehr Klicks als nötig." for "Just enough clicks.".
4. **"Power-BI-Bericht" (Duden) or "Power BI-Bericht" (Microsoft's German UI).**
5. **The 1.0 s title card** at the start (36.5 s in all, FV5 is 35.5 s), which is also the cover.
6. FV5's open questions hold here too: one lakehouse rather than two sources, the illustrative report picture, the
   Kaffeepause is not a duration, and "einmal gelaufen" (each tool tried live on its own, the full chain not filmed).
7. Watch and listen on a phone; the sound is FV5's with a soft pad under the title card, measured but not listened to.

Voiced file: `krusgraph-fv5-de-kaffeepause-9x16-vo.mp4`, sha256 `663d2e4c3d7feb78c0c62bc16c6959abcf6ab965ef3ee3d8bf1b907aec5e1971`.

File: `krusgraph-fv5-de-kaffeepause-9x16.mp4`, sha256 `3354be140391a61e8baff430e73dfedb8141b5fd35bd0f09b68edb7a42bc2ede`.
