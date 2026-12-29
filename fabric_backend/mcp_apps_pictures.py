"""MCP Apps, round n170: the chat demo's pictures in the cards. The founder, 8 November 2026: "in the chat on
krusgraph.com you see the links visually, and proposals for ontology, relationships and data products. I want to see
that in Claude too."

Behind the same flag as the other cards (KRUSGRAPH_MCP_APPS, off unless "1"); with the flag off nothing here runs.

Three pictures, each built from what the tool itself computed, never invented:

- the map (plan_backend, validate_plan, review_plan): every table with its key columns (or "no key"), every relationship
  with its column pair, its rule and its state: passed (grey), failed (red, with the orphan count), the target key is not
  unique (amber), not checked (dotted); in review_plan's card also rejected (dashed) and the review status;
- the ontology proposal (ontology_draft, create_ontology's dry run): the entity types with their key, why an entity type
  has none (a composite key or no key at all, the sentence of the tool's own summary.notes), and the relationship types;
- the data products (domain_draft): each proposed domain as a card with its tables, an owner nobody has chosen yet, and
  the Builder's dry-run buttons for that product's tables (mcp_apps_build: an API for GraphQL, a semantic model).

How the data reaches the card. The tool's text answer is unchanged: text-only clients read the same text as before. The
picture's data goes only into `structuredContent` (mcp_apps.call_result), under `map`, `ontology` and `products`. The
tool's function hands what it computed to `keep()` while the call runs (a ContextVar that mcp_apps.structured opens
around the call; nothing is kept when no card is listening), so a picture never re-reads Fabric.

How the card draws it. ERCLEAN1 (29 December 2026): with the cards' own quiet map (mcp_apps_map.py): white, thin grey
right-angled lines in the gaps between the tables, and a colour, a sign and a label only on what failed or needs a
decision. Before, the drawing was cut out of the chat demo (static/chat-demo.js); the site's chat demo keeps its own.
The Model editor of the Fabric item draws with the same code (workload/scripts/build_card_map.py).

Under every picture is the same content as a list (each table, each link with its state), which a screen reader and the
keyboard reach; focusing a line marks its link or table in the picture.
"""
from __future__ import annotations

import contextvars

from . import mcp_apps_map as card_map

MAX_TABLES = 60                 # a picture beyond this is not readable at a card's width; the list then says so
MAX_LINKS = 120
EXTRA_TOOLS = ("ontology_draft", "domain_draft")    # tools that got a card in n170 (the build card)
PICTURE_TOOLS = ("plan_backend", "validate_plan", "review_plan", "ontology_draft", "create_ontology", "domain_draft")

_STASH: contextvars.ContextVar[dict | None] = contextvars.ContextVar("krusgraph_card_pictures", default=None)


# ------------------------------------------------------------------ handing data from the tool to the card -----------

def begin():
    """Opens a stash for one call (mcp_apps.structured does this around a tool in PICTURE_TOOLS); returns the token."""
    return _STASH.set({})


def end(token) -> dict:
    stash = _STASH.get() or {}
    _STASH.reset(token)
    return stash


def keep(name: str, build) -> None:
    """While a card listens, stores build() under `name`. `build` is a callable so that nothing is computed with the flag
    off. A picture must never change or break the answer: an error here leaves the picture out."""
    stash = _STASH.get()
    if stash is None:
        return
    try:
        stash[name] = build()
    except Exception:                                                # noqa: BLE001
        stash.pop(name, None)


def extras(tool: str, answer: dict, stash: dict) -> dict:
    """What the card gets in structuredContent besides the answer: {map?, ontology?, products?}. Only for an answer
    without an error, and only what the tool computed (stash) or answered."""
    if not isinstance(answer, dict) or answer.get("error") or answer.get("choose_schema"):
        return {}
    out = {}
    if tool == "review_plan":
        m = map_from_review(answer)
        if m:
            out["map"] = m
    elif tool in ("plan_backend", "validate_plan") and stash.get("map"):
        out["map"] = stash["map"]
    elif tool in ("ontology_draft", "create_ontology") and stash.get("ontology"):
        if tool == "create_ontology" and (isinstance(answer.get("started"), dict) or (
                answer.get("dry_run") is False and (answer.get("result") or {}).get("status") != "Succeeded")):
            return {}                      # n227: also after a Create that succeeded; not while Fabric still works, nor on a failure
        out["ontology"] = stash["ontology"]
    elif tool == "domain_draft" and stash.get("map"):
        p = products_from(answer, stash["map"])
        if p:
            out["map"], out["products"] = stash["map"], p
    if "map" in out and "products" not in out and (small := mini_map(out["map"])):      # WB13 (#71)
        out["map_mini"] = small
    if "ontology" in out and (small := mini_ontology(out["ontology"])):
        out["ontology_mini"] = small
    return out


