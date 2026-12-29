"""Round TOPICS1 (29 December 2026): drafts of "Topics for semantic models" (Microsoft Fabric, preview) and of the AI
instructions beside them, from the plan, its drafted semantic model and the counts when there are any. By fixed rules: no
language model, no row read here, and the same input gives the same text. Behind KRUSGRAPH_TOPICS, off by default.

What Microsoft documents (read 29 December 2026; the pages are in LINKS, docs/DATA-AGENT-TOPICS-TEMPLATES.md has more):
a topic is a title, a retrieval summary, keywords and a Markdown body about one subject, and Copilot or an agent picks it
by relevance. A rule for every question belongs in AI instructions instead. A person writes topics with the
context-authoring skill in Skills for Fabric; there is no public API to write them, so Krusgraph writes nothing: it drafts,
and the person reviews and saves.

Three rules hold for every draft:

- **Only names that exist.** Every name in backticks is a table, `table[column]` or `[Measure]` of the drafted model;
  _Topic.say drops a line that names anything else, and a line that names a column with personal data.
- **Every line has its source**: the plan's rule, a count, the drafted model, or a pack's card. Counts stand in the
  source and not in the text, because they change. A line that rests on a link or key nobody counted says so.
- **What the plan cannot know is a question** (to_decide), never a line of the topic: the period to compare with, which
  statuses count, a currency, what an unlinked field means.

    draft(plan, model, validation=None)   the answer: topics, AI instructions, questions, what to paste, what to know first
    markdown(answer)                      the same as one file to read and mark up
    shop()                                the drafts for the sample shop, counted: the docs page's example
"""
from __future__ import annotations

import os
import re
from functools import lru_cache

SWITCH = "KRUSGRAPH_TOPICS"
_ON = {"1", "true", "yes", "on"}
PARAMS = {"semantic_model_draft": ("topics",)}       # not listed, and ignored, with the switch off
TOOLS = ("semantic_model_draft",)                    # listed by default with the switch on (tool_listing.default_names)
READ = "29 December 2026"
LINKS = {
    "topics": "https://learn.microsoft.com/en-us/fabric/iq/semantic-models/topics",
    "context": "https://learn.microsoft.com/en-us/fabric/iq/semantic-models/context-for-ai-agents",
    "ai_instructions": "https://learn.microsoft.com/en-us/power-bi/create-reports/copilot-prepare-data-ai-instructions",
    "skill": "https://github.com/microsoft/skills-for-fabric",
}
MAX_LINES = 12                                       # lines per topic; what is left out is counted in the answer
COUNTED, PLANNED, MODEL, CARD = "counted", "from the plan, not counted", "from the drafted model", "from a pack's card"

STATUS = ("Drafts for a person to review. Krusgraph writes nothing to the model: you save a topic with Microsoft's "
          "context-authoring skill. Topics for semantic models are in preview at Microsoft.")
SPLIT = ("A topic is picked by relevance, so it can be missing from an answer. A rule that must hold for every question "
         "therefore stands in the AI instructions (Prep data for AI), and guidance about one subject stands in a topic.")
BEFORE = [
    "Read every line against your own model. The names are those of the model Krusgraph drafts; a model you built by hand can "
    "use others.",
    "At the date read, an agent uses topics only for a person with the Contributor role or higher on the workspace. Microsoft "
    "calls this a known and temporary issue.",
    "Row-level and object-level security do not apply to Contributors, Members and Admins. So do not give report readers "
    "that role to make topics work: they would see all rows.",
    "The text of a topic is not filtered by the model's security. Put no secrets, personal data or row values in it.",
    "A saved topic does not show that an agent used it, and it does not make an answer right. Ask a few questions whose "
    "answers you know, and compare.",
]
PROMPT = """Use the context-authoring skill to prepare topics for this semantic model: <paste the model's or report's URL>.
The drafts below are proposals, not approved rules.
1. Read the topics, AI instructions and verified answers the model already has, and tell me what overlaps or disagrees.
2. Check that every measure and column the drafts name is in the model and in its AI data schema. List those that are not.
3. Ask me the questions under "To decide", one at a time. A question I have not answered stays out of the topics.
4. Show me each topic in full: title, retrieval summary, keywords and body. Save a topic only after I approve it.
5. Read each saved topic back and show me what was saved.

<paste the drafts here>"""

_REF = re.compile(r"('(?:[^']|'')+')\[((?:[^\]]|\]\])+)\]")
_TICK = re.compile(r"`([^`]+)`")
_COLUMN = re.compile(r"^('(?:[^']|'')+'|[^\[\]']+)\[([^\[\]]+)\]$")


def on(environ=None) -> bool:
    """KRUSGRAPH_TOPICS: semantic_model_draft has topics=true, and is listed. Read at each call."""
    return (environ if environ is not None else os.environ).get(SWITCH, "").strip().lower() in _ON


def listing(tools: list, environ=None) -> list:
    """tools/list as before with the switch off: the parameters in PARAMS are taken out of a copy of the inputSchema."""
    if on(environ):
        return tools
    from .repo_hints import without
    return without(tools, PARAMS)


