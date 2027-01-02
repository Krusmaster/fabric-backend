"""SAPMIG1 (2 January 2027): the tables, the example and the figure of the docs page "From SAP ECC to SAP S/4HANA: what
happens to your reports" (/docs/concepts/sap-ecc-to-s4hana).

DOCS.md stays the one source of the text; concepts.fill() puts `placeholders()` in it and concepts.figures() takes
`figures()`. The table of what changed is written from the mapping file, each row with the section of SAP's
Simplification List it was read from; the example's numbers are sap_move_demo.facts()'s own, measured on the invented
company when the page is made, so no number is typed by hand. tests/test_sapmig1_page.py pins it."""
from __future__ import annotations

import html
import re
from functools import lru_cache

from . import sap_bw, sap_move, sap_move_demo

E = html.escape


@lru_cache(maxsize=1)
def facts() -> dict:
    return sap_move_demo.facts()


def _names(names: list[str], limit: int = 6) -> str:
    if not names:
        return "none"
    shown = ", ".join(f"`{n}`" for n in names[:limit])
    return shown + (f" and {len(names) - limit} more" if len(names) > limit else "")


def mapping_md() -> str:
    """One row per row of the mapping file: old, new, kind, what SAP states, and the section it was read in."""
    m = sap_move.mapping()
    # the kind stands first: a row that starts with a name in code type would read as a row of the tool table (tests/test_site.py)
    out = ["| Kind | In SAP ERP | In SAP S/4HANA | What SAP's list states | Section |", "| --- | --- | --- | --- | --- |"]
    for r in m["rows"]:
        section = ", ".join(re.search(r"section ([\d.]+)", m["sources"][s]["title"]).group(1) for s in r["sources"])
        out.append(f"| {r['kind']} | {_names(r['old']) if r['old'] else 'every table with the field'} "
                   f"| {_names(r['new']) if r['new'] else 'no table of that name'} | {r['what']} | {section} |")
    return "\n".join(out)


def kinds_md() -> str:
    return "\n".join(f"- **{k}**: {v}" for k, v in sap_move.mapping()["kinds"].items())


def source_md() -> str:
    s = next(iter(sap_move.mapping()["sources"].values()))
    title = s["title"].split(", section")[0]
    return f"[{title}]({s['url']}), read on 2 January 2027"


def found_md() -> str:
    """What the mapping says on the invented company's two schemas."""
    f = facts()["mapping"]
    cols = f["custom_columns"]
    found = [k for k, v in cols.items() if v != "no" and k.startswith(sap_move_demo.OLD)]
    lost = [k for k, v in cols.items() if v == "no"]
    return "\n".join([
        f"- {f['rows_that_apply']} of the {f['rows_in_file']} rows of the mapping apply to these two schemas.",
        f"- {len(f['links_to_rework'])} links of the old plan end in a table the move changed (all three from the index table `BSIS`, "
        "which the new schema does not have).",
        f"- One filter to look at: {_names([x.split('.', 1)[1] for x in f['filters_to_check']])}, the document category that became longer.",
        f"- One custom table ({_names([x.split('.', 1)[1] for x in f['custom_tables']])}) is in the old schema only.",
        f"- Custom field {_names([x.split('.', 1)[1] for x in found])} is found again in the new schema; "
        f"{_names([x.split('.', 1)[1] for x in lost])} is not. Both are for a person to follow up.",
    ])


def _n(x) -> str:
    return f"{float(x):,.2f}".replace(",", " ").rstrip("0").rstrip(".") if x is not None else "none"


