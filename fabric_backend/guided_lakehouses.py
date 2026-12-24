"""MLAPP1: several lakehouses and several schemas in the guided chat at /app.

Two choices the Model editor already has, now plain in /app too:

- Several schemas of one source (round SM5/MLA, multi_schema.py). The schema step shows the source schemas as tick
  boxes; two to four ticked are read as one plan (`sap+crm`), the same rule as the combined chip
  (server._start_options). Each table keeps its schema in its name, and a link across schemas comes from a person or
  from the match rules and is counted on the rows, as in every plan.
- Several lakehouses (rounds MLB1/MLB2, shortcut_plan.py and workload_api.run_shortcuts_plan/_create). The source step
  shows the workspace's lakehouses as tick boxes. Two or more ticked get the shortcuts' dry run: which schema shortcuts,
  named `<lakehouse>_<schema>`, go into which schema-enabled product lakehouse (the one whose name says product, or a
  new `krusgraph_product`); what is refused and why; and the permission it needs (OneLake.ReadWrite.All; without it the
  dry run still works and Create says consent). Create sends the dry run's confirm code back and makes only what that
  dry run showed, with conflict policy Abort, never a delete; then the chat goes on to the schema step over the
  product lakehouse's schemas.
- The sample shop (sample mode) shows the same choice on invented lakehouses, marked as the sample. It reads no Fabric:
  its dry run is shortcut_plan.plan on invented dicts, and it creates nothing.

Nothing here infers keys or links: the plan over the product's schemas is the start tool's, as for any schema.
"""
from __future__ import annotations

from . import shortcut_plan as SP

MIN_LAKEHOUSES = 2
MIN_SCHEMAS, MAX_SCHEMAS = 2, 4          # SM5: the combined chip's rule, two to four schemas with tables, one plan
ITEM_NAME = "krusgraph"                  # a new product lakehouse is then named krusgraph_product (shortcut_plan)
NAME_MAX = 128

# The words the page shows, each at most 25 words (PRINCIPLES.md). The buttons count what is ticked: {n}.
WORDS = {
    "lakehouses_legend": "Several lakehouses: tick two or more",
    "lakehouses_line": ("Their schemas become schema shortcuts in one lakehouse with schemas, so one plan reads them all. "
                        "Nothing is copied; a dry run comes first."),
    "lakehouses_button": "Dry run the shortcuts for {n} lakehouses",
    "lakehouses_none": "Tick two or more lakehouses",
    "schemas_legend": "Several schemas: tick two to four",
    "schemas_line": ("One plan over the schemas you tick. Links between schemas come from you or from the match rules, "
                     "and each is counted on the rows."),
    "schemas_button": "Check one plan over {n} schemas",
    "schemas_none": "Tick two to four schemas",
    "links": ("Links across lakehouses come from you or from the match rules, and each is counted on the rows before "
              "anything is built."),
    "needs": f"Creating the shortcuts needs the delegated permission {SP.SCOPE} on your sign-in.",
    "consent": (f"Consent needed: your sign-in does not carry {SP.SCOPE}. An administrator adds it to Krusgraph's app and "
                "consents. The dry run needs no such permission."),
    "too_many": f"At most {SP.MAX_SHORTCUTS} shortcuts fit in one lakehouse's Tables. Untick some schemas, then dry run again.",
    "next": "Next: tick the schemas of {product} to read as one plan.",
    "sample": "The sample shop: invented lakehouses, not your Fabric. Nothing is read and nothing is created.",
    "sample_schemas": ("On the sample, Check reads the shop's own invented tables. With your Fabric it reads the schemas "
                       "you tick."),
}

# APSAMPLE1 with MLAPP1: the invented lakehouses of the sample shop. shop_files_lh has no schemas, so the dry run shows a
# refusal with its reason; shop_product_lh is the product lakehouse its name suggests.
SAMPLE_WS = {"id": "sample-ws", "name": "sample shop"}
SAMPLE_LAKEHOUSES = {
    "shop_orders_lh": {"schemas_enabled": True, "schemas": [("sales", 9), ("stock", 4)]},
    "shop_crm_lh": {"schemas_enabled": True, "schemas": [("crm", 6)]},
    "shop_files_lh": {"schemas_enabled": False, "schemas": []},
}
SAMPLE_PRODUCT = "shop_product_lh"


