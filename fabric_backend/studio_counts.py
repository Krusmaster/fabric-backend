"""Round MAPCOUNT1 (27 December 2026): the map's links counted as the chat counts them.

On the sample shop the map's Plan stage said "Links 6 of 7 hold, 1 not counted" while the chat's Check said "6 of 6
links hold" and "1 needs you"; after Accept the map still said "not counted" while the chat's Decide showed "60 of 60
found (100%)". The cause: the review file's one count (counts.summary through review.build) has every link of the plan
in it, and the link that waits for a decision was proposed apart from the plan's check (rule R5 counted it on its own,
start_flow.open_decisions), so the one count tallied it as "not counted". The chat counts the links the check counted,
and says the proposed link as the decision it is.

Here a link of the review whose check did not count it, and whose check carries the count of the rule that proposed it
(`check.proposed`: {"rows_with_value", "matched"}, the same numbers the chat's Decide says), is taken out of the links'
tally and said apart: "1 to decide" while it waits, "1 accepted by you (60 of 60 found, 100%)" or "1 rejected by you"
once decided. The other links are tallied as before, by counts.summary's own words. A review without such a link (any
review of your own data today) gets None, so its state stays byte for byte as before. Pure; no query, no Fabric.
"""
from __future__ import annotations

from . import counts as _counts

TO_DECIDE = "to_decide"
SAID = {TO_DECIDE: "to decide", "accepted": "accepted by you", "rejected": "rejected by you"}


def found(proposed: dict | None) -> str:
    """"60 of 60 found (100%)": the count the rule that proposed the link made, in the chat's Decide words."""
    p = proposed or {}
    n, m = int(p.get("rows_with_value") or 0), int(p.get("matched") or 0)
    return f"{m} of {n} found ({round(100 * m / n)}%)" if n else ""


def apart(review: dict) -> list[dict]:
    """The links said apart, in the review's order: {"id", "state" (to_decide, accepted, rejected), "said", "count"}."""
    items = {it["id"]: it for it in review.get("items") or []}
    out = []
    for o in (review.get("counts") or {}).get("open") or []:
        it = items.get(o.get("id"))
        if not it or o.get("kind") != "link" or o.get("state") != "not_counted":
            continue
        proposed = (it.get("check") or {}).get("proposed")
        if not isinstance(proposed, dict):
            continue
        state = it.get("review") if it.get("review") in ("accepted", "rejected") else TO_DECIDE
        out.append({"id": it["id"], "state": state, "said": SAID[state], "count": found(proposed)})
    return out


def _part(state: str, xs: list[dict]) -> str:
    said = f"{len(xs)} {SAID[state]}"
    if state == "accepted" and len(xs) == 1 and xs[0]["count"]:
        c = xs[0]["count"]
        said += f" ({c[:c.index(' (')]}, {c[c.index('(') + 1:-1]})"
    return said


def links(review: dict) -> dict | None:
    """The links' tally without the links said apart, and the sentence with them: counts.summary's links fields (total,
    holds, fails, no_rows, not_counted, in_plan, extended) plus to_decide, accepted, rejected and `apart` (the items).
    None when no link is said apart."""
    xs = apart(review)
    if not xs:
        return None
    lk = dict((review.get("counts") or {}).get("links") or {})
    n = len(xs)
    lk["total"] = int(lk.get("total") or 0) - n
    lk["not_counted"] = int(lk.get("not_counted") or 0) - n
    lk["in_plan"] = int(lk.get("in_plan") or 0) - n
    by = {s: [x for x in xs if x["state"] == s] for s in SAID}
    for s in SAID:
        lk[s] = len(by[s])
    words = _counts._sentence("links", lk) if lk["total"] else "none counted"
    lk["sentence"] = ", ".join([words] + [_part(s, by[s]) for s in SAID if by[s]])
    lk["apart"] = xs
    return lk