def compare_md() -> str:
    """The ledger comparison of the invented company, one ledger: a row per company code and year."""
    rows = facts()["comparison"]["ledger_rows"]["0L"]
    # the currency stands last: a year followed by a currency code would read as an amount of money
    out = ["| Company code | Year | Documents, old | Documents, new | Total without sign, old | Total without sign, new | State | Currency |",
           "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for r in sorted(rows, key=lambda r: (r["company_code"], r["year"])):
        o, n = r["old"] or {}, r["new"] or {}
        out.append(f"| {r['company_code']} | {r['year']} | {o.get('documents', 'none')} | {n.get('documents', 'none')} | "
                   f"{_n(o.get('absolute_total'))} | {_n(n.get('absolute_total'))} | {r['state']} | {r['currency'] if r['new'] else 'not named'} |")
    return "\n".join(out)


def traps_md() -> str:
    n = facts()["numbers"]
    return "\n".join([
        f"- **A plain sum of the new ledger table is double.** The debit side of company code 1000 in 2026 is {_n(n['debit_1000_2026_old'])} in the old "
        f"schema and {_n(n['debit_1000_2026_new_one_ledger'])} in one ledger of the new one. Added over both ledgers the new table gives "
        f"{_n(n['debit_1000_2026_new_all_ledgers'])}.",
        f"- **A plain sum of the old line table is double too.** `BSEG` stores amounts without a sign. Added without the debit and credit "
        f"indicator, the same company code and year gives {_n(n['plain_sum_old_unsigned_1000_2026'])}; with it, debit and credit cancel out.",
        f"- **Lines are not documents.** The old schema has {n['lines_old']} lines and one ledger of the new one {n['lines_new_one_ledger']} "
        f"(both ledgers: {n['lines_new_all_ledgers']}). One posting was split into three lines in the new system, with the same total. "
        "The comparison shows the lines and decides on documents and totals.",
        f"- **A row that is no document line.** `MATDOC` has {n['matdoc_rows']} rows and `MSEG` {n['mseg_rows']}; {n['matdoc_document_lines']} of the "
        "new rows are document lines. Per unit of measure the quantities agree.",
    ])


def summary_md() -> str:
    c = facts()["comparison"]["checks"]
    d = c["documents"]
    return (f"Document headers, per company code and year: {d.get('equal', 0)} groups equal, {d.get('differs', 0)} differs, "
            f"{d.get('only in old', 0)} only in the old schema, {d.get('only in new', 0)} only in the new one.")


def bw_names_md() -> str:
    rows = [("`F` and `E` + cube", "the two fact tables of an InfoCube", "`/BIC/FSALES`, `/BIC/ESALES`"),
            ("`D` + cube + `P`, `T`, `U`, `1` ...", "the cube's dimension tables", "`/BIC/DSALESP`"),
            ("`A` + object + `00`, `40`", "a standard DataStore object: active data, activation queue", "`/BIC/AORDERS00`"),
            ("`A` + object + `1`, `2`, `3`", "a DataStore object (advanced): inbound table, active data, change log", "`/BIC/AORDERS2`"),
            ("`P`, `Q`, `T` + characteristic", "master data: attributes, time-dependent attributes, texts", "`/BI0/PCUSTOMER`"),
            ("`S`, `X`, `Y` + characteristic", "the SID table, and the two tables that hold attributes as SIDs", "`/BI0/SCUSTOMER`")]
    out = ["| The name after `/BI0/` or `/BIC/` | What the table is | Example |", "| --- | --- | --- |"]
    return "\n".join(out + [f"| {a} | {b} | {c} |" for a, b, c in rows])


def bw_traps_md() -> str:
    """The traps sap_bw names on a schema that holds every kind of table, each with the pages it was read on."""
    names = ["BIC_FSALES", "BIC_ESALES", "BIC_DSALESP", "BIC_AORDERS1", "BIC_AORDERS2", "BIC_AORDERS3", "BI0_QCUSTOMER", "BI0_SCUSTOMER", "BI0_XCUSTOMER"]
    out, seen = [], set()
    for o in sap_bw.objects(names):
        for t in o["traps"]:
            if t["title"] in seen:
                continue
            seen.add(t["title"])
            links = ", ".join(f"[{s['title'].split(' (')[0]}]({s['url']})" for s in t["sources"])
            out.append(f"- **{t['title']}.** {t['text']} ({links})")
    return "\n".join(out)


def placeholders() -> dict:
    return {"CONCEPT_SAPMOVE_MAPPING": mapping_md, "CONCEPT_SAPMOVE_KINDS": kinds_md, "CONCEPT_SAPMOVE_SOURCE": source_md,
            "CONCEPT_SAPMOVE_FOUND": found_md, "CONCEPT_SAPMOVE_COMPARE": compare_md, "CONCEPT_SAPMOVE_TRAPS": traps_md,
            "CONCEPT_SAPMOVE_SUMMARY": summary_md, "CONCEPT_SAPMOVE_BW_NAMES": bw_names_md, "CONCEPT_SAPMOVE_BW_TRAPS": bw_traps_md}


# ------------------------------------------------------------------ the figure ------------------------------------
# (old tables, new tables, kind): five rows of the mapping, drawn as they are in the file
_DRAWN = ("pricing_result", "material_documents", "sd_header_status", "fi_line_items", "fi_index_and_totals")
_SHORT = {"fi_index_and_totals": (["BSIS", "BSID", "GLT0 ..."], [])}


def _drawn() -> list[tuple[list[str], list[str], str]]:
    rows = {r["id"]: r for r in sap_move.mapping()["rows"]}
    return [(*_SHORT.get(i, (rows[i]["old"], rows[i]["new"])), rows[i]["kind"]) for i in _DRAWN]


def _box(x: float, y: float, w: float, text: str, cls: str = "cx-tab") -> str:
    return (f'<g class="{cls}"><rect x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="30" rx="9"/>'
            f'<text x="{x + w / 2:.0f}" y="{y + 20:.0f}" text-anchor="middle" class="cx-s">{E(text)}</text></g>')


def _svg(stacked: bool) -> str:
    mark = "sapmove-n-ah" if stacked else "sapmove-ah"
    parts, y = [], 44
    if stacked:
        width, bw = 340, 100
        parts.append(f'<text x="8" y="24" class="cx-n">Old schema, then new schema</text>')
        for old, new, kind in _drawn():
            for k, t in enumerate(old):
                parts.append(_box(8 + k * (bw + 8), y, bw, t))
            parts.append(f'<path class="cx-edge cx-if" d="M24 {y + 32} V{y + 62}" marker-end="url(#{mark})"/>'
                         f'<text x="38" y="{y + 52}" class="cx-s cx-if-l">{E(kind)}</text>')
            y += 68
            if new:
                for k, t in enumerate(new):
                    parts.append(_box(8 + k * (bw + 8), y, bw if len(new) > 1 else 150, t))
            else:
                parts.append(_box(8, y, 240, "no stored table of that name", "cx-node cx-nokey"))
            y += 52
        height = y - 10
    else:
        width, bw, right = 760, 92, 440
        parts.append(f'<text x="8" y="24" class="cx-n">Old system, as landed</text><text x="{right}" y="24" class="cx-n">New system, as landed</text>')
        for old, new, kind in _drawn():
            for k, t in enumerate(old):
                parts.append(_box(8 + k * (bw + 8), y, bw, t))
            x1 = 8 + len(old) * (bw + 8)
            parts.append(f'<path class="cx-edge cx-if" d="M{x1} {y + 15} H{right - 8}" marker-end="url(#{mark})"/>'
                         f'<text x="{(x1 + right - 8) / 2:.0f}" y="{y + 9}" text-anchor="middle" class="cx-s cx-if-l">{E(kind)}</text>')
            if new:
                for k, t in enumerate(new):
                    parts.append(_box(right + k * (bw + 8), y, bw if len(new) > 1 else 150, t))
            else:
                parts.append(_box(right, y, 240, "no stored table of that name", "cx-node cx-nokey"))
            y += 50
        height = y - 6
    said = ("Five rows of the mapping: KONV is renamed PRCD_ELEMENTS; MKPF and MSEG are merged into MATDOC; VBUK is split into columns of VBAK, "
            "LIKP and VBRK; BSEG has changed meaning beside ACDOCA; the index tables such as BSIS are views in the new system.")
    return (f'<svg class="cx-svg cx-svg-fit" viewBox="0 0 {width} {height:.0f}" width="{width}" role="img" aria-label="{E(said)}">'
            f'<defs><marker id="{mark}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
            '<path d="M0 0 10 5 0 10z" class="cx-ah"/></marker></defs>' + "".join(parts) + "</svg>")


def _figure(inner: str) -> str:
    return ('<figure class="cx-fig cx-doms"><div class="cx-frame"><div class="cx-wide">' + _svg(False) + '</div><div class="cx-narrow">'
            + _svg(True) + '</div></div><figcaption class="muted tiny">Five of the rows of the mapping, with the kind of change on each arrow. '
            'The names are SAP table names as SAP\'s Simplification List gives them; the dashed box is a name that is a view in the new '
            'system.</figcaption></figure>' + inner)


def figures() -> dict:
    return {"sap-move-map": _figure}