# ------------------------------------------------------------------ what exists, and what was counted ------------------

class _World:
    """The names of the drafted model, the plan in the same names, and the counts."""

    def __init__(self, plan, model: dict, validation: dict | None):
        from . import agent_topics, model_compare, privacy
        from .prefixed_names import safe_plan, safe_validation
        flagged = set(privacy.personal_columns(plan.schema))
        self.plan, back = safe_plan(plan)
        safe = {(t, own): new for (t, new), own in back.items()}
        self.personal = {(t.lower(), safe.get((t, c), c).lower()) for t, c in flagged}
        self.validation = safe_validation(validation, back) or {}
        self.summary = model["summary"]
        got = model_compare.from_tmdl(model["parts"])
        self.model = {t: list(x["columns"]) for t, x in got["tables"].items()}
        self.names = {(t.lower(), c.lower()): (t, c) for t, cols in self.model.items() for c in cols}
        self.measures = {m: x.get("expression") or "" for t in got["tables"].values() for m, x in t["measures"].items()}
        self.links = got["relationships"]
        self.tables = [t.name for t in self.plan.schema if t.name in self.model]
        self.counts = agent_topics.counted(self.validation)
        self.keys = {k["table"]: k for k in self.validation.get("keys", [])}
        self.pack_tables, self.pack_entries, _ = agent_topics._pack_tables(self.plan)
        self.pack = str((getattr(self.plan, "pack", None) or {}).get("pack") or "sap")

    def col(self, table: str, column: str) -> str:
        t, c = self.names.get((table.lower(), column.lower()), (table, column))
        return f"`{_table(t)}[{c}]`"

    def cols(self, table: str, columns) -> str:
        return " + ".join(self.col(table, c) for c in columns)

    def known(self, token: str) -> str | None:
        """"ok", "personal", or None for a name the model does not have."""
        if token.startswith("[") and token.endswith("]"):
            return "ok" if token[1:-1] in self.measures else None
        m = _COLUMN.match(token)
        if not m:
            return "ok" if token.strip("'").replace("''", "'") in self.model else None
        at = (m[1].strip("'").replace("''", "'").lower(), m[2].lower())
        return None if at not in self.names else "personal" if at in self.personal else "ok"

    def link(self, r) -> tuple[str, str, str]:
        """(source, state, what the text has to add) for one planned link."""
        from .agent_topics import evidence_line
        v = self.counts.get((r.source, tuple(c.lower() for c in r.source_cols), r.target))
        at = f"rule {self.plan.label(r.rule, r.source)}, {r.source}.{'+'.join(r.source_cols)} → {r.target}"
        n = (v or {}).get("rows_with_value")
        if not isinstance(n, int) or not isinstance(v.get("orphans"), int):
            return f"{at}; not counted", PLANNED, " This rests on a link in the plan that has not been counted on the rows."
        said = f"{at}; {evidence_line(v, r.target)}"
        if n == 0 or v["orphans"] == n:
            return said, COUNTED, " The rows counted do not show that this link holds."
        return said, COUNTED, ""

    def card(self, table: str) -> str:
        """What the pack's card calls the table ("sales document, header"), or nothing."""
        said = str((self.pack_entries.get(self.pack_tables.get(table, "")) or {}).get("en") or "").split(" (")[0].split(";")[0]
        return said[:1].lower() + said[1:]

    def name(self, table: str) -> str:
        """The table in a question's words: the card's name with the pack's table, else the words of its own name."""
        said = self.card(table).replace(",", "")
        if not said:
            return _words(table)
        own = self.pack_tables[table]
        return said if own.lower() in said.lower().split() else f"{said} ({own})"

    def planned(self, source: str, target: str):
        return next((r for r in self.plan.relationships if r.source == source and r.target == target), None)

    def key(self, table: str) -> tuple[str, str]:
        """(state, source) of the table's key: unique, not unique, not counted or none."""
        cols, rule = self.plan.keys.get(table, ([], ""))
        if not cols:
            return "none", "the plan: no key (K3)"
        k, at = self.keys.get(table) or {}, f"key rule {self.plan.label(rule, table)}, {table}.{'+'.join(cols)}"
        rows, distinct, nulls = k.get("rows"), k.get("distinct"), k.get("nulls")
        if not isinstance(rows, int) or not isinstance(distinct, int) or not rows:
            return "not counted", f"{at}; not counted"
        said = f"{at}; counted: {distinct} distinct in {rows} rows, {nulls or 0} empty"
        return ("unique" if distinct == rows and not nulls else "not unique"), said

    def refs(self, measure: str) -> list[tuple[str, str]]:
        return [(t[1:-1].replace("''", "'"), c.replace("]]", "]")) for t, c in _REF.findall(self.measures.get(measure, ""))]

    def guards(self, measure: str) -> list[tuple[str, str]]:
        found = re.findall(r"HASONEVALUE\(" + _REF.pattern + r"\)", self.measures.get(measure, ""))
        return [(t[1:-1].replace("''", "'"), c.replace("]]", "]")) for t, c in found]


