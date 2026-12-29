"""Which column a requirement's "quantity" means, by rules (round FIX6, 29 December 2026).

"Quantity per product" asks how much, so it is the sum of a quantity column, not the number of rows. requirements_draft
reads the line here before answer_query_draft writes the query:

1. The words: SYNONYMS["quantity"] (English and Swedish: quantity, volume, units sold, pieces, kvantitet, volym, antal
   sålda), a quantity column's own name (order_qty), and the Swedish "antal" with nothing to count after it ("antal per
   artikel"). "Number of orders" and "antal orderrader" name what is counted and stay a count.
2. The columns that fit: numeric, named as a quantity (amounts.is_quantity_like), in a table that reaches what the line is
   per by many-to-one links, so no row is added twice. A table named in the line keeps its own columns and those of the
   tables that point at it ("order quantity" is on the order's lines).
3. One column fits: it is summed (or averaged, when the line says average). Several or none: a question that names them.
No row value is read."""
from __future__ import annotations

import re

from .infer import Plan, _norm
from .requirements_draft import SYNONYMS

_LETTER = "0-9a-zåäöéü_"
_COUNT_WORDS = r"(?:(?:the\s+)?number\s+of\s+|count\s+of\s+|how\s+many\s+|hur\s+många\s+|antalet\s+|antal\s+)?"
_WORDS = re.compile(rf"(?<![{_LETTER}])(?:{'|'.join(re.escape(p) for p in sorted(SYNONYMS['quantity'], key=len, reverse=True))})(?![{_LETTER}])")
_GENERIC = {"quantity", "quantities", "qty", "antal", "kvantitet", "menge", "volume", "volym"}


def columns(plan: Plan) -> list[tuple[str, str]]:
    """Every column of the plan named as a quantity, keys and references left out."""
    from . import amounts
    from .prefixed_names import plain
    linked = {(r.source, c) for r in plan.relationships for c in r.source_cols} | {(t, c) for t, (cols, _) in plan.keys.items() for c in cols}
    return [(t.name, c.name) for t in plan.schema for c in t.columns
            if (t.name, c.name) not in linked and amounts.is_quantity_like(plain(t.name, c.name), c.data_type)]


def _group_spans(text: str, plan: Plan) -> list[tuple[int, int]]:
    """Where the line says what it is per: from each grouping word to the last table, column or period it names."""
    from . import answers
    names = [t.name for t in plan.schema]
    spans = []
    for m in re.finditer(rf"(?<![{_LETTER}])(?:" + "|".join(re.escape(g) for g in sorted(answers.GROUP, key=len, reverse=True)) + rf")(?![{_LETTER}])", text):
        end, words = m.end(), list(re.finditer(rf"[{_LETTER}ß]+", text[m.end():]))[:8]
        i = 0
        while i < len(words):
            two = [w.group() for w in words[i:i + 2]]
            if not (answers._phrase_table(two, names) or answers._phrase_column(two, plan, names)):
                pair = False
            else:
                pair = len(two) == 2 and (answers._table_for("_".join(two), names) or two[1] in answers.LINE_WORDS
                                          or answers._column_for("_".join(two), plan, names))
            i += 2 if pair else 1
            end = m.end() + words[min(i, len(words)) - 1].end()
            if i < len(words) and words[i].group() in ("and", "och"):
                i += 1
                continue
            break
        spans.append((m.start(), end))
    return spans


def _named(text: str, cols: list[tuple[str, str]]) -> tuple[list[tuple[str, str]], tuple[int, int] | None]:
    """The quantity columns whose own name the words hold, by the longest name, and where it stands."""
    from .prefixed_names import plain
    words = list(re.finditer(rf"[{_LETTER}ß]+", text))
    for n in range(min(4, len(words)), 0, -1):
        for i in range(len(words) - n + 1):
            said = _norm("".join(w.group() for w in words[i:i + n]))
            hit = [(t, c) for t, c in cols if _norm(plain(t, c)) == said]
            if hit:
                return hit, (words[i].start(), words[i + n - 1].end())
    return [], None