# ------------------------------------------------------------------ WB13 (#71): the small map ------------------------
# The founder's phone test of 19 November 2026: the ontology card's map with 18 entity types and 24 numbered relationships was
# a dense wall of lines at 390 px. A picture with more than MINI tables is drawn small first: the MINI tables with the
# most links (then by name), and only the links between them (eight fit two columns at 390 px); "Show the map" opens the whole picture. The full data stays
# under `map` and `ontology`; the small one is `map_mini` and `ontology_mini`, with what it leaves out said in words.
MINI = 8


def _top(names: list[str], links: list[tuple[str, str]], n: int = MINI) -> list[str]:
    degree = {x: 0 for x in names}
    for a, b in links:
        for t in (a, b):
            if t in degree:
                degree[t] += 1
    return sorted(names, key=lambda t: (-degree[t], t.lower()))[:n]


def mini_map(m: dict | None, n: int = MINI) -> dict | None:
    """The small map of a map dict (map_from_plan or map_from_review), or None when the map is small enough."""
    if not isinstance(m, dict) or len(m.get("tables") or []) <= n:
        return None
    from .start_flow import rule_words
    rels = [r for r in m.get("relationships") or [] if isinstance(r, dict)]
    top = set(_top([t["name"] for t in m["tables"]], [(r["source"], r["target"]) for r in rels], n))
    keep = [r for r in rels if r["source"] in top and r["target"] in top]
    out = {**m, "tables": [t for t in m["tables"] if t["name"] in top], "relationships": keep,
           "mini": {"tables": len(top), "of_tables": len(m["tables"]), "links": len(keep), "of_links": len(rels)},
           "rules": rule_words(r.get("rule") for r in keep)}
    out.pop("left_out", None)
    return out


def mini_ontology(o: dict | None, n: int = MINI) -> dict | None:
    """The small ontology picture: the n entity types with the most relationship types, and the links between them."""
    if not isinstance(o, dict) or len(o.get("entities") or []) <= n:
        return None
    links = [x for x in o.get("links") or [] if isinstance(x, dict)]
    top = set(_top([e["name"] for e in o["entities"]], [(x["source_entity"], x["target_entity"]) for x in links], n))
    keep = [x for x in links if x["source_entity"] in top and x["target_entity"] in top]
    return {**o, "entities": [e for e in o["entities"] if e["name"] in top], "links": keep,
            "mini": {"tables": len(top), "of_tables": len(o["entities"]), "links": len(keep), "of_links": len(links)}}


# ------------------------------------------------------------------ the map ------------------------------------------

def _rel_id(source: str, cols, target: str) -> str:
    """The relationship's id, the review file's form without its "rel:" prefix: source.col+col>target."""
    return f"{source}.{'+'.join(cols)}>{target}"


def _state_of_check(verdict: str | None) -> str:
    """evidence._rel_status in the card's words: passed, warning (holds, but the target key is not unique), failed,
    empty (no row has a value, so nothing was counted)."""
    if not verdict:
        return "not_checked"
    if verdict.startswith("holds"):
        return "warning" if "; but" in verdict else "passed"
    return "empty" if verdict.startswith("no rows with a value") else "failed"