def _table(name: str) -> str:
    return name if re.fullmatch(r"\w+", name) else "'" + name.replace("'", "''") + "'"


def _words(name: str) -> str:
    from .amounts import _words as w
    return " ".join(w(name)) or name.lower()


class _Topic:
    def __init__(self, world: _World, id: str, title: str):
        self.w, self.id, self.title = world, id, title
        self.lines: list[dict] = []
        self.questions: list[str] = []
        self.keywords: list[str] = []
        self.dropped = 0

    def say(self, section: str, text: str, source: str, state: str) -> bool:
        """One line, if every name in it exists in the model and none is a column with personal data."""
        if any(self.w.known(x) != "ok" for x in _TICK.findall(text)):
            return False
        if any(x["says"] == text for x in self.lines):
            return True
        if len(self.lines) >= MAX_LINES:
            self.dropped += 1
            return False
        self.lines.append({"section": section, "says": text, "source": source, "state": state})
        return True

    def ask(self, question: str) -> None:
        if all(self.w.known(x) == "ok" for x in _TICK.findall(question)) and question not in self.questions:
            self.questions.append(question)

    def words(self, *names: str) -> None:
        for n in names:
            if n and n not in self.keywords and len(self.keywords) < 12:
                self.keywords.append(n)

    def out(self, summary: str) -> dict | None:
        if not self.lines:
            return None
        body: list[str] = []
        for s in dict.fromkeys(x["section"] for x in self.lines):
            body += [f"## {s}", "", *(f"- {x['says']}" for x in self.lines if x["section"] == s), ""]
        return {"id": self.id, "title": self.title, "summary": summary, "keywords": self.keywords,
                "body": "\n".join(body).rstrip() + "\n",
                "sources": [{k: x[k] for k in ("says", "source", "state")} for x in self.lines],
                "to_decide": self.questions, **({"lines_left_out": self.dropped} if self.dropped else {})}


# ------------------------------------------------------------------ the topics ----------------------------------------

def _kind(w: _World, name: str) -> str:
    e = w.measures[name]
    if any(m["name"] == name for m in (w.summary.get("order_amount") or {}).get("measures", [])):
        return "product"
    return "rows" if e.startswith("COUNTROWS(") else "lines" if "TREATAS(" in e else "total"


def _summed(w: _World, name: str) -> tuple[str, str] | None:
    """The column a measure adds up, read from its expression; None for one in another form, which no topic explains."""
    from .report_amounts import parse
    got = parse(w.measures[name])
    if got:
        return got["table"], got["column"]
    guards = set(w.guards(name))                      # the copy "by <lines>": CALCULATE(SUM(header[amount]), TREATAS(...))
    return next((r for r in w.refs(name) if r not in guards), None) if "TREATAS(" in w.measures[name] else None


def _named(w: _World, tables, n: int = 4) -> str:
    seen = list(dict.fromkeys(w.name(t) for t in tables))
    return ", ".join(seen[:n]) + (" and other tables" if len(seen) > n else "")


def _no_currency(w: _World, table: str, column: str) -> bool:
    from .amounts import label_columns
    return not label_columns(w.plan, table, column, "currency")["columns"]


def _measures(w: _World) -> dict | None:
    from .report_amounts import parse
    t = _Topic(w, "which-measure-to-use", "Which measure answers a how-much question")
    ms = [m for m in w.summary.get("measures", []) if m["name"] in w.measures]
    order = {"product": 0, "total": 1, "rows": 2}
    ms = sorted((m for m in ms if _kind(w, m["name"]) in order), key=lambda m: order[_kind(w, m["name"])])
    made = {m["name"]: m for m in (w.summary.get("order_amount") or {}).get("measures", [])}
    no_currency: list[str] = []
    for m in ms:
        name, table, kind = m["name"], m["table"], _kind(w, m["name"])
        source, state = f"drafted model, measure {name}", MODEL
        if kind == "product":
            o = made[name]
            r = w.planned(o["table"], o["dimension"])
            more = ""
            if r:
                said, state, more = w.link(r)
                source += "; " + said
            quantity = next((c for x, c in w.refs(name) if x == table and (x, c) not in w.guards(name)), None)
            if not quantity:
                continue
            ok = t.say("Use these measures", f"What the rows of `{_table(table)}` amount to: `[{name}]`. It is {w.col(table, quantity)} "
                       f"times {w.col(o['dimension'], o['price'])}, row by row.{more}", source, state)
            if ok:
                t.say("Know before you answer", f"`[{name}]` uses the price that stands in {w.col(o['dimension'], o['price'])} now. "
                      "It is not read from an invoice.", f"drafted model, measure {name}: the price is read at query time", MODEL)
                t.ask(f"Is the price in {w.col(o['dimension'], o['price'])} good enough for past sales, or is there an invoiced amount to use?")
                if not w.guards(name) and _no_currency(w, o["dimension"], o["price"]):
                    no_currency.append(w.col(o["dimension"], o["price"]))
        elif kind == "total":
            got = parse(w.measures[name])
            if not got or got["form"] == "product":
                continue
            at, held = (got["table"], got["column"]), w.guards(name)
            ok = t.say("Use these measures", f"The total of {w.col(*at)}: `[{name}]`, from the rows of `{_table(at[0])}`."
                       + (" It takes the sign of each row into account." if got["form"] == "signed" else "")
                       + (" It is blank when the rows have more than one value in " + " or ".join(w.col(*g) for g in held) + "." if held else ""),
                       source, state)
            from .amounts import is_quantity, looks_like_amount
            if ok and not held and looks_like_amount(at[1]) and not is_quantity(at[1]) and _no_currency(w, *at):
                no_currency.append(w.col(*at))
        else:
            state_, said = w.key(table)
            ok = t.say("Use these measures", f"How many rows `{_table(table)}` has: `[{name}]`.", f"{source}; {said}", state)
        if ok:
            t.words(w.name(table), *([_words(_summed(w, name)[1])] if kind == "total" and _summed(w, name) else []))
    if no_currency:
        cols = " and ".join(dict.fromkeys(no_currency))
        t.say("Know before you answer", f"The plan found no currency column for {cols}. Give the number without a currency.",
              "the plan's column names: none reads as a currency for this amount", PLANNED)
        t.ask(f"Which currency is {cols} in?")
    t.words("total", "sum", "how much", "how many")
    return t.out(f"Use for how-much and how-many questions about {_named(w, [m['table'] for m in ms])}. "
                 "Names the measure to use and what it adds up. Not for choosing a date.")


