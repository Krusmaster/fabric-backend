"""A person's own cut of a schema into domains (round FIX6, 29 December 2026): domain_draft's `domains` argument.

    read(plan, {"sales": ["orders", "order_lines"], ...}, validation=None)

The names and the tables are kept as given: no table is moved, added or left out, and no name is changed. What the cut
leaves open is reported in `cut`, never repaired:

- not_in_a_domain: tables of the plan that no domain names;
- not_in_the_plan: names that are no table of the plan;
- named_twice: a table named more than once, with the domains that name it. It stays in each of them;
- no_tables: a domain left without a table of the plan; it gets no contract;
- crossing: the plan's links between two domains, counted per pair, and, when the rows were counted, how many rows
  find nothing. A link is inside when one domain has both its tables.

The rest of the answer has domain_draft's shape: domains, unassigned, interfaces, method. Pure Python, no rows read."""
from __future__ import annotations

from . import domains as D

MAX_DOMAINS, MAX_NAME = 60, 80


def given(cut) -> dict[str, list[str]]:
    from .infer import PlanInputError
    if not isinstance(cut, dict) or not cut:
        raise PlanInputError('domains: {"<domain>": ["<table>", ...], ...}, one list of tables per domain')
    if len(cut) > MAX_DOMAINS:
        raise PlanInputError(f"domains: at most {MAX_DOMAINS} domains")
    for name, tables in cut.items():
        if not isinstance(name, str) or not name.strip() or len(name) > MAX_NAME or not name.isprintable():
            raise PlanInputError(f"domains: a domain needs a name of 1 to {MAX_NAME} printable characters")
        if not isinstance(tables, (list, tuple)) or not all(isinstance(t, str) for t in tables):
            raise PlanInputError(f"domains: {name} needs a list of table names")
    return {k: list(v) for k, v in cut.items()}


def read(p, cut: dict, validation: dict | None = None) -> dict:
    wanted = given(cut)
    tables, rels = D._plan_data(p)
    label = getattr(p, "label", None) or (lambda rule: rule)
    real = {t["name"].lower(): t["name"] for t in tables}
    key = {t["name"]: t["key"] for t in tables}
    domains, slugs, unknown, named = [], {}, [], {}
    for name, listed in wanted.items():
        mine: list[str] = []
        for x in listed:
            t = real.get(x.strip().lower())
            if t is None:
                unknown.append({"domain": name, "table": x[:MAX_NAME]})
                continue
            named.setdefault(t, []).append(name)
            if t not in mine:
                mine.append(t)
        slug = D._slug(name)
        slugs[slug] = slugs.get(slug, 0) + 1
        domains.append({"name": name, "slug": slug if slugs[slug] == 1 else f"{slug}_{slugs[slug]}", "given": True,
                        "name_reason": "the name and the tables are as a person gave them", "tables": mine})
    holds = {t: [d["slug"] for d in domains if t in d["tables"]] for t in named}
    counted = {(r["source"], tuple(c.lower() for c in r["columns"]), r["target"]): r
               for r in (validation or {}).get("relationships", [])}
    interfaces, pairs, crossing = [], {}, 0
    inside = {d["slug"]: {t: 0 for t in d["tables"]} for d in domains}
    for r in rels:
        a, b = holds.get(r["source"], []), holds.get(r["target"], [])
        for s in set(a) & set(b):
            for t in {r["source"], r["target"]}:
                inside[s][t] += 1
        if not a or not b or set(a) & set(b):
            continue
        crossing += 1
        c = counted.get((r["source"], tuple(x.lower() for x in r["source_cols"]), r["target"]))
        for x in a:
            for y in b:
                interfaces.append({"consumer": x, "provider": y, "source": r["source"], "source_cols": r["source_cols"],
                                   "target": r["target"], "target_cols": r["target_cols"], "rule": r.get("rule") or r.get("kind"),
                                   "weight": round(D._weight(r.get("rule", ""), r.get("kind")), 3), **({"check": c["verdict"]} if c else {})})
                pair = pairs.setdefault((x, y), {"consumer": x, "provider": y, "links": 0, "links_counted": 0, "rows_that_find_nothing": 0})
                pair["links"] += 1
                if c and c.get("orphans") is not None:
                    pair["links_counted"] += 1
                    pair["rows_that_find_nothing"] += int(c["orphans"])
    interfaces.sort(key=lambda i: (i["consumer"], i["provider"], i["source"].lower(), i["target"].lower()))
    for d in domains:
        d["reasons"] = {t: "in this domain as given" + ("" if key[t] else "; no key, so a contract cannot promise its rows are unique")
                        + f"; {inside[d['slug']][t]} relationship(s) inside the domain" for t in d["tables"]}
    for pair in pairs.values():
        if not pair["links_counted"]:                      # nothing was counted: no number that could be read as "none"
            del pair["links_counted"], pair["rows_that_find_nothing"]
    missing = [t["name"] for t in tables if t["name"] not in named]
    twice = [{"table": t, "domains": list(dict.fromkeys(ds)), "times": len(ds)} for t, ds in named.items() if len(ds) > 1]
    line = [f"{len(domains)} domain(s) as you gave them; {crossing} link(s) cross between them"
            + ("" if validation is not None or not crossing else ", not counted in the rows (check_rows=true counts them)")]
    line += [f"{len(missing)} table(s) are in no domain"] if missing else []
    line += [f"{len(unknown)} name(s) are no table of the plan"] if unknown else []
    line += [f"{len(twice)} table(s) are named more than once"] if twice else []
    return {"domains": domains,
            "unassigned": [{"table": t, "reason": "in none of the domains you gave"} for t in sorted(missing, key=str.lower)],
            "interfaces": interfaces,
            "cut": {"line": "; ".join(line) + ".", "not_in_a_domain": sorted(missing, key=str.lower), "not_in_the_plan": unknown,
                    "named_twice": twice, "no_tables": [d["name"] for d in domains if not d["tables"]],
                    "crossing": {"links": crossing, "pairs": [pairs[k] for k in sorted(pairs)]}},
            "method": {"algorithm": "none: the domains are a person's own", "validated": validation is not None}}