def map_from_plan(plan, checks: dict | None = None) -> dict:
    """The map of a plan (infer.Plan): tables with key columns and rule, relationships with rule and, when validate_plan's
    full result `checks` is given, each relationship's state and counts. A relationship the check did not reach (the
    max_items budget) is not_checked."""
    counted, held = {}, {}
    if checks:
        for k in checks.get("keys") or []:                           # ERCLEAN1: a key that failed marks its table on the map
            held[str(k.get("table", "")).lower()] = k
        for r in checks.get("relationships") or []:
            counted[_rel_id(r["source"], r["columns"], r["target"]).lower()] = r
    keyed = {k.lower(): v for k, v in plan.keys.items()}
    tables = []
    for t in list(plan.schema)[:MAX_TABLES]:
        cols, rule = keyed.get(t.name.lower(), ([], None))
        entry = {"name": t.name, "key": list(cols), "key_rule": rule or "K3", "columns": len(t.columns)}
        verdict = str((held.get(t.name.lower()) or {}).get("verdict") or "")
        if cols and verdict and not verdict.startswith("empty table"):       # evidence._key_status in the card's words
            entry["key_check"] = "passed" if verdict.startswith("unique") else "failed"
        tables.append(entry)
    names = {t["name"].lower() for t in tables}
    rels = []
    for r in plan.relationships:
        if r.source.lower() not in names or r.target.lower() not in names or len(rels) >= MAX_LINKS:
            continue
        rid = _rel_id(r.source, r.source_cols, r.target)
        entry = {"id": rid, "source": r.source, "source_cols": list(r.source_cols), "target": r.target,
                 "target_cols": list(r.target_cols), "rule": r.rule}
        if checks is not None:
            c = counted.get(rid.lower())
            entry["state"] = _state_of_check(c.get("verdict")) if c else "not_checked"
            if c:
                entry["orphans"], entry["rows_with_value"] = c.get("orphans"), c.get("rows_with_value")
        rels.append(entry)
    for x in getattr(plan, "proposed", None) or []:                # n172: a candidate R5 could not count: grey, "not counted"
        if not x.get("not_counted") or x["source"].lower() not in names or x["target"].lower() not in names or len(rels) >= MAX_LINKS:
            continue
        rels.append({"id": _rel_id(x["source"], x["source_cols"], x["target"]), "source": x["source"],
                     "source_cols": list(x["source_cols"]), "target": x["target"], "target_cols": list(x["target_cols"]),
                     "rule": x.get("rule") or "R5", "state": "not_counted", "proposed": True, "why_not_counted": x["not_counted"]})
    out = {"tables": tables, "relationships": rels, "checked": checks is not None}
    if len(plan.schema) > MAX_TABLES or sum(1 for r in rels if not r.get("proposed")) < len(plan.relationships):
        out["left_out"] = (f"The picture shows {len(tables)} of {len(plan.schema)} tables and {sum(1 for r in rels if not r.get('proposed'))} of "
                           f"{len(plan.relationships)} relationships; the answer has them all.")
    return out


def map_from_review(answer: dict) -> dict | None:
    """review_plan's map, from its own answer: review.snapshot (tables, keys, relationships) and review.items (the
    review status a person gave and the check status)."""
    rv = answer.get("review")
    snap = rv.get("snapshot") if isinstance(rv, dict) else None
    if not isinstance(snap, dict) or not isinstance(snap.get("tables"), dict):
        return None
    items = {it.get("id"): it for it in rv.get("items") or [] if isinstance(it, dict)}
    tables = []
    for name, t in list(snap["tables"].items())[:MAX_TABLES]:
        t = t if isinstance(t, dict) else {}
        key = list(t.get("key") or [])
        entry = {"name": name, "key": key, "key_rule": t.get("key_rule") or "K3", "columns": len(t.get("columns") or {})}
        it = items.get(f"key:{name}")
        if it:
            entry["review"] = it.get("review")
            check = it.get("check") if isinstance(it.get("check"), dict) else {}
            if key and check.get("status") in ("passed", "failed", "stale"):
                entry["key_check"] = check["status"]
        tables.append(entry)
    names = {t["name"].lower() for t in tables}
    rels = []
    for r in snap.get("relationships") or []:
        if not isinstance(r, dict) or str(r.get("source", "")).lower() not in names or str(r.get("target", "")).lower() not in names:
            continue
        if len(rels) >= MAX_LINKS:
            break
        rid = _rel_id(r["source"], r.get("columns") or [], r["target"])
        it = items.get("rel:" + rid) or {}
        c = it.get("check") if isinstance(it.get("check"), dict) else {}
        status, res = c.get("status"), c.get("result") if isinstance(c.get("result"), dict) else {}
        state = {"passed": "passed", "failed": "failed", "stale": "stale"}.get(status, "not_checked")
        entry = {"id": rid, "source": r["source"], "source_cols": list(r.get("columns") or []), "target": r["target"],
                 "target_cols": list(r.get("target_columns") or []), "rule": r.get("rule"), "state": state,
                 "review": it.get("review") or "proposed"}
        if state != "not_checked":
            entry["orphans"], entry["rows_with_value"] = res.get("orphans"), res.get("rows_with_value")
        rels.append(entry)
    return {"tables": tables, "relationships": rels, "checked": True, "reviewed": True}