def _repeats(w: _World) -> dict | None:
    from .amounts import is_price
    t = _Topic(w, "totals-that-repeat-rows", "Totals that count the same row more than once")
    found = {(f["header"], f["line"]): f for f in (w.validation.get("amount_levels") or {}).get("findings", [])
             if f.get("header") and f.get("line")}
    headers = []
    for h in w.summary.get("header_amounts", []):
        table, column = h["table"], h["column"]
        for line in h["lines"]:
            r = w.planned(line, table)
            if r is None or line not in w.model:
                continue
            source, state, more = w.link(r)
            per = (found.get((table, line)) or {}).get("rows_per_header") or {}
            most = per.get("max_lines")
            start = f"{w.col(table, column)} stands once per row of `{_table(table)}`. "
            if isinstance(most, int) and most > 1:
                state = COUNTED
                source += f"; counted: {per.get('avg_lines')} {line} rows per {table} row on average, at most {most}"
                text = start + f"`{_table(line)}` has several rows for one of them, so adding it up over `{_table(line)}` counts it more than once."
            elif isinstance(most, int):
                source += f"; counted: at most {most} {line} row per {table} row"
                text = start + (f"The link lets `{_table(line)}` have several rows for one of them. The rows counted had at most one, "
                                "so a repeated total did not show in them.")
            else:
                state, source = PLANNED, source + ("" if "not counted" in source else "; rows per header not counted")
                text = start + (f"By the plan, `{_table(line)}` can have several rows for one of them, and adding it up over those rows would "
                                "count it more than once. How many rows each has is not counted.")
            if t.say("What repeats", text + more, source, state):
                headers.append(table)
                t.words(_words(column), w.name(table), w.name(line))
        own = [m for m in w.measures if _kind(w, m) == "total" and _summed(w, m) == (table, column)]
        by = [m for m in w.measures if _kind(w, m) == "lines" and _summed(w, m) == (table, column)]
        product = [m for m in w.measures if _kind(w, m) == "product" and (table, column) in w.refs(m)]
        for m in own:
            t.say("Use instead", f"For the total of {w.col(table, column)}, use `[{m}]`: it adds each row of `{_table(table)}` once.",
                  f"drafted model, measure {m}", MODEL)
        for m in by:
            line = next((x for x, _ in w.refs(m) if x != table), None)
            if line:
                t.say("Use instead", f"When the question filters on `{_table(line)}`, use `[{m}]`: it adds each row of `{_table(table)}` that has "
                      "such rows once.", f"drafted model, measure {m}", MODEL)
        for m in product:
            t.say("Use instead", f"For an amount, use `[{m}]`. Do not add up {w.col(table, column)}"
                  + (": it is a price for one unit." if is_price(column) else "."), f"drafted model, measure {m}" + ("; a price by the column's name" if is_price(column) else ""), MODEL)
        if not own and not by and not product:
            t.say("Use instead", f"The drafted model has no measure for {w.col(table, column)}. Add it up on `{_table(table)}` alone, without "
                  "its line rows.", "drafted model: no measure adds this column up", MODEL)
    for f in w.summary.get("flat_amounts") or []:
        header = f["header"] if isinstance(f["header"], str) else None
        for m in w.measures:
            if (f["table"], f["column"]) in w.refs(m) and "VALUES(" in w.measures[m] and "TREATAS(" not in w.measures[m]:
                t.say("Use instead", f"{w.col(f['table'], f['column'])} is repeated on several rows of `{_table(f['table'])}`"
                      + (f", once for each row with the same {w.col(f['table'], header)}" if header else "") + f". Use `[{m}]`: it counts each once.",
                      f"amount level counted by validate_plan; drafted model, measure {m}", COUNTED)
    _cards(w, t, "What repeats", r"\brepeat|\bmultipl")
    if not t.lines:
        return None
    t.words("too high", "double", "duplicate")
    return t.out(f"Use when a total could be too high, or when a question combines {_named(w, headers) if headers else 'a header'} "
                 "with its line rows. Not for a plain row count.")