def is_multi(schema: str | None) -> bool:
    from .multi_schema import is_multi as multi
    return multi(schema)


def schema_count_error(schema: str | None) -> str | None:
    """The step endpoint's rule for a combined schema: two to four parts (SM5). None when it holds or is one name."""
    from .multi_schema import parts
    n = len(parts(schema))
    if n > MAX_SCHEMAS:
        return f"One plan reads {MIN_SCHEMAS} to {MAX_SCHEMAS} schemas; {n} were sent. Untick some."
    return None


# ------------------------------------------------------------------ what the source and schema steps add ------------

def _kind(hint: str) -> str:
    return str(hint or "").split(";")[0].split(",")[0].strip().lower()


def source_offer(v: dict) -> None:
    """The source step: the workspace's lakehouses as tick boxes, when there are two or more. A warehouse or a database
    is not offered (schema shortcuts point at lakehouse schemas); a lakehouse without schemas is offered and the dry
    run refuses it with the reason."""
    names = [{"label": ch["label"], "hint": str(ch.get("hint") or "")} for ch in v.get("choices") or []
             if _kind(ch.get("hint", "")) == "lakehouse" and not ch.get("disabled") and ch.get("label")]
    if len(names) < MIN_LAKEHOUSES:
        return
    v["several"] = {"kind": "lakehouses", "legend": WORDS["lakehouses_legend"], "line": WORDS["lakehouses_line"],
                    "button": WORDS["lakehouses_button"], "none": WORDS["lakehouses_none"],
                    "min": MIN_LAKEHOUSES, "max": SP.MAX_SHORTCUTS,
                    "options": names}


def schema_offer(v: dict) -> None:
    """The schema step: the source schemas as tick boxes (after _schema_choices: no system schema, not Krusgraph's own
    output, not an empty one), when there are two or more. Two to four ticked are one plan."""
    opts = [{"label": ch["label"], "hint": str(ch.get("hint") or "")} for ch in v.get("choices") or []
            if "+" not in str(ch.get("label")) and not ch.get("own") and not ch.get("disabled") and ch.get("label")]
    if len(opts) < MIN_SCHEMAS:
        return
    v["several"] = {"kind": "schemas", "legend": WORDS["schemas_legend"], "line": WORDS["schemas_line"],
                    "button": WORDS["schemas_button"], "none": WORDS["schemas_none"],
                    "min": MIN_SCHEMAS, "max": MAX_SCHEMAS, "options": opts}


def plan_words(v: dict) -> None:
    """The combined chip says what it is: "24 tables, one plan over 2 schemas"."""
    from .multi_schema import parts
    for ch in v.get("choices") or []:
        hint = str(ch.get("hint") or "")
        if "+" in str(ch.get("label")) and hint.endswith("one plan"):
            ch["hint"] = f"{hint} over {len(parts(ch['label']))} schemas"


# ------------------------------------------------------------------ the request ------------------------------------

def _names(raw, what: str, cap: int) -> list[str]:
    if not isinstance(raw, list) or not all(isinstance(x, str) for x in raw):
        raise ValueError(f"{what} is a list of names.")
    out: list[str] = []
    for x in raw:
        x = x.strip()[:NAME_MAX]
        if x and x.lower() not in {o.lower() for o in out}:
            out.append(x)
    if len(out) > cap:
        raise ValueError(f"At most {cap} {what}.")
    return out