# ------------------------------------------------------------------ the ontology proposal ----------------------------

def ontology_from(bindings: list[dict], summary: dict) -> dict:
    """The ontology picture's data from ontology.bindings() and ontology.summary(): each entity type with its table, its
    key or why it has none (the summary's own note for it), and each relationship type; a relationship over two or more
    columns is shown but marked as not in the ontology's relationship types (the summary says why)."""
    notes = [n for n in (summary or {}).get("notes") or [] if isinstance(n, str)]
    by_entity = {b["entity_type"]: b for b in bindings}
    entities, links = [], []
    for b in bindings:
        table = b["table"].split(".", 1)[-1]
        why = next((n for n in notes if n.startswith(b["entity_type"] + ":")), None)
        entities.append({"name": b["entity_type"], "table": table, "key": b.get("key"), "key_columns": list(b.get("key_columns") or []),
                         "key_rule": b.get("key_rule"), "why_no_key": why if not b.get("key") else None})
        for r in b.get("relationships") or []:
            target = by_entity.get(r.get("to"))
            if not target:
                continue
            single = len(r.get("from_columns") or []) == 1 and len(r.get("to_columns") or []) == 1
            links.append({"name": r.get("name"), "source": table, "target": target["table"].split(".", 1)[-1],
                          "source_entity": b["entity_type"], "target_entity": r["to"],
                          "source_cols": list(r.get("from_columns") or []), "target_cols": list(r.get("to_columns") or []),
                          "rule": r.get("rule"), "in_ontology": single})
    return {"entities": entities[:MAX_TABLES], "links": links[:MAX_LINKS],
            "entity_types": (summary or {}).get("entity_types"), "with_key": (summary or {}).get("with_key"),
            "relationship_types": (summary or {}).get("relationship_types")}


# ------------------------------------------------------------------ the data products --------------------------------

def products_from(answer: dict, plan_map: dict) -> dict | None:
    """domain_draft's proposal as the data products card: each domain with its tables and the reason for its name, the
    interfaces between them and the tables left out with the tool's reason. Owners: none is chosen (the tool proposes
    none). Only what the answer holds."""
    domains = [d for d in answer.get("domains") or [] if isinstance(d, dict) and d.get("tables")]
    if not domains:
        return None
    return {"products": [{"name": d.get("name"), "slug": d.get("slug") or d.get("name"), "tables": list(d["tables"]),
                          "why": d.get("name_reason"), "owner": None} for d in domains],
            "interfaces": [{k: i.get(k) for k in ("consumer", "provider", "source", "source_cols", "target", "target_cols", "rule")}
                           for i in answer.get("interfaces") or [] if isinstance(i, dict)],
            "unassigned": [{"table": u.get("table"), "reason": u.get("reason")} for u in answer.get("unassigned") or [] if isinstance(u, dict)]}