def _grain(w: _World) -> dict | None:
    from .agent_topics import _label
    t = _Topic(w, "what-one-row-means", "What one row stands for")
    facts = [m["table"] for m in w.summary.get("measures", [])]
    into = {x: [r for r in w.plan.relationships if r.target == x and r.source in w.model] for x in w.tables}
    rank = {x: (0 if x in facts else 1, -len(into[x]), i) for i, x in enumerate(w.tables)}
    entities = []
    for table in sorted(w.tables, key=rank.get):
        cols, _ = w.plan.keys.get(table, ([], ""))
        state, source = w.key(table)
        if state == "none":
            t.say("One row", f"`{_table(table)}` has no key in the plan. Count its rows as rows: the same record can stand on more than one.",
                  source, PLANNED)
            t.ask(f"Which columns tell one row of `{_table(table)}` from another?")
            continue
        what = w.card(table)
        source += f"; {w.pack} pack, card for {w.pack_tables[table]}" if what else ""
        one = f"One row of `{_table(table)}`" + (f" ({what})" if what else "") + " is one " + ("value of " if len(cols) == 1 else "combination of ") + w.cols(table, cols)
        if state == "unique":
            ok = t.say("One row", one + ".", source, COUNTED)
        elif state == "not unique":
            ok = t.say("One row", f"{w.cols(table, cols)} is not unique in `{_table(table)}`. A row count there can count the same one more than once.",
                       source, COUNTED)
            t.ask(f"Which row of `{_table(table)}` is the right one when {w.cols(table, cols)} is repeated?")
        else:
            ok = t.say("One row", one + ", by the plan's key. That it is unique has not been counted on the rows.", source, PLANNED)
        if ok:
            t.words(w.name(table))
        if ok and table not in facts and into[table]:
            entities.append(table)
    for table in [x for x in entities if any(r.source in facts for r in into[x])][:3]:
        t.ask(f"What counts as one {_label(w.plan, table)}: one row of `{_table(table)}`, or can several rows be the same one?")
    for table in entities:
        r = next((r for r in into[table] if r.source in facts and len(r.source_cols) == 1), None)
        if r is None:
            continue
        source, state, more = w.link(r)
        t.say("Counting without repeats", f"To count rows of `{_table(table)}` that have rows in `{_table(r.source)}`, count the distinct values of "
                 f"{w.cols(r.source, r.source_cols)}, not the rows of `{_table(r.source)}`.{more}", source, state)
    _cards(w, t, "One row", r"\bone row per\b", but=r"\brepeat|\bmultipl")
    t.words("count", "how many", "distinct", "unique")
    return t.out(f"Use when a question counts things such as {_named(w, entities or w.tables, 3)}, or asks what a row is. "
                 "Not for amounts.")


def _currency(w: _World) -> dict | None:
    from . import code_lists
    t = _Topic(w, "currency-or-unit-of-a-total", "Totals in more than one currency or unit")
    kinds = {(x["table"], x["column"]): x["kind"] for x in code_lists.columns(w.plan) if x["kind"] in ("currency", "unit")}
    held: dict[tuple, list[str]] = {}
    for m in w.measures:
        for g in w.guards(m):
            if g in kinds and _kind(w, m) != "lines":
                held.setdefault(g, []).append(m)
    for g, ms in held.items():
        t.say("Keep them apart", f"Show {w.col(*g)} next to " + " and ".join(f"`[{m}]`" for m in ms[:4]) + f". The measure is blank when the rows "
              f"in the filter have more than one {kinds[g]}.", f"drafted model, HASONEVALUE on {g[0]}.{g[1]}; {kinds[g]} column by its name", MODEL)
        t.words(kinds[g], _words(g[1]))
    if not held:
        return None
    t.say("Keep them apart", "A blank total here is not zero. Either the filter holds more than one currency or unit, or it holds no rows.",
          "drafted model, HASONEVALUE", MODEL)
    _cards(w, t, "Know before you answer", r"\bcurrency\b")
    if "currency" in {kinds[g] for g in held}:
        t.ask("Should totals be reported in one currency? If so, which one, with which rate and rate date?")
    if "unit" in {kinds[g] for g in held}:
        t.ask("Should quantities be converted to one unit? If so, which one, and by which factor?")
    t.words("blank", "convert", "exchange rate")
    return t.out("Use when a total of an amount or a quantity is blank, or when a question asks for one figure over several "
                 "currencies or units. Not for prices of a single product.")


