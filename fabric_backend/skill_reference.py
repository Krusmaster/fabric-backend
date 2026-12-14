"""The system files of the skill krusgraph-data-architecture, generated from the knowledge packs (round SK2).

The skill (plugin/krusgraph-data-architecture/skills/krusgraph-data-architecture/) has hand-written files (SKILL.md, the
general files in reference/, NOTICE.md) and generated ones: one reference file per system area, written from
`fabric_backend/packs/` by this module, the same pattern as pack_manifest.py. The packs stay the one source of truth;
tests/test_sk2_data_architecture_skill.py fails when a regeneration would change anything, so a pack change without a
regeneration is red.

What is generated:
  - reference/<file>.md per entry of FILES (and one file per pack module FILES does not name, so a new pack gets a
    file without a change here): a status header (the manifest's review_status, sources opened of cited, links counted
    on a real system), then per module its tables, relationships and traps, then the sources;
  - the part between the markers in reference/cross-system.md: relationships whose two tables come from different packs;
  - the part between the markers in SKILL.md: one row per system file;
  - the part between the markers in NOTICE.md: the pack versions.
The skill is then copied whole to plugin/krusgraph/skills/krusgraph-data-architecture/, so both plugins carry the same
files (a plugin cannot point outside its own directory).

    expected()           -> {path relative to the repository: text} for every file of both copies
    stale()              -> the paths whose file on disk differs from expected() (or is missing or extra)
    python -m fabric_backend.skill_reference           lists what is stale; exit 1 when anything is
    python -m fabric_backend.skill_reference --write   writes the files

It reads sap_pack.load(pack) and pack_manifest.load(pack) only. Nothing here connects to anything, and nothing in the
skill is executable.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from . import pack_manifest, sap_pack

ROOT = Path(__file__).resolve().parents[1]
NAME = "krusgraph-data-architecture"
SKILL = ROOT / "plugin" / NAME / "skills" / NAME
MIRRORS = (ROOT / "plugin" / "krusgraph" / "skills" / NAME,)
REFERENCE = "reference"

# (file, pack, modules, system, what it covers). A module of a pack that is not named here gets a file of its own.
FILES: tuple[tuple[str, str, tuple[str, ...], str, str], ...] = (
    ("sap-order-to-cash", "sap", ("order_to_cash",), "SAP", "order to cash"),
    ("sap-procure-to-pay", "sap", ("procure_to_pay",), "SAP", "procure to pay"),
    ("sap-finance", "sap", ("finance", "accounting_document", "pricing"), "SAP", "finance, accounting document, pricing"),
    ("sap-business-partner", "sap", ("business_partner",), "SAP", "business partner"),
    ("sap-cds-views", "sap", ("cds_order_to_cash", "cds_master_data", "cds_journal"), "SAP",
     "CDS views: order to cash, master data, journal"),
    ("dynamics365-dataverse", "dynamics365", ("dataverse",), "Dynamics 365", "Dataverse (Sales, Customer Service)"),
    ("dynamics365-business-central", "dynamics365", ("business_central",), "Dynamics 365", "Business Central"),
    ("salesforce", "salesforce", ("salesforce",), "Salesforce", "Salesforce"),
    ("younium", "younium_salesforce", ("younium",), "Younium", "Younium"),
)
CROSS = "cross-system"
PERSONAL = {"P1": "name", "P2": "e-mail", "P3": "telephone", "P4": "national id", "P5": "address", "P6": "birth date"}
NOT_VERIFIED = "No link here has been counted against a real customer system"
STATUS_TEXT = {
    "proposed": "The pack is written from public documentation and has not been reviewed by its maintainer.",
    "reviewed": "The pack's maintainer has read it against its sources.",
}


def status_line(review_status: str) -> str:
    """The status sentence every generated system file opens with."""
    return f"**Status: {review_status}.** {STATUS_TEXT.get(review_status, 'See the pack manifest.')}"


# ------------------------------------------------------------------ which module goes where ------------------------

def _own_modules(pack: str, merged: dict) -> list[str]:
    """The modules a pack holds itself, in load order: not the ones it reads from another pack with `.include`."""
    return [m["module"] for m in merged["modules"] if m["file"].startswith(f"packs/{pack}/")]


def public_packs() -> list[str]:
    """SAPX1: the packs in this repository's packs/ only. A pack a private extension adds (the SAP pack, part of the
    hosted service; private_ext.py) is never written into the public plugin, even where it is installed."""
    return [p for p in sap_pack.available() if sap_pack.pack_dir(p).parent == sap_pack.PACKS]


def files() -> list[dict]:
    """Every generated system file: {file, pack, modules, system, covers}. FILES first, then one file per pack module
    FILES does not name. Only the packs in this repository (public_packs)."""
    public = set(public_packs())
    out = [{"file": f, "pack": p, "modules": list(ms), "system": s, "covers": c} for f, p, ms, s, c in FILES if p in public]
    named = {(e["pack"], m) for e in out for m in e["modules"]}
    for pack in sorted(public):
        merged = sap_pack.load(pack)
        for m in _own_modules(pack, merged):
            if (pack, m) not in named:
                title = next(x["title"] for x in merged["modules"] if x["module"] == m)
                out.append({"file": f"{pack}-{m}".replace("_", "-"), "pack": pack, "modules": [m],
                            "system": pack_manifest.load(pack).get("title", pack).split(":")[0], "covers": title.split(":")[0]})
    return out


def _origin(pack: str) -> dict[str, str]:
    """Table name -> the pack whose own module describes it (an included table comes from the other pack)."""
    merged = sap_pack.load(pack)
    files_of = {m["module"]: m["file"] for m in merged["modules"]}
    return {name: files_of[t["module"]].split("/")[1] for name, t in merged["tables"].items()}


def _system(pack: str, table: str) -> str:
    """The system a table of a pack belongs to, as the skill names it: the system of the file its module goes to."""
    merged = sap_pack.load(pack)
    module = merged["tables"][table]["module"]
    origin = _origin(pack)[table]
    return next((e["system"] for e in files() if e["pack"] == origin and module in e["modules"]), origin)


def _cross(pack: str, r: dict) -> bool:
    origin = _origin(pack)
    return origin.get(r["source"], pack) != origin.get(r["target"], pack)


# ------------------------------------------------------------------ rendering one line per claim -------------------

def ref(table: str, cols: list[str]) -> str:
    return f"{table}.{'+'.join(cols)}"


def _display(t: dict) -> str:
    return f"**{t['name']}**" + (f" ({t['source_name']})" if t.get("source_name") else "")


def _sources(ids: list[str]) -> str:
    return "Sources: " + ", ".join(f"`{s}`" for s in ids) + "."


def table_line(t: dict) -> list[str]:
    parts = [f"- {_display(t)}: {t['en'].rstrip('.')}.", f"Level: {t['level']}.", f"Key: {'+'.join(t['key'])}."]
    for u in t.get("unique_keys") or []:
        parts.append(f"Also unique: {'+'.join(u)}.")
    if t.get("amounts"):
        parts.append("Amounts: " + "; ".join(f"{a['column']} ({a['level']} level, currency {a['currency']})"
                                              for a in t["amounts"]) + ".")
    if t.get("personal"):
        parts.append("Personal data: " + ", ".join(f"{p['column']} ({PERSONAL.get(p['rule'], p['rule'])})"
                                                    for p in t["personal"]) + ".")
    if t.get("variants"):
        parts.append(f"Variants: {', '.join(t['variants'])}.")
    if t.get("corresponds_to"):
        c = t["corresponds_to"]
        parts.append(f"Reads the rows of {c['table']}" + (f": {c['note'].rstrip('.')}." if c.get("note") else "."))
    parts.append(_sources(t["sources"]))
    lines = [" ".join(parts)]
    note = " ".join(x.strip() for x in (t.get("key_note"), t.get("note")) if x)
    if note:
        lines.append(f"  Note: {note}")
    return lines


def _where(w: dict) -> str:
    if w.get("blank"):
        return f"{w['side']} {w['column']} is blank"
    return f"{w['side']} {w['column']} in {', '.join(w['in'])}"


def relationship_line(r: dict) -> str:
    parts = [f"- {ref(r['source'], r['source_cols'])} -> {ref(r['target'], r['target_cols'])}", r["cardinality"]]
    parts.append("listed, not applied" if r.get("apply") is False else "applied")
    if r.get("role"):
        parts.append(f"role {r['role']}")
    if r.get("kind") == "unique":
        parts.append("on a unique key of the target, not its primary key")
    if r.get("valid_on"):
        v = r["valid_on"]
        when = f"the source's {v['source_date']}" if v.get("source_date") else "the date of the query"
        parts.append(f"the target row valid on {when} ({v['target_from']} to {v['target_to']})")
    if r.get("where"):
        parts.append("only where " + " and ".join(_where(w) for w in r["where"]))
    if r.get("optional"):
        parts.append("a blank or all-zero value means no reference")
    if r.get("variants"):
        parts.append(f"variants {', '.join(r['variants'])}")
    if r.get("association"):
        parts.append(f"CDS association {r['association']}")
    line = " · ".join(parts) + "."
    if r.get("condition"):
        line += (" Condition: " if r.get("apply") is False else " Note: ") + r["condition"].strip()
    if r.get("verified"):
        line += f" Counted on {len(r['verified'])} run(s) where the link held."
    return line + " " + _sources(r["sources"])


def trap_line(t: dict) -> str:
    return f"- **{t['title'].rstrip('.')}** (`{t['id']}`). {t['text'].strip()} {_sources(t['sources'])}"


def source_line(sid: str, s: dict) -> str:
    seen = "Opened" if s.get("fetched") else "Not opened; cited from public knowledge and unverified"
    return f"- `{sid}`: {s['title'].rstrip('.')}. {s['publisher']}. {s['url']} {seen}. {s.get('note', '').strip()}".rstrip()


# ------------------------------------------------------------------ the files -------------------------------------

def _header_lines(pack: str, title: str, cited: list[str], rels: list[dict]) -> list[str]:
    merged = sap_pack.load(pack)
    man = pack_manifest.load(pack)
    opened = sum(1 for s in cited if merged["sources"][s].get("fetched"))
    counted = sum(1 for r in rels if r.get("verified"))
    lines = [
        f"# {title}", "",
        f"Generated from `fabric_backend/packs/{pack}/` (pack `{pack}`, version {man['version']}) by "
        "`python -m fabric_backend.skill_reference --write`. Do not edit by hand; change the pack and regenerate.", "",
        status_line(man["review_status"]) + f" Sources opened when the pack was written: {opened} of the {len(cited)} "
        f"cited in this file. Links counted on a real system: {counted} of {len(rels)}. "
        + (f"{NOT_VERIFIED}. " if not counted else "")
        + "Every key and link below is a candidate from public documentation, not a fact about your data: count it "
        "on your rows before relying on it.", "",
        "Variants: " + " ".join(f"`{k}`: {v}" for k, v in sorted(merged["variants"].items())), "",
        "Each link reads `source.columns -> target.columns`. \"applied\" means the pack joins it for every row; \"listed, "
        "not applied\" means it holds only under its condition.",
    ]
    return lines


def system_file(entry: dict) -> str:
    pack = entry["pack"]
    merged = sap_pack.load(pack)
    titles = {m["module"]: m["title"] for m in merged["modules"]}
    sections, cited, rels, cross = [], [], [], 0
    for mod in entry["modules"]:
        tables = [t for t in merged["tables"].values() if t["module"] == mod]
        mod_rels = [r for r in merged["relationships"] if r["module"] == mod]
        own = [r for r in mod_rels if not _cross(pack, r)]
        cross += len(mod_rels) - len(own)
        traps = [t for t in merged["traps"] if t["module"] == mod]
        rels += own
        for x in tables + own + traps:
            cited += [s for s in x["sources"] if s not in cited]
        head = titles[mod].split(":", 1)
        name = head[0].strip()
        sections.append((name, head[1].strip() if len(head) > 1 else "", tables, own, traps))
    title = f"{entry['system']}: {entry['covers']}" if entry["system"] != entry["covers"] else entry["system"]
    lines = _header_lines(pack, title, cited, rels)
    lines += ["", "## Contents", ""]
    lines += [f"- {name}: tables, relationships, traps" for name, *_ in sections] + ["- Sources"]
    for name, about, tables, own, traps in sections:
        lines += ["", f"## {name}", ""]
        if about:
            lines += [about[0].upper() + about[1:].rstrip(".") + ".", ""]
        lines += [f"### Tables ({len(tables)})", ""]
        for t in tables:
            lines += table_line(t)
        lines += ["", f"### Relationships ({len(own)})", ""]
        lines += [relationship_line(r) for r in own] or ["None."]
        lines += ["", f"### Traps ({len(traps)})", ""]
        lines += [trap_line(t) for t in traps] or ["None."]
    if cross:
        lines += ["", f"Links from these tables to another system's tables ({cross}) are in `{CROSS}.md`."]
    lines += ["", "## Sources", ""]
    lines += [source_line(s, merged["sources"][s]) for s in sorted(cited)]
    return "\n".join(lines) + "\n"


def cross_part() -> str:
    lines = []
    for pack in public_packs():
        merged = sap_pack.load(pack)
        rels = [r for r in merged["relationships"] if _cross(pack, r)]
        if not rels:
            continue
        man = pack_manifest.load(pack)
        names = {r[side] for r in rels for side in ("source", "target")}
        systems = " and ".join(sorted({_system(pack, n) for n in names}))
        lines += [f"### Pack `{pack}` ({systems})", "",
                  status_line(man["review_status"]) + f" Pack version {man['version']}. {NOT_VERIFIED}.", ""]
        lines += [relationship_line(r) for r in rels]
        cited = sorted({s for r in rels for s in r["sources"]})
        lines += ["", "Sources:", ""] + [source_line(s, merged["sources"][s]) for s in cited] + [""]
    if not lines:
        return "None of the packs describes a link between two systems.\n"
    return "Today only one pack describes links between two systems' standard objects; the rest of the packs describe " \
           "one system each.\n\n" + "\n".join(lines).rstrip() + "\n"


def systems_part() -> str:
    lines = ["| System | File | Covers | Tables |", "| --- | --- | --- | --- |"]
    for e in files():
        merged = sap_pack.load(e["pack"])
        names = [n for n, t in merged["tables"].items() if t["module"] in e["modules"]]
        shown = ", ".join(names[:8]) + (", ..." if len(names) > 8 else "")
        path = f"{REFERENCE}/{e['file']}.md"
        lines.append(f"| {e['system']} | [{path}]({path}) | {e['covers']} | {len(names)} ({shown}) |")
    return "\n".join(lines) + "\n"


def packs_part() -> str:
    lines = ["| Pack | Version | Status | Tables | Relationships | Traps | Sources opened |", "| --- | --- | --- | --- | --- | --- | --- |"]
    for pack in public_packs():
        merged = sap_pack.load(pack)
        own = set(_own_modules(pack, merged))
        man = pack_manifest.load(pack)
        tables = [t for t in merged["tables"].values() if t["module"] in own]
        rels = [r for r in merged["relationships"] if r["module"] in own]
        traps = [t for t in merged["traps"] if t["module"] in own]
        cited = {s for x in tables + rels + traps for s in x["sources"]}
        opened = sum(1 for s in cited if merged["sources"][s].get("fetched"))
        lines.append(f"| `{pack}` | {man['version']} | {man['review_status']} | {len(tables)} | {len(rels)} | {len(traps)} | "
                     f"{opened} of {len(cited)} |")
    return "\n".join(lines) + "\n"


def replace_marked(text: str, marker: str, body: str) -> str:
    """text with the part between `<!-- generated: <marker> begin -->` and `... end -->` replaced by body."""
    begin, end = f"<!-- generated: {marker} begin -->", f"<!-- generated: {marker} end -->"
    rx = re.compile(re.escape(begin) + r"\n.*?" + re.escape(end), re.S)
    if len(rx.findall(text)) != 1:
        raise ValueError(f"expected one pair of markers {marker!r}")
    return rx.sub(lambda _: f"{begin}\n{body}{end}", text)


def _canonical() -> dict[str, str]:
    """{path inside the skill: text} for every file of the skill as it should be."""
    out: dict[str, str] = {}
    for p in sorted(SKILL.rglob("*")):
        if p.is_file():
            out[p.relative_to(SKILL).as_posix()] = p.read_text(encoding="utf-8")
    generated = {f"{REFERENCE}/{e['file']}.md": system_file(e) for e in files()}
    for rel in [k for k in out if k.startswith(f"{REFERENCE}/") and k not in generated and _is_generated(out[k])]:
        del out[rel]                                                     # a file of a module that is gone
    out.update(generated)
    out["SKILL.md"] = replace_marked(out["SKILL.md"], "systems", systems_part())
    out[f"{REFERENCE}/{CROSS}.md"] = replace_marked(out[f"{REFERENCE}/{CROSS}.md"], "cross-system", cross_part())
    out["NOTICE.md"] = replace_marked(out["NOTICE.md"], "packs", packs_part())
    return out


def _is_generated(text: str) -> bool:
    return "`python -m fabric_backend.skill_reference --write`. Do not edit by hand" in text


def expected() -> dict[str, str]:
    """{path relative to the repository: text} for the skill and each copy of it."""
    skill = _canonical()
    out = {}
    for base in (SKILL,) + MIRRORS:
        for rel, text in skill.items():
            out[(base / rel).relative_to(ROOT).as_posix()] = text
    return out


def stale() -> list[str]:
    want = expected()
    have = {}
    for base in (SKILL,) + MIRRORS:
        if base.is_dir():
            have.update({p.relative_to(ROOT).as_posix(): p.read_text(encoding="utf-8") for p in base.rglob("*") if p.is_file()})
    return sorted(k for k in set(want) | set(have) if want.get(k) != have.get(k))


def write() -> list[str]:
    changed = stale()
    want = expected()
    for rel in changed:
        p = ROOT / rel
        if rel in want:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(want[rel], encoding="utf-8")
        else:
            p.unlink()
    return changed


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if "--write" in argv:
        for rel in write():
            print(f"wrote {rel}")
        return 0
    out = stale()
    for rel in out:
        print(f"stale {rel}")
    if not out:
        print("the skill's system files match the packs")
    return 1 if out else 0


if __name__ == "__main__":
    sys.exit(main())
