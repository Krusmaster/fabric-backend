"""NAMEFIX3: one naming rule for every output that must give distinct names (graphql.field_names' rule, FINDFIX2):
the item already named as the result keeps the name, else the first in order, and the others get `_2`, `_3`, ...
skipping names already taken. Pure: no I/O and no platform format, so the engine (gold.py) can use it too. The
ontology drafts and definition (ontology.py, which re-exports it) and the gold views (gold.py) use it."""
from __future__ import annotations


def unique_names(items: list[tuple], reserved: set[str] = frozenset(), fold=None) -> dict:
    """TTLFIX1: graphql.field_names' rule (FINDFIX2) for any names. `items` is [(key, name, exact)] in order, `exact`
    when the source object is already called `name` (a column `kund_nr`, a table `OrderItems`). Where several items give
    one name, the exact one keeps it (else the first in order), and each other one gets `<name>_2`, `<name>_3`, ...
    skipping every name an item gives and every name in `reserved`. Names are compared with the first letter
    lower-cased, as Ontology Playground makes its graph ids; NAMEFIX3: `fold` (str.lower) compares them in any case,
    for names that must differ in more than case (TMDL object names, part paths, view names). Returns {key: name};
    items that share no name keep theirs."""
    def k(n: str) -> str:
        return fold(n) if fold else n[:1].lower() + n[1:]
    groups: dict[str, list[tuple]] = {}
    for item in items:
        groups.setdefault(k(item[1]), []).append(item)
    out = {key: name for key, name, _ in items}
    taken = {k(name) for _, name, _ in items} | {k(n) for n in reserved}
    for group in groups.values():
        if len(group) < 2:
            continue
        keeper = next((it for it in group if it[2]), group[0])
        n = 2
        for key, name, _ in group:
            if key == keeper[0]:
                continue
            while k(f"{name}_{n}") in taken:
                n += 1
            out[key] = f"{name}_{n}"
            taken.add(k(out[key]))
    return out