# ------------------------------------------------------------------ what is drawn ----------------------------------
# What each picture holds: its tables, its links with their words, the list under it, and the three sections. Needs el()
# and readable() of the card (mcp_apps.READ_JS) and renderActions (mcp_apps_build.ACTIONS_JS) for the products' buttons.
DRAW_JS = r"""
  var STATE_WORD = { passed: "passed", failed: "failed", warning: "holds, but the target key is not unique",
                     empty: "no row has a value", stale: "check is stale", not_checked: "not checked",
                     not_counted: "not counted: the counting query could not run" };
  function kgPlural(n, one, many) { return n + " " + (n === 1 ? one : (many || one + "s")); }
  function kgPair(r) {
    var s = (r.source_cols || []).join("+"), t = (r.target_cols || []).join("+");
    return s === t || !t ? s : s + " \u2192 " + t;
  }
  // a failed link without an orphan is one whose target key repeats: the same finding validate_plan calls "holds; but"
  function kgState(r) { return r.state === "failed" && r.orphans != null && !Number(r.orphans) ? "warning" : r.state; }
  function kgRelText(r, plain) {                    // plain: without the rule code (CO1: with the coach it is in the lists)
    var st = kgState(r);
    var t = r.source + "." + (r.source_cols || []).join("+") + " \u2192 " + r.target + "." + (r.target_cols || []).join("+") + (plain ? "" : ", rule " + r.rule);
    if (st) t += ", " + STATE_WORD[st] + (r.orphans != null && st !== "not_checked" && st !== "not_counted" ? " (" + kgPlural(Number(r.orphans) || 0, "orphan") + ", " + (r.rows_with_value != null ? r.rows_with_value + " rows with a value" : "") + ")" : "");
    if (r.review && r.review !== "proposed") t += ", " + r.review;
    return t;
  }
  // ERCLEAN1: the words on a line: none on a link that passed or was not checked, else a sign, what it is and the columns
  function kgLabelLines(r) {
    var st = kgState(r), top = [];
    if (st === "failed") top.push("\u2715 " + kgPlural(Number(r.orphans) || 0, "orphan"));
    else if (st === "warning") top.push("! key not unique");
    else if (st === "stale") top.push("! stale");
    else if (st === "not_counted") top.push("not counted");
    if (r.review === "open") top.push((top.length ? "" : "! ") + "open");
    else if (r.review === "rejected") top.push("rejected");
    return top.length ? [top.join(", "), kgPair(r)] : [];
  }
  function kgLinkCls(r) { return (r.state ? "st-" + kgState(r) : "") + (r.review === "rejected" ? " rejected" : (r.review && r.review !== "proposed" ? " rv-" + r.review : "")); }
  // a list item that marks its picture element while it has the focus or the pointer
  function kgItem(list, text, pic, sel, cls) {
    var li = el("li", text, cls); li.tabIndex = 0;
    var on = function (yes) { pic.querySelectorAll(sel).forEach(function (x) { x.classList.toggle("lit", yes); }); };
    li.addEventListener("focus", function () { on(true); }); li.addEventListener("blur", function () { on(false); });
    li.addEventListener("mouseenter", function () { on(true); }); li.addEventListener("mouseleave", function () { on(false); });
    list.appendChild(li);
  }
  // the map of a plan, of its checks or of its review
  function drawMap(box, m) {
    box.textContent = "";
    if (!isObj(m) || !Array.isArray(m.tables) || !m.tables.length) { box.hidden = true; return ""; }
    var rels = (m.relationships || []).filter(isObj), names = m.tables.map(function (t) { return t.name; });
    var keyless = m.tables.filter(function (t) { return !(t.key || []).length; }).map(function (t) { return t.name; });
    var counts = { passed: 0, failed: 0, not_checked: 0 }, drawn = {};
    rels.forEach(function (r) {
      var st = kgState(r) === "empty" ? "not_checked" : kgState(r);
      if (st) counts[st] = (counts[st] || 0) + 1;
      drawn[r.review === "rejected" ? "rejected" : r.review === "open" && (st === "passed" || st === "not_checked") ? "open" : st] = 1;
    });
    var bad = m.tables.filter(function (t) { return t.key_check === "failed"; }).map(function (t) { return t.name; });
    var desc = "Map of " + kgPlural(m.tables.length, "table") + " and " + kgPlural(rels.length, "relationship") +
               (m.checked ? ": " + counts.passed + " passed, " + counts.failed + " failed, " + counts.not_checked + " not checked" : "") +
               (counts.warning ? "; " + counts.warning + " " + STATE_WORD.warning : "") + (counts.stale ? "; " + counts.stale + " stale" : "") +
               (counts.not_counted ? "; " + counts.not_counted + " not counted" : "") +
               (bad.length ? "; key failed: " + bad.join(", ") : "") + (keyless.length ? "; no key: " + keyless.join(", ") : "") + ".";
    box.appendChild(el("h2", "Map of the tables and links", "muted")); box.hidden = false;
    var pic = kgDraw(box, { desc: desc, kind: "kg-map", nodes: m.tables.map(function (t) {
      var k = (t.key || []).join(" + "), failed = !!k && t.key_check === "failed", stale = !!k && t.key_check === "stale", open = t.review === "open";
      return { t: t.name, label: t.name, key: !!k, sub: (k || "no key") + (failed ? " failed" : stale ? " stale" : "") + (open ? ", open" : ""),
               mark: failed ? "\u2715" : stale || open ? "!" : "", cls: failed ? "bad" : stale || open ? "ask" : t.review === "rejected" ? "rejected" : "" };
    }), edges: rels.map(function (r) { return { id: r.id, s: r.source, t: r.target, cls: kgLinkCls(r), lines: kgLabelLines(r), say: kgRelText(r, document.documentElement.getAttribute("data-coach") === "1") }; }) });
    // the legend: only the states that are drawn, each with the line's own class
    var legend = el("p", null, "muted kg-legend");
    [["passed", "passed"], ["failed", "\u2715 failed (orphans)"], ["warning", "! holds, but the target key is not unique"], ["stale", "! check is stale"],
     ["open", "! open: you decide"], ["not_checked", "not checked"], ["not_counted", "not counted"], ["rejected", "rejected"]].forEach(function (x) {
      if (!drawn[x[0]]) return;
      var s = el("span", null, "lg " + (x[0] === "rejected" ? "rejected" : x[0] === "open" ? "rv-open" : "st-" + x[0])), v = kgSv("svg", { viewBox: "0 0 20 6", "aria-hidden": "true" }, null, s);
      kgSv("path", { d: "M0 3H20" }, null, v); s.appendChild(document.createTextNode(x[1])); legend.appendChild(s);
    });
    if (rels.length) legend.appendChild(el("span", "Point at a line, or tap it, to see its columns."));
    box.appendChild(legend);
    var list = el("ul", null, "kg-list"); list.setAttribute("aria-label", "The map as a list");
    m.tables.forEach(function (t) {
      kgItem(list, t.name + ": " + ((t.key || []).length ? "key " + t.key.join(" + ") + " (" + t.key_rule + ")" : "no key (" + (t.key_rule || "K3") + "), query only") + (t.key_check === "failed" ? ", failed: it repeats or is empty" : t.key_check === "stale" ? ", check is stale" : "") +
             (t.review && t.review !== "proposed" ? ", " + t.review : ""), pic, '[data-table="' + kgCss(t.name) + '"]', "");
    });
    rels.forEach(function (r) { kgItem(list, kgRelText(r), pic, '[data-id="' + kgCss(r.id) + '"]', kgState(r) === "failed" ? "warn" : ""); });
    var more = el("details", null, "kg-more"); more.appendChild(el("summary", "The map as a list"));
    more.appendChild(list); box.appendChild(more);
    if (readable(m.left_out)) box.appendChild(el("p", m.left_out, "muted"));
    box.hidden = false;
    return desc;
  }
  // the ontology proposal (a draft or a dry run)
  function drawOntology(box, o) {
    box.textContent = "";
    if (!isObj(o) || !Array.isArray(o.entities) || !o.entities.length) { box.hidden = true; return ""; }
    var links = (o.links || []).filter(isObj), without = o.entities.filter(function (x) { return !x.key; });
    var desc = "The ontology proposal: " + kgPlural(o.entities.length, "entity type") + ", " + (o.entities.length - without.length) + " with a key" +
               (without.length ? ", " + without.map(function (x) { return x.name; }).join(" and ") + " without one" : "") + "; " +
               kgPlural(links.filter(function (l) { return l.in_ontology; }).length, "relationship type") + ".";
    box.appendChild(el("h2", "Ontology proposal", "muted")); box.hidden = false;
    var relSay = function (l) {
      return l.source_entity + " " + l.name + " " + l.target_entity + ": " + l.source + "." + l.source_cols.join("+") + " \u2192 " + l.target + "." + l.target_cols.join("+") +
             ", rule " + l.rule + (l.in_ontology ? "" : "; over two or more columns, so not a relationship type");
    };
    var pic = kgDraw(box, { desc: desc, kind: "kg-onto", nodes: o.entities.map(function (x) {
      return { t: x.table, label: x.name, key: !!x.key, sub: x.key ? x.key : ((x.key_columns || []).length > 1 ? "composite: " + x.key_columns.join(" + ") : "no key") };
    }), edges: links.map(function (l) {
      return { id: l.source_entity + ">" + l.name, s: l.source, t: l.target, cls: l.in_ontology ? "" : "off", lines: l.in_ontology ? [] : ["not a type", kgPair(l)], say: relSay(l) };
    }) });
    var why = el("ul", null, "kg-why");
    without.forEach(function (x) { if (readable(x.why_no_key)) why.appendChild(el("li", x.why_no_key)); });
    if (why.children.length) { box.appendChild(el("p", "Why " + (without.length === 1 ? "one entity type has" : without.length + " entity types have") + " no key:", "muted")); box.appendChild(why); }
    var list = el("ul", null, "kg-list"); list.setAttribute("aria-label", "The ontology as a list");
    o.entities.forEach(function (x) {
      kgItem(list, x.name + " (table " + x.table + "): " + (x.key ? "key " + x.key + " (" + x.key_rule + ")" : "no key"), pic, '[data-table="' + kgCss(x.table) + '"]', x.key ? "" : "warn");
    });
    links.forEach(function (l) {
      kgItem(list, relSay(l), pic, '[data-id="' + kgCss(l.source_entity + ">" + l.name) + '"]', "");
    });
    var more = el("details", null, "kg-more"); more.appendChild(el("summary", "The ontology as a list"));
    more.appendChild(list); box.appendChild(more);
    box.hidden = false;
    return desc;
  }
  // the data products. Each product is a card with its tables, the owner nobody has chosen yet and the
  // Builder's dry-run buttons for its tables (the answer's actions with that product's slug).
  function drawProducts(box, d, m, answer, callArgs) {
    box.textContent = "";
    if (!isObj(d) || !Array.isArray(d.products) || !d.products.length || !isObj(m)) { box.hidden = true; return ""; }
    var rels = (m.relationships || []).filter(isObj), names = (m.tables || []).map(function (t) { return t.name; });
    var ifaces = (d.interfaces || []).filter(isObj), out = (d.unassigned || []).filter(isObj);
    var isIface = function (r) { return ifaces.some(function (i) { return i.source === r.source && i.target === r.target && (i.source_cols || []).join("+") === (r.source_cols || []).join("+"); }); };
    var desc = "The data products: " + d.products.map(function (p) { return p.name + " around " + p.tables.join(", "); }).join("; ") +
               (ifaces.length ? "; " + kgPlural(ifaces.length, "interface") + " between them" : "") +
               (out.length ? "; outside them: " + out.map(function (u) { return u.table; }).join(", ") : "") + ".";
    var of = {}; d.products.forEach(function (p) { p.tables.forEach(function (t) { of[t] = p.name; }); });
    box.appendChild(el("h2", "Data products", "muted")); box.hidden = false;
    var pic = kgDraw(box, { desc: desc, kind: "kg-products", groups: d.products.map(function (p) { return { name: p.name, tables: p.tables }; }),
      nodes: names.map(function (t) { return { t: t, label: t, sub: of[t] ? "in " + of[t] : "outside every product", cls: of[t] ? "" : "rejected" }; }),
      edges: rels.map(function (r) { var i = isIface(r); return { id: r.id, s: r.source, t: r.target, cls: i ? "iface" : "", lines: i ? ["interface", kgPair(r)] : [], say: (i ? "Interface: " : "") + kgRelText(r) }; }) });
    var cards = el("div", null, "kg-products-cards");
    d.products.forEach(function (p) {
      var c = el("section", null, "kg-product"); c.setAttribute("data-product", p.slug);
      c.appendChild(el("h3", p.name));
      c.appendChild(el("p", kgPlural(p.tables.length, "table") + ": " + p.tables.join(", ")));
      if (readable(p.why)) c.appendChild(el("p", p.why, "muted"));
      c.appendChild(el("p", "Owner: not chosen yet. You choose the owner; your Fabric admin creates the domain.", "muted"));
      var acts = el("div"); renderActions(answer, acts, callArgs, p.slug); c.appendChild(acts);
      cards.appendChild(c);
    });
    box.appendChild(cards);
    if (ifaces.length) {
      var il = el("ul", null, "kg-list"); il.setAttribute("aria-label", "Interfaces between the data products");
      ifaces.forEach(function (i) { kgItem(il, i.consumer + " uses " + i.provider + ": " + i.source + "." + (i.source_cols || []).join("+") + " \u2192 " + i.target + ", rule " + i.rule, pic,
                                           '[data-id="' + kgCss(i.source + "." + (i.source_cols || []).join("+") + ">" + i.target) + '"]', ""); });
      box.appendChild(el("p", "Interfaces:", "muted")); box.appendChild(il);
    }
    out.forEach(function (u) { box.appendChild(el("p", "Outside every product: " + u.table + ": " + u.reason, "muted")); });
    box.hidden = false;
    return desc;
  }
"""