def picked(data: dict) -> tuple[list[str], dict[str, list[str]] | None]:
    """The ticked lakehouses ({lakehouses: [name, ...]}, two to ten) and, after a change, the ticked schemas per lakehouse
    ({schemas: {lakehouse: [schema, ...]}}; None: each lakehouse's source schemas with tables). ValueError in plain words."""
    lakes = _names(data.get("lakehouses"), "lakehouses", SP.MAX_SHORTCUTS)
    if len(lakes) < MIN_LAKEHOUSES:
        raise ValueError("Tick two or more lakehouses.")
    raw = data.get("schemas")
    if raw is None:
        return lakes, None
    if not isinstance(raw, dict):
        raise ValueError("schemas is {lakehouse: [schema, ...]}.")
    out = {}
    for lake in lakes:
        names = _names(raw.get(lake, []), "schemas", SP.MAX_SHORTCUTS)
        bad = [n for n in names if not SP.NAME.match(n)]
        if bad:
            raise ValueError("A lakehouse schema name holds letters, digits and underscores only.")
        out[lake] = names
    return lakes, out


def _default_schemas(found: dict) -> list[str]:
    """A lakehouse's schemas with tables, ticked to begin with: no system schema (already left out), none that only
    Krusgraph writes (krusgraph, krusgraph_*), and a schema named like a layer (silver, gold, sap_silver) only when the
    lakehouse has no other: then it is the source (several lakehouses often hold one such schema each)."""
    from .workload_api import krusgraph_schema
    full = [x for x in found.get("schemas") or [] if int(x.get("tables") or 0) > 0 and not krusgraph_own(x.get("schema"))]
    plain = [x for x in full if krusgraph_schema(x.get("schema")) is None]
    return [str(x["schema"]) for x in (plain or full)]


def _read(workspace: str, lakes: list[str], chosen: dict | None) -> tuple[str, list[dict], list[dict]]:
    """(workspace id, the request's sources, every lakehouse's schemas for the tick list). GETs only."""
    from . import server as S
    from . import workload_api as W
    headers = S._headers(None)
    ws = S._workspace_id(workspace, headers)
    sources, pick = [], []
    for lake in lakes:
        ref = {"workspace": ws, "source": lake, "source_name": lake}
        found = W._read_lakehouse(ref, headers, {})
        default = _default_schemas(found)
        ticked = default if chosen is None else [n for n in chosen.get(lake, [])]
        for x in found.get("schemas") or []:
            if krusgraph_own(x.get("schema")):
                continue
            pick.append({"lakehouse": lake, "schema": str(x["schema"]), "tables": int(x.get("tables") or 0),
                         "ticked": str(x["schema"]) in ticked})
        sources.append({**ref, "schemas": ticked})
    return ws, sources, pick


def krusgraph_own(name) -> bool:
    """True for a schema only Krusgraph writes (workload_api.krusgraph_schema "written")."""
    from .workload_api import krusgraph_schema
    return krusgraph_schema(name) == "written"


def _request(ws: str, sources: list[dict]) -> dict:
    from . import workload_api as W
    return W.shortcuts_plan_request({"workspace": ws, "sources": sources, "product": None, "item_name": ITEM_NAME})


# ------------------------------------------------------------------ the dry run and Create ---------------------------

def dry_run(tokens, workspace: str, data: dict) -> dict:
    """The shortcuts' dry run for the ticked lakehouses (workload_api.run_shortcuts_plan), as the page draws it."""
    from . import server as S
    from . import workload_api as W
    lakes, chosen = picked(data)
    with S.workload_tokens(tokens):
        ws, sources, pick = _read(workspace, lakes, chosen)
        if sum(len(s["schemas"]) for s in sources) > SP.MAX_SHORTCUTS:
            return _too_many(lakes, pick)
        out = W.run_shortcuts_plan(_request(ws, sources))
    return card(out, lakes, pick)


def create(tokens, workspace: str, data: dict, gate=None) -> dict:
    """Create after the confirm dialog: the dry run again, and the shortcuts only with its confirm code
    (workload_api.run_shortcuts_create: conflict policy Abort, nothing deleted; kind consent without the permission).
    SEC3: `gate` (/app's billing gate) runs there after the confirm code and the dry run's checks, before the first
    write."""
    from . import server as S
    from . import workload_api as W
    lakes, chosen = picked(data)
    code = data.get("confirm")
    if not isinstance(code, str) or not code.startswith("sc-") or len(code) > 40:
        raise ValueError("Send back the confirm value of the dry run, so the shortcuts made are the ones you saw.")
    with S.workload_tokens(tokens):
        ws, sources, pick = _read(workspace, lakes, chosen)
        if sum(len(s["schemas"]) for s in sources) > SP.MAX_SHORTCUTS:
            return _too_many(lakes, pick)
        req = {**_request(ws, sources), "dry_run": False, "confirm": code}
        out = W.run_shortcuts_create(req, before_write=gate)
    return made(out, lakes, pick)