def _statuses(w: _World) -> dict | None:
    from . import gold_totals, report_amounts as ra
    t = _Topic(w, "rows-a-total-includes", "Which statuses or types a total includes")
    used = {ref for m in w.measures for ref in w.refs(m)}
    summed = {m["table"] for m in w.summary.get("measures", [])} | {h["table"] for h in w.summary.get("header_amounts", [])}
    near = summed | {x["to_table"] for x in w.links if x["from_table"] in summed}
    for table in (x for x in w.tables if x in near):
        marked = [(tab, c) for tab, c in gold_totals.marks(w.plan, table) if (tab, c) not in used]
        for tab, c in marked:
            if t.say("What the totals cover", f"{w.col(tab, c)} looks like a mark for deleted rows. No drafted measure leaves them out.",
                     f"deletion mark by the column's name, {tab}.{c}", MODEL):
                t.ask(f"Should rows marked in {w.col(tab, c)} be left out of the totals?")
                t.words("deleted")
        for c in w.plan.schema[table].column_names:
            if (table, c) in marked:
                continue
            joined, last = ra._joined(c), (ra._words(c) or [""])[-1]
            if not (joined in ra._SAP_TYPES or joined in ra._FLAGS or last in ra._TYPE_WORDS or last in ra._FLAGS):
                continue
            at = w.col(table, c)
            ok = t.say("What the totals cover", f"A drafted measure takes {at} into account; the others do not." if (table, c) in used else
                       f"No drafted measure filters on {at}. A total covers every value of it.",
                       f"drafted model: {'a measure reads' if (table, c) in used else 'no measure reads'} {table}.{c}; found by its name", MODEL)
            if ok:
                t.ask(f"Which values of {at} should count in the totals, and which should be left out (cancelled, test, returned)?")
                t.words(_words(c), w.name(table))
    if not t.lines:
        return None
    _cards(w, t, "Know before you answer", r"tell them apart|\bcancel|credit memo")
    t.words("status", "type", "cancelled", "included")
    return t.out("Use when a question asks what a total includes, or names a status, a type or cancelled rows. "
                 "Not for which measure to pick.")


def _dates(w: _World) -> dict | None:
    from . import code_lists
    t = _Topic(w, "which-date-to-use", "Which date answers a when question")
    cal = w.summary.get("date_table") or {}
    dates: dict[str, list[tuple[str, str]]] = {}
    for x in code_lists.columns(w.plan):
        if x["kind"] == "date" and x["table"] in w.model:
            dates.setdefault(x["table"], []).append((x["column"], x["form"]))
    facts = list(dict.fromkeys(m["table"] for m in w.summary.get("measures", [])))
    tied = [x for x in cal.get("related", []) if x["fact"] in w.model]
    name = cal.get("name")
    for x in tied:
        at = w.col(x["fact"], x["column"])
        if x.get("active"):
            t.say("Use this date", f"`{_table(name)}` filters `{_table(x['fact'])}` by {at}. Use it for a question about when.",
                  f"drafted model, active relationship {x['fact']}.{x['column']} → {name}", MODEL)
        else:
            t.say("Use this date", f"{at} is linked to `{_table(name)}`, but the link is not active. A measure has to switch it on (USERELATIONSHIP).",
                  f"drafted model, inactive relationship {x['fact']}.{x['column']} → {name}", MODEL)
        t.words(_words(x["column"]))
    active = {x["fact"] for x in tied if x.get("active")}
    for l in w.links:
        if l["active"] and l["from_table"] in facts and l["from_table"] not in active and l["to_table"] in active:
            r = w.planned(l["from_table"], l["to_table"])
            source, state, more = w.link(r) if r else ("drafted model, active relationship", MODEL, "")
            t.say("Use this date", f"Rows of `{_table(l['from_table'])}` take their date from `{_table(l['to_table'])}`.{more}", source, state)
    for x in cal.get("not_related", []):
        if x["fact"] in w.model:
            t.say("Dates outside the calendar", f"{w.col(x['fact'], x['column'])} is not linked to `{_table(name)}`. Filter on the column itself.",
                  f"drafted model: {x['why']}", MODEL)
    if not cal:
        for table in facts:
            for c, form in dates.get(table, []):
                t.say("Dates in the tables", f"{w.col(table, c)} is a date by its name" + (" and is stored as text or a number" if form == "written" else "")
                      + ". The drafted model has no calendar table for it.", f"date column by its name and type, {table}.{c}", MODEL)
                t.words(_words(c))
    if not t.lines:
        return None
    for table in facts:
        if len(dates.get(table, [])) > 1:
            t.ask(f"Which date does a report on `{_table(table)}` go by: " + ", ".join(w.col(table, c) for c, _ in dates[table][:5]) + "?")
    t.ask("Which period should a figure be compared with when the question does not say: the period before, or the same period last year?")
    t.ask("Does the year follow the calendar, or a fiscal year that starts in another month?")
    t.ask("Should a month or week that is not over yet be shown, left out or marked?")
    t.words("when", "month", "year", "period", "trend")
    return t.out("Use when a question names a period, a trend or a date. Says which date column filters which table. "
                 "Not for how a total is added up.")


