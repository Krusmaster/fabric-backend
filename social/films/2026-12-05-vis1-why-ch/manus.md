2026-12-05, round VIS1. DRAFT for the founder's review. **Not approved. Nothing is scheduled, posted or published.**

# VIS1 "Why" (Swiss standard German): manus

One of nine films of round VIS1: three stories (vision, why, open), each in German (DE), Swiss standard German (CH) and Danish (DK). This is **why** in **Swiss standard German** (Sie form; the invented company is Alpha AG). 9:16, 1080x1920, 30 fps, 34.4 s. A voiced version and a silent version with the same picture and the same short texts on screen.

The idea: why Krusgraph is made. The links between tables are where reports go wrong (a total that doubles after a join); a proposal has to be checkable on the rows and have a rule to point at, and a person decides.

## Voice

**Stimme KI-generiert.** The voice is **"Lea Voss"** (voice_id `BWfLElHIfDtE09FrC6tz`, listed as "Lea Voss - Science & Technology" in the ElevenLabs voice library), generated with the model **eleven_v4** (`vo-ch.mp3`, 24.0 s, take 1 of one generation): a German voice (the same voice as FV5-CH); it speaks standard German, not dialect. The speech is AI-generated, not a recording of someone reading this text, and the film imitates no real person. The line "Stimme KI-generiert." is in the fine print of the end card of the voiced version and in captions.txt.

**The Swiss standard German has to be checked by a native speaker before anything is posted** (nobody has listened to the voice; it was placed and measured).

## What is said, and where

| # | Scene | Spoken | Voice on the film | In English |
| --- | --- | --- | --- | --- |
| 1 | 0.0–3.2 s | "Wo werden Berichte falsch?" | 0.35–2.05 s | Where do reports go wrong? |
| 2 | 3.2–7.0 s | "Oft an den Verknüpfungen zwischen Tabellen." | 3.55–5.82 s | Often at the links between tables. |
| 3 | 7.0–15.5 s | "Verknüpfen Sie Aufträge mit ihren Positionen und summieren Sie den Auftragswert, dann zählt jeder Wert einmal pro Position." | 7.35–14.90 s | Link orders to their lines and add up the order value, and every value counts once per line. |
| 4 | 15.5–20.0 s | "Die Summe verdoppelt sich, und sie sieht immer noch wie eine Zahl aus." | 15.85–19.36 s | The total doubles, and it still looks like a number. |
| 5 | 20.0–26.6 s | "Darum lässt sich jeder Vorschlag von Krusgraph an den Zeilen kontrollieren, und er nennt seine Regel." | 20.35–25.99 s | That is why every proposal from Krusgraph can be counted on the rows, and it names its rule. |
| 6 | 26.6–30.0 s | "Und ein Mensch entscheidet." | 26.95–28.59 s | And a person decides. |
| 7 | 30.0–34.4 s | (no voice) | | End card |

The whole text as sent to the voice model (61 words): "Wo werden Berichte falsch? Oft an den Verknüpfungen zwischen Tabellen. Verknüpfen Sie Aufträge mit ihren Positionen und summieren Sie den Auftragswert, dann zählt jeder Wert einmal pro Position. Die Summe verdoppelt sich, und sie sieht immer noch wie eine Zahl aus. Darum lässt sich jeder Vorschlag von Krusgraph an den Zeilen kontrollieren, und er nennt seine Regel. Und ein Mensch entscheidet."

The tempo of the voice is not changed; each sentence is placed in its own scene (`../2026-12-05-vis1-source/timings.py`).

## Text on screen

| # | Scene | On screen |
| --- | --- | --- |
| 1 | 0.0–3.2 s | "Wo werden Berichte falsch?" / "Bericht · Alpha AG" / "Umsatz" / "Summe 1’200" / "?" |
| 2 | 3.2–7.0 s | "Oft an den Verknüpfungen zwischen Tabellen." / "Lakehouse: orders, order_lines" / "ein Auftrag, mehrere Positionen" |
| 3 | 7.0–15.5 s | "Der Join zählt jeden Auftragswert pro Position." / "Aufträge: Auftrag, Wert; 1001 100, 1002 200, 1003 300; Σ 600" / "Nach dem Join: 1001 100, 1001 100, 1002 200, 1002 200, 1003 300, 1003 300; Σ 1’200" |
| 4 | 15.5–20.0 s | "Die Summe verdoppelt sich." / "Und sieht immer noch wie eine Zahl aus." / "600 in den Aufträgen" / "1’200 im Bericht" |
| 5 | 20.0–26.6 s | "Jeder Vorschlag: kontrollierbar, mit Regel." / "Verknüpfung: order_lines.order_id → orders" / "Regel R1" / "6 von 6 Positionen finden ihren Auftrag" / "Der Auftragswert liegt auf dem Auftrag: vor dem Join summieren." |
| 6 | 26.6–30.0 s | "Und ein Mensch entscheidet." / "Ablehnen" / "Annehmen" |
| 7 | 30.0–34.4 s | "Krusgraph" / "Zählen, bevor summiert wird." / "Erst zählen. Dann bauen." / "krusgraph.com" / "Illustration mit synthetischen Daten; Alpha AG ist erfunden. Krusgraph ist unabhängig und nicht mit Microsoft verbunden." / (voiced version only) Stimme KI-generiert. |

On every scene but the end card: "Krusgraph" with our own mark, top left, and the flow strip at the bottom, OneLake on the left and the flow going right: OneLake → Lakehouse- Tabellen → Verknüpfungen → Pipeline → Semantisches Modell → Bericht.

## What backs each claim (checked in the repository on 5 December 2026)

| In the film | Backed by |
| --- | --- |
| A join repeats the order value once per line; the total doubles | Arithmetic on the film's own six invented rows (three orders of 100, 200, 300 with two lines each: 600 becomes 1 200). The trap is described in `docs/REQUIREMENTS-TO-FABRIC.md` (R2) and "doubled totals" is a step of `start` |
| Every proposal can be counted on the rows and names its rule | Every inferred key or relationship carries the rule that produced it (K0-K5, R0-R5); `validate_plan` counts keys and references against the rows |
| "The order value sits on the order: sum before the join" | The doubled-totals step of the guided path (`start`) and the report film of 7 December (`social/calendar/2026-12-07/05-short-report-once-per-order`) |
| A person decides | Ambiguous columns are reported, never guessed; nothing is created without the person's yes (dry run first) |

No time, speed, saving or price is stated. The numbers on screen (1 204, 3 480, 600, 1 200) are invented, on synthetic data, and the fine print says so. No customer, person or employer is named. No Microsoft company logo and no logo of another brand.

## What the founder approves

1. The Swiss standard German wording, on screen and spoken (a native speaker reads and listens).
2. The voice and its level against the sound, on a phone.
3. The use of Microsoft's Fabric icons in a film (storyboard.md, "Icons").
4. The example: three invented orders with two lines each, so the total exactly doubles; with other data it is multiplied by the number of lines.

Files: `krusgraph-vis1-why-ch-9x16-vo.mp4` sha256 `d024cfe7227d513853dfd5b8ff721489fa523f917e02175906fd9e563bac7ce8`; `krusgraph-vis1-why-ch-9x16.mp4` sha256 `6d57aec7cd30156b5be8470550febb7e533c1cd71a690b543109a959973341f1`.