def _too_many(lakes: list[str], pick: list[dict]) -> dict:
    return {"stage": "shortcuts", "lakehouses": lakes, "pick": pick, "shortcuts": [], "refused": [],
            "lines": [WORDS["too_many"]], "needs": WORDS["needs"], "links": WORDS["links"], "ready": False,
            "why": [WORDS["too_many"]], "confirm": None, "product": None, "dry_run": True}


def card(out: dict, lakes: list[str], pick: list[dict], sample: bool = False) -> dict:
    """What the page shows of shortcut_plan.plan's answer: the product, each shortcut with its name and state, what is
    refused and why, the permission and, when it is missing, consent; Create only when the dry run can go ahead."""
    if out.get("error"):
        return {k: str(out[k])[:400] for k in ("error", "kind", "hint") if out.get(k)}
    p = out.get("product") or {}
    lines = [x for x in out.get("lines") or [] if isinstance(x, dict)]
    missing = any(x.get("kind") == "scope" for x in lines)
    v = {"stage": "shortcuts", "lakehouses": lakes, "pick": pick, "dry_run": True,
         "product": {"name": str(p.get("name") or ""), "new": bool(p.get("create")), "suggested": bool(p.get("suggested")),
                     **({"refused": str(p.get("refused") or p.get("error"))} if p.get("refused") or p.get("error") else {})},
         "shortcuts": [{"name": str(e.get("name") or ""), "lakehouse": str(e["source"].get("lakehouse") or ""),
                        "schema": str(e["source"].get("schema") or ""), "tables": e["source"].get("tables"),
                        "state": e.get("state"), **({"clash": str(e["clash"])} if e.get("clash") else {})}
                       for e in out.get("shortcuts") or [] if isinstance(e, dict) and isinstance(e.get("source"), dict)],
         "refused": [{"lakehouse": str(r.get("lakehouse") or ""), "reason": str(r.get("reason") or "")}
                     for r in out.get("refused") or [] if isinstance(r, dict)],
         "lines": [str(x.get("text") or "") for x in lines if x.get("kind") not in ("scope",)],
         "needs": WORDS["needs"], "links": WORDS["links"],
         "ready": bool((out.get("create") or {}).get("ready")) and not sample,
         "why": [str(x) for x in (out.get("create") or {}).get("why") or []],
         "confirm": None if sample else out.get("confirm"), "schema": str(out.get("schema") or "")}
    if missing:
        v["consent"] = WORDS["consent"]
    if sample:
        v["mode"] = "sample"
        v["sample_line"] = WORDS["sample"]
    return v


def made(out: dict, lakes: list[str], pick: list[dict]) -> dict:
    """Create's answer: what was made (or why not, with consent when the permission is missing), and the next step,
    the schema step over the product lakehouse's schemas."""
    if out.get("kind") == "consent":
        v = card(out.get("dry") or {}, lakes, pick) if isinstance(out.get("dry"), dict) else {"stage": "shortcuts"}
        return {**v, "error": str(out.get("error") or "")[:400], "kind": "consent", "consent": WORDS["consent"],
                "ready": False, "confirm": None}
    if out.get("error") and not out.get("created"):
        got = {k: str(out[k])[:400] for k in ("error", "kind", "hint") if out.get(k)}
        if isinstance(out.get("dry"), dict):
            got["dry"] = card(out["dry"], lakes, pick)
        return got
    p = out.get("product") or {}
    v = {"stage": "shortcuts_made", "product": str(p.get("name") or ""), "made_product": bool(p.get("made")),
         "created": [str(x.get("name") or "") for x in out.get("created") or [] if isinstance(x, dict)],
         "lines": [str(x.get("text") or "") for x in out.get("lines") or [] if isinstance(x, dict)],
         "deletes": 0}
    if out.get("error"):                       # a failed shortcut: those made before it stay, said in plain words
        v.update(error=str(out["error"])[:400], kind=str(out.get("kind") or "fabric"))
        return v
    v["next"] = WORDS["next"].format(product=v["product"])
    v["links"] = WORDS["links"]
    return v