def _open(w: _World) -> dict | None:
    from . import graphs
    t = _Topic(w, "fields-not-agreed", "Fields without an agreed meaning")
    said = set()
    for x in w.plan.ambiguous:
        table, column = x.get("table"), x.get("column")
        if table and column and t.say("Do not guess", f"{w.col(table, column)} could point at more than one table, and the plan does not choose. Do not say "
                                      "what it refers to.", "the plan: ambiguous column", PLANNED):
            said.add((table, column))
            t.ask(f"What does {w.col(table, column)} refer to?")
    near = [(x["source"], x["source_cols"], x["target"], x.get("reason") or "proposed, not applied") for x in w.plan.proposed]
    near += [(x["source"], x["source_cols"], x["target"], "the name suggests it, and no rule links it")
             for x in graphs.candidates(w.plan, 50) if x.get("name_similarity", 0) >= 0.5 and not x.get("penalties")]
    for table, cols, target, _why in near:
        if (table, cols[0]) in said or len(cols) != 1 or target not in w.model:
            continue
        at = w.col(table, cols[0])
        if t.say("Do not guess", f"{at} looks like a reference, but the plan has no link for it. Do not say what it refers to, and do not join on it.",
                 f"the plan: no link; a candidate is {target}", PLANNED):
            said.add((table, cols[0]))
            t.ask(f"Does {at} refer to `{_table(target)}`?")
            t.words(_words(cols[0]))
    active = {(x["from_table"], x["to_table"]) for x in w.links if x["active"]}
    for r in w.plan.relationships:
        v = w.counts.get((r.source, tuple(c.lower() for c in r.source_cols), r.target))
        if v and v.get("orphans") and r.source in w.model and r.target in w.model:
            none = v["orphans"] == v.get("rows_with_value")
            if t.say("Rows without a match", f"No row of `{_table(r.source)}` finds its row in `{_table(r.target)}`. Do not combine the two before "
                     "somebody has looked at the link." if none else f"Some rows of `{_table(r.source)}` point at a row that `{_table(r.target)}` does not have."
                     + (f" Grouped by `{_table(r.target)}`, they stand under a blank." if (r.source, r.target) in active else ""), w.link(r)[0], COUNTED):
                t.ask(f"Is the link from `{_table(r.source)}` to `{_table(r.target)}` right?" if none else
                      f"Should rows of `{_table(r.source)}` without a row in `{_table(r.target)}` count in the totals?")
                t.words(w.name(r.source), "blank", "missing")
    t.words("meaning", "refers to")
    return t.out("Use when a question depends on a field that nobody has explained yet, or on rows that have no match. "
                 "Says what not to assume. Not for fields with a link in the model.")


def _cards(w: _World, t: _Topic, section: str, pattern: str, but: str | None = None) -> None:
    """The notes of a pack's tables that fit the topic, as the card says them. A note that names a field or a table this
    source does not have is left out, and so is one that names a column with personal data."""
    if not w.pack_entries:
        return
    fields = {str(c).upper() for e in w.pack_entries.values() for k in ("key", "number_columns", "currency_columns", "delta") for c in e.get(k) or []}
    fields |= {str(a.get("column", "")).upper() for e in w.pack_entries.values() for a in e.get("amounts") or []}
    here = {str(p).upper() for x, p in w.pack_tables.items() if x in w.model}
    have = {c.upper() for x in w.pack_tables if x in w.model for c in w.model[x]}
    secret = {c.upper() for _, c in w.personal}
    for table in w.tables:
        entry = w.pack_entries.get(w.pack_tables.get(table, "")) or {}
        note = entry.get("note") or ""
        if not re.search(pattern, note, re.I) or (but and re.search(but, note, re.I)):
            continue
        named = set(re.findall(r"\b[A-Z][A-Z0-9_]{3,}\b", note))
        absent = {n for n in named if (n in fields or n in {k.upper() for k in w.pack_entries}) and n not in here | have}
        if absent or named & secret:
            continue
        t.say(section, f"`{_table(table)}`: {note}", f"{w.pack} pack, card for {w.pack_tables[table]}", CARD)


# ------------------------------------------------------------------ AI instructions, and the answer --------------------

def _instructions(w: _World, topics: list[dict]) -> list[dict]:
    ids = {t["id"] for t in topics}
    out = []
    if w.measures:
        out.append(("Use the model's measures for totals. Do not add up a column that has a measure.", "drafted model: its measures"))
    if "currency-or-unit-of-a-total" in ids:
        out.append(("Never add amounts in different currencies or quantities in different units. Show them apart.",
                    "drafted model: HASONEVALUE on the currency or unit"))
    if "fields-not-agreed" in ids:
        out.append(("If a question depends on a field whose meaning is not given, say so and ask. Do not guess.",
                    "the plan: fields without a link, or rows without a match"))
    out.append(("If a question does not say which period, status or definition it means, ask before you answer.",
                "what no plan can know; see To decide"))
    if w.personal & set(w.names):
        out.append(("Do not list columns that identify a person unless the question needs them. This is a request to the "
                    "assistant and protects nothing: access is set by the model's security.", "privacy rules on the column names"))
    out.append(("Say in every answer which measure, which date and which period you used.", "Krusgraph's own suggestion, so that a reader can check"))
    return [{"says": a, "source": b} for a, b in out]