CSS = card_map.CSS + """
.kg-out { color: var(--kg-warn) }
.kg-list { font-size: 13.5px } .kg-list li:focus { outline: 2px solid var(--kg-ink); outline-offset: 2px }
.kg-list li.warn { color: var(--kg-bad) }
.kg-more summary { cursor: pointer; color: var(--kg-muted); font-size: 13.5px }
.kg-products-cards { display: grid; gap: 8px; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)) }
.kg-product { border: 1px solid var(--kg-line); border-radius: var(--kg-radius); padding: 8px 10px; display: grid; gap: 4px; min-width: 0 }
.kg-product h3 { margin: 0; font-size: 15px }
#pictures { display: grid; gap: 8px; min-width: 0 }
#pictures > section { display: grid; gap: 6px; min-width: 0 }
#pictures h2 { margin: 0; font-size: 13.5px; font-weight: 600 }
"""

def card_js() -> str:
    return card_map.lean(card_map.js() + DRAW_JS)


def card_css() -> str:
    return card_map.TOKENS + CSS


SECTION = '<div id="pictures" hidden><section id="pic-map" hidden></section><section id="pic-onto" hidden></section><section id="pic-products" hidden></section></div>'

# drawPictures(answer, callArgs): the three sections from the answer's map, ontology and products; returns what Onto
# says about the picture (the sentence the picture's description gives), or "".
RENDER_JS = r"""
  // WB13 (#71): under a small picture, what it leaves out in words, the rule codes in words, and "Show the map", which
  // draws the whole picture the first time it opens
  function kgFull(box, small, full, draw, word) {
    var m = isObj(small) && isObj(small.mini) ? small.mini : null;
    if (!m || !box) return;
    box.appendChild(el("p", "The " + m.tables + " " + word + " with the most links, of " + m.of_tables + ", and the " +
                    kgPlural(m.links, "link") + " between them, of " + m.of_links + ".", "muted kg-mini"));
    // ERCLEAN1: colour is only on what is wrong, so a small map without it must not read as "nothing is wrong"
    var ask = function (x) { return (isObj(x) && x.relationships || []).filter(function (r) { return kgLabelLines(r).length && r.review !== "rejected"; }).length; };
    var out = ask(full) - ask(small);
    if (out > 0) box.appendChild(el("p", "! " + kgPlural(out, "link") + " that failed or " + (out === 1 ? "needs" : "need") + " a decision " + (out === 1 ? "is" : "are") + " in the whole map below.", "kg-mini kg-out"));
    if (Array.isArray(small.rules) && small.rules.length && document.documentElement.getAttribute("data-coach") !== "1")
      box.appendChild(el("p", small.rules.join(". ") + ".", "muted kg-rules"));
    var det = el("details", null, "kg-full"), inner = el("section");
    det.appendChild(el("summary", "Show the map (all " + m.of_tables + " " + word + ")"));
    det.appendChild(inner);
    det.addEventListener("toggle", function () {
      if (det.open && !inner.childNodes.length) { var x = draw(inner, full); if (x && x.nodeType) inner.appendChild(x); inner.hidden = false; }
    });
    box.appendChild(det);
  }
  function drawPictures(d, callArgs) {
    var wrap = document.getElementById("pictures");
    if (!wrap) return "";
    var said = "";
    wrap.hidden = false;                                                            // drawn at the width it has
    if (isObj(d) && isObj(d.coach)) document.documentElement.setAttribute("data-coach", "1");   // CO1: plain first view
    try {
      var hasProducts = isObj(d) && isObj(d.products);
      // n227: an answer with the card's own words draws its ontology as the static picture (resultView, ontoSvg)
      var ownWords = isObj(d) && isObj(d.kg_card) && readable(d.kg_card.result);
      said = drawOntology(document.getElementById("pic-onto"), isObj(d) && !ownWords ? d.ontology : null) || said;
      said = drawProducts(document.getElementById("pic-products"), hasProducts ? d.products : null, isObj(d) ? d.map : null, d, callArgs) || said;
      var small = isObj(d) && !hasProducts && isObj(d.map_mini);                    // WB13 (#71): small first
      var mapBox = document.getElementById("pic-map");
      var mapSaid = drawMap(mapBox, isObj(d) && !hasProducts ? (small ? d.map_mini : d.map) : null);
      if (small) kgFull(mapBox, d.map_mini, d.map, drawMap, "tables");
      said = mapSaid || said;
    } catch (e) {
      ["pic-map", "pic-onto", "pic-products"].forEach(function (id) { var b = document.getElementById(id); b.textContent = ""; b.hidden = true; });
      said = "";
    }
    wrap.hidden = !["pic-map", "pic-onto", "pic-products"].some(function (id) { return !document.getElementById(id).hidden; });
    return said;
  }
"""


def html_parts() -> dict[str, str]:
    """What a card puts in: its CSS, its section and its script."""
    return {"css": card_css(), "section": SECTION, "js": card_js() + RENDER_JS}