# ------------------------------------------------------------------ the sample shop ---------------------------------

def sample_offer() -> dict:
    """The sample's source step: the invented lakehouses as tick boxes, marked as the sample."""
    return {"stage": "several", "mode": "sample", "sample_line": WORDS["sample"], "who": "onto",
            "say": "Which lakehouses of the sample shop shall one plan read?", "chosen": {},
            "several": {"kind": "lakehouses", "legend": WORDS["lakehouses_legend"], "line": WORDS["lakehouses_line"],
                        "button": WORDS["lakehouses_button"], "none": WORDS["lakehouses_none"],
                        "min": MIN_LAKEHOUSES, "max": SP.MAX_SHORTCUTS,
                        "options": [{"label": n, "hint": "lakehouse" + ("" if x["schemas_enabled"] else ", no schemas")}
                                    for n, x in SAMPLE_LAKEHOUSES.items()]}}


def _sample_sources(lakes: list[str], chosen: dict | None) -> tuple[list[dict], list[dict]]:
    sources, pick = [], []
    for i, lake in enumerate(lakes):
        x = SAMPLE_LAKEHOUSES[lake]
        default = [n for n, t in x["schemas"] if t]
        ticked = default if chosen is None else list(chosen.get(lake, []))
        for n, t in x["schemas"]:
            pick.append({"lakehouse": lake, "schema": n, "tables": t, "ticked": n in ticked})
        sources.append({"workspace_id": SAMPLE_WS["id"], "workspace_name": SAMPLE_WS["name"], "item_id": f"sample-{i}",
                        "name": lake, "type": "Lakehouse", "schemas_enabled": x["schemas_enabled"],
                        "schemas": [{"schema": n, "tables": t} for n, t in x["schemas"]], "chosen": ticked})
    return sources, pick


def sample_dry_run(data: dict) -> dict:
    """The sample's dry run: shortcut_plan.plan on the invented lakehouses, into the invented product lakehouse. It
    reads no Fabric and offers no Create."""
    lakes, chosen = picked(data)
    unknown = [x for x in lakes if x not in SAMPLE_LAKEHOUSES]
    if unknown:
        raise ValueError("The sample shop has no such lakehouse: " + ", ".join(unknown[:3]) + ".")
    sources, pick = _sample_sources(lakes, chosen)
    if sum(len(s["chosen"]) for s in sources) > SP.MAX_SHORTCUTS:
        return {**_too_many(lakes, pick), "mode": "sample", "sample_line": WORDS["sample"]}
    product = {"workspace_id": SAMPLE_WS["id"], "workspace_name": SAMPLE_WS["name"], "item_id": "sample-product",
               "name": SAMPLE_PRODUCT, "type": "Lakehouse", "schemas_enabled": True, "shortcuts": [], "schemas": [],
               "suggested": True}
    out = SP.plan(sources, product, ITEM_NAME, None)
    v = card(out, lakes, pick, sample=True)
    names = [e["name"] for e in v["shortcuts"] if not e.get("clash")]
    if len(names) >= MIN_SCHEMAS:              # what the schema step would offer over the product, on invented names
        v["then"] = {"product": SAMPLE_PRODUCT, "line": WORDS["sample_schemas"],
                     "several": {"kind": "schemas", "legend": WORDS["schemas_legend"], "line": WORDS["schemas_line"],
                                 "button": WORDS["schemas_button"], "none": WORDS["schemas_none"],
                                 "min": MIN_SCHEMAS, "max": MAX_SCHEMAS,
                                 "options": [{"label": e["name"], "hint": f"{e['tables']} tables"} for e in v["shortcuts"]
                                             if not e.get("clash")]}}
    return v