def draft(plan, model: dict, validation: dict | None = None) -> dict:
    """The topic drafts for `model` (semantic_model.draft's answer for the same plan)."""
    w = _World(plan, model, validation)
    topics = [t for t in (f(w) for f in (_measures, _repeats, _grain, _currency, _statuses, _dates, _open)) if t]
    instructions = _instructions(w, topics)
    counted = bool(w.keys or w.counts)
    left = sorted(w.names[x] for x in w.personal if x in w.names)
    return {
        "status": STATUS,
        "counted": counted,
        **({} if counted else {"count_first": "Nothing was counted on the rows, and the drafts say so line by line. Ask again with "
                                              "validate=true to count keys and links first."}),
        "topics": topics,
        "ai_instructions": {"text": "\n".join(f"- {x['says']}" for x in instructions) + "\n", "sources": instructions,
                            "where": "Prep data for AI, Add AI instructions"},
        "split": SPLIT,
        "to_decide": [{"topic": t["id"], "question": q} for t in topics for q in t["to_decide"]],
        "personal_data": {"left_out": [f"{t}.{c}" for t, c in left],
                          "note": "These columns look like personal data by name, so no topic names them."} if left else {"left_out": []},
        "before_you_save": BEFORE,
        "prompt_to_paste": PROMPT,
        "microsoft": {"pages": LINKS, "read": READ, "status": "preview"},
    }


def markdown(answer: dict, title: str = "Topic drafts for your semantic model") -> str:
    """The answer as one Markdown file to read, mark up and paste from."""
    out = [f"# {title}", "", answer["status"], ""]
    if answer.get("count_first"):
        out += [answer["count_first"], ""]
    for t in answer["topics"]:
        out += [f"## Topic: {t['title']}", "", f"**Id:** {t['id']}", "", f"**Retrieval summary:** {t['summary']}", "",
                "**Keywords:** " + ", ".join(t["keywords"]), "", "**Body:**", "", re.sub(r"^## ", "### ", t["body"], flags=re.M).rstrip(), "",
                "**Where each line comes from** (not part of the topic):", "",
                *(f"{i}. {x['source']} ({x['state']})" for i, x in enumerate(t["sources"], 1)), ""]
    out += ["## AI instructions, for every question", "", answer["split"], "", answer["ai_instructions"]["text"].rstrip(), "",
            "## To decide, for the model's owner", "", "Not part of any topic until somebody has answered.", "",
            *(f"- {x['question']}" for x in answer["to_decide"]), ""]
    if answer["personal_data"]["left_out"]:
        out += ["## Left out", "", answer["personal_data"]["note"], "", *(f"- `{x}`" for x in answer["personal_data"]["left_out"]), ""]
    out += ["## Before you save", "", *(f"- {x}" for x in answer["before_you_save"]), "",
            "## What to paste", "", "```text", answer["prompt_to_paste"], "```", "",
            f"Microsoft's pages, read {READ}: " + ", ".join(f"<{u}>" for u in LINKS.values()), ""]
    return "\n".join(out)


# ------------------------------------------------------------------ the docs page's example ----------------------------

EXAMPLE = "totals-that-repeat-rows"


@lru_cache(maxsize=1)
def shop() -> dict:
    """The drafts for the invented shop, with its rows counted in memory."""
    from . import demo, evidence, seed, semantic_model
    from .infer import plan as make_plan
    p, execute = make_plan(seed.schema("shop")), demo._demo_db()
    counts = evidence.validate(p, execute, 60)
    return draft(p, semantic_model.draft(p, demo.FLOW_INFO, "shop_model", validation=counts), counts)


def example_md() -> str:
    """One topic of shop() as the docs page shows it: the fields, the body, where each line comes from. The body's own
    headings are in bold, because a heading on the page would be a part of the page."""
    t = next(x for x in shop()["topics"] if x["id"] == EXAMPLE)
    return "\n".join([f"**Title:** {t['title']}", "", f"**Summary:** {t['summary']}", "", "**Keywords:** " + ", ".join(t["keywords"]), "",
                      "**Body**, with its headings in bold:", "", re.sub(r"^## (.*)$", r"**\1**", t["body"], flags=re.M).rstrip(), "",
                      "**Where each line comes from** (not part of the topic):", "",
                      *(f"{i}. {x['source']} ({x['state']})" for i, x in enumerate(t["sources"], 1)), "",
                      "**Questions for the model's owner**, from the shop's other topics:", "",
                      *(f"- {x['question']}" for x in shop()["to_decide"][:4])])


def instructions_md() -> str:
    return shop()["ai_instructions"]["text"].rstrip()