def _reaches(plan: Plan, table: str, others: list[str]) -> bool:
    from .graphs import safest_path
    return all(o == table or ((p := safest_path(plan, table, o)) is not None and all(s["forward"] for s in p)) for o in others)


def read(plan: Plan, text: str, grain: str | None) -> dict | None:
    """None: the line asks for no quantity. {"column": (table, column), "text": the line without the word, as a total or an
    average}, or {"question": why no column is chosen, "text": the line without the word}."""
    from . import answers
    from .requirements_draft import _read_words
    low = re.sub(r"\s+", " ", text.lower())
    cols = columns(plan)
    groups = _group_spans(low, plan)
    head = list(low)
    for a, b in groups:
        head[a:b] = " " * (b - a)
    head = "".join(head)
    if not groups and not grain and not answers._has(" " + low + " ", answers.SUM + answers.AVG):
        return None                                           # "quantity" alone: which number, and per what, is asked already
    own, at = _named(head, cols)
    if own and _norm(head[at[0]:at[1]]) == "antal" and _counts_something(head[at[1]:], plan):
        own, at = [], None                                    # "antal order": the orders are counted, whatever column is called antal
    m = _WORDS.search(head) or re.search(rf"(?<![{_LETTER}])antal(?:et)?(?![{_LETTER}])(?=\s*$)", head)
    if m and (not at or m.end() - m.start() > at[1] - at[0]):  # "antal sålda", though a column is called antal
        own, at = [], m.span()
    if not at:
        by = next((low[a:b] for a, b in groups if _WORDS.search(low[a:b]) or _named(low[a:b], cols)[0]), None)
        if by is None or answers._has(" " + low + " ", answers.COUNT + answers.MOST):
            return None
        return {"text": low, "question": f"'{by.strip()}' names the quantity and not what it is per. Write it as: total "
                                         "quantity per <table or column>."}
    before = re.search(_COUNT_WORDS + r"$", head[:at[0]])     # "number of pieces": the pieces are the quantity
    at = (before.start() if before else at[0], at[1])
    said = low[at[0]:at[1]].strip()
    rest = head[:at[0]] + " " + head[at[1]:]
    if answers._has(" " + rest + " ", answers.COUNT + answers.MOST):
        return None                                           # "number of order lines with a quantity": the lines are counted
    per = [low[a:b] for a, b in groups]
    others: list[str] = []
    for p in per:
        others += [t for t in _read_words(plan, p)[0] if t not in others]
    named = _read_words(plan, rest)[0]
    pool = own if own and _norm(said) not in _GENERIC else cols
    if named:
        pool = [(t, c) for t, c in pool if t in named or any(r.source == t and r.target in named for r in plan.relationships)]
    fits = [(t, c) for t, c in pool if _reaches(plan, t, others)]
    if len(fits) > 1 and named:                               # the table and the column's exact name: nothing is left to ask
        exact = [x for x in fits if x[0] in named and x in own]
        fits = exact if len(exact) == 1 else fits
    rest_all = low[:at[0]] + " " + low[at[1]:]
    if len(fits) == 1:
        t, c = fits[0]
        word = "" if answers._has(" " + rest + " ", answers.SUM + answers.AVG) else "total "
        return {"column": (t, c), "text": word + rest_all}
    where = " ".join(x.strip() for x in per) or "in total"
    if fits:
        return {"text": rest_all, "question": f"'{said}' {where}: the sum of which column, {', '.join(f'{t}.{c}' for t, c in fits)}? Name the "
                            f"table and the column in the line, for example: total {fits[0][0]} {fits[0][1]} {where}."}
    why = (f"no column of {', '.join(named)}, or of a table that points at it, is named as a quantity" if named and cols else
           f"{', '.join(f'{t}.{c}' for t, c in cols)} cannot be summed {where}, by the links of this plan" if cols else
           "no numeric column of this plan is named as a quantity")
    return {"text": rest_all, "question": f"'{said}' {where}: {why}. Which column holds the quantity? Name it in the line, or write what to "
                        "count (for example: number of <table> per <table>)."}


def _counts_something(after: str, plan: Plan) -> bool:
    from . import answers
    words = answers._words(after)[:2]
    return bool(words and answers._phrase_table(words, [t.name for t in plan.schema]))
