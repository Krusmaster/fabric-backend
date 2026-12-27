"""MLB1 and MLB2 (docs/SMOOTH/MULTI-SOURCE-WORKLOAD.md, round MLB; the founder's decisions of 1 and 10 December 2026):
several lakehouses in one Model item.

The sources become schemas of one schema-enabled *product lakehouse* through schema shortcuts; after that the plan is
round MLA's over the product's schemas. `plan` answers what Create would do and creates nothing (MLB1);
`workload_api.run_shortcuts_create` creates the shortcuts with the dry run's confirm code (MLB2), with `create_body`,
`create_url` and `confirm_code` from here.

The rules, each from Microsoft Learn (the plan page cites the pages and their dates):

- Only a schema-enabled source lakehouse is offered. Learn documents a schema shortcut from a schema-enabled lakehouse;
  a shortcut to a lakehouse without schemas is not documented, so such a source is refused with that reason.
- The product lakehouse must be schema-enabled ("schema shortcuts can only be created in schema-enabled lakehouses")
  and a lakehouse without schemas cannot be converted, so one without is refused; with none chosen or suggested the
  dry run says Create would make a new one, `<item>_product`, with `enableSchemas: true`.
- One shortcut per ticked source schema, in the product's `Tables`, to `Tables/<schema>` of the source.
- Its name is the stable rule `<lakehouse>_<schema>` (MLA's `flat`: the name depends only on the two, so it does not
  change when a source is added). Letters, digits and `_` only, so never `+` or `%`. Two that would share a name (case
  aside), or a name the product already uses for something else, is a clash: named, never renamed or overwritten.
- A shortcut already in the product with the same target is reused under its own name; nothing is made twice.
- "A single OneLake path supports up to 10 shortcuts": at most 10 in the product's `Tables`, those there included.
- Create sends conflict policy `Abort` and needs the delegated permission `OneLake.ReadWrite.All` (an administrator
  adds it to the workload app; without it Create answers kind consent and the dry run still works); nothing is deleted; Fabric may take up to a minute to show new shortcuts; Direct Lake on
  SQL reads them as the model's owner.

`plan` is pure (tests call it with dicts); `workload_api.run_shortcuts_plan` reads Fabric with GETs only and calls it.
"""
from __future__ import annotations

import hashlib
import json
import re

MAX_SHORTCUTS = 10                                  # Learn: "A single OneLake path supports up to 10 shortcuts"
SCOPE = "OneLake.ReadWrite.All"                     # Learn, OneLake Shortcuts - Create Shortcut: the delegated scope
CONFLICT_POLICY = "Abort"                           # never CreateOrOverwrite, OverwriteOnly or GenerateUniqueName
PATH = "Tables"
NAME = re.compile(r"^[A-Za-z0-9_]{1,128}\Z")         # a lakehouse schema name (Learn); so never "+" or "%"
_LAKEHOUSE = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,122}\Z")

# The editor shows these lines as they are; each at most 25 words (PRINCIPLES.md).
LINES = {
    "dry_run": "Dry run: nothing is created or changed in Fabric. Create the shortcuts makes them, only after you confirm.",
    "scope": f"Creating them needs the delegated permission {SCOPE}, which your sign-in does not carry; an administrator adds it.",
    "policy": f"Conflict policy {CONFLICT_POLICY}: a name already taken stops that shortcut. Nothing is overwritten and nothing is deleted.",
    "wait": "New shortcuts can take up to a minute to appear in Fabric before Krusgraph can read them.",
    "identity": "A Direct Lake semantic model reads the shortcuts as the model's owner, not as each person viewing it.",
    "no_plan": "Keys and links are found once the shortcuts exist: then one connection reads every schema. Lakehouses apart cannot share one plan.",
    "new_name_taken": "An item of that name is already in the workspace and is not a lakehouse with schemas. Choose a lakehouse instead.",
    "source_flat": "No schemas: Fabric documents no schema shortcut from a lakehouse without schemas. Choose one with schemas.",
    "product_flat": "Fabric cannot add schemas to this lakehouse. Choose another or a new one.",
    "not_lakehouse": "Only a lakehouse can be added: schema shortcuts point at lakehouse schemas.",
    "no_schema": "No schema ticked: tick the schemas to combine.",
    "too_many": f"At most {MAX_SHORTCUTS} shortcuts fit in one lakehouse's Tables; untick some schemas.",
}


def name_of(lakehouse: str, schema: str) -> str:
    """The shortcut's name in the product: `<lakehouse>_<schema>`, "sap_lh_sap_silver"."""
    return f"{lakehouse}_{schema}"


def new_product_name(item_name: str | None) -> str:
    """`<item>_product` in the characters a lakehouse name allows, starting with a letter: "Model_1_product"."""
    base = re.sub(r"_+", "_", re.sub(r"[^A-Za-z0-9_]", "_", str(item_name or "").strip())).strip("_") or "krusgraph"
    if not base[0].isalpha():
        base = "lh_" + base
    return f"{base[:114]}_product"


def create_url(fabric: str, workspace_id: str, item_id: str) -> str:
    """OneLake Shortcuts - Create Shortcut, always with conflict policy Abort (never overwrite, never a new name)."""
    return f"{fabric}/v1/workspaces/{workspace_id}/items/{item_id}/shortcuts?shortcutConflictPolicy={CONFLICT_POLICY}"


def create_body(entry: dict) -> dict:
    """The body of one shortcut's POST: {path, name, target: {oneLake: {workspaceId, itemId, path}}}, nothing else."""
    t = entry["target"]["oneLake"]
    return {"path": PATH, "name": entry["name"],
            "target": {"oneLake": {"workspaceId": t["workspaceId"], "itemId": t["itemId"], "path": t["path"]}}}


def confirm_code(answer: dict) -> str:
    """MLB2: what the dry run hands the editor and Create must send back: the shortcuts are made only for the product and
    the bodies that dry run showed."""
    p = answer.get("product") or {}
    raw = json.dumps([str(p.get("workspace_id") or "").lower(), str(p.get("item_id") or "").lower(), p.get("name"),
                      bool(p.get("create")), [create_body(e) for e in answer.get("shortcuts") or [] if e.get("state") == "create"],
                      answer.get("schema")], sort_keys=True)
    return "sc-" + hashlib.sha256(raw.encode()).hexdigest()[:16]


def _target(ws: str, item: str, schema: str) -> dict:
    return {"oneLake": {"workspaceId": ws, "itemId": item, "path": f"{PATH}/{schema}"}}


def _same_target(a: dict | None, b: dict) -> bool:
    a = (a or {}).get("oneLake") or {}
    b = b["oneLake"]
    return (str(a.get("workspaceId", "")).lower() == b["workspaceId"].lower()
            and str(a.get("itemId", "")).lower() == b["itemId"].lower()
            and str(a.get("path", "")).strip("/").lower() == b["path"].lower())


def _where(src: dict) -> str:
    ws = src.get("workspace_name") or src.get("workspace_id")
    return f"{ws} / {src['name']}"


def plan(sources: list[dict], product: dict | None, item_name: str | None = None, scopes: set[str] | None = None) -> dict:
    """What Create would do to gather `sources` into `product`, as data and as the editor's lines.

    sources: [{workspace_id, workspace_name?, item_id, name, type?, schemas_enabled, schemas: [{schema, tables}],
    chosen: [schema, ...], error?}]. product: {workspace_id, workspace_name?, item_id, name, schemas_enabled,
    shortcuts: [{path, name, target}], schemas: [name], suggested?} or None for a new one (`item_name` names it)."""
    refused: list[dict] = []
    proposed: list[dict] = []
    if product is None:
        product = {"name": new_product_name(item_name), "item_id": None, "create": True, "schemas_enabled": True,
                   "shortcuts": [], "schemas": []}
    p_ok = bool(product.get("create")) or (product.get("type", "Lakehouse") == "Lakehouse" and product.get("schemas_enabled") is True)
    if not p_ok and not product.get("error"):
        product = {**product, "refused": LINES["product_flat"] if product.get("type", "Lakehouse") == "Lakehouse" else LINES["not_lakehouse"]}
    existing = [s for s in product.get("shortcuts") or [] if str(s.get("path", PATH)).strip("/").lower() == PATH.lower()]
    taken = {str(s.get("name", "")).lower(): s for s in existing}
    own = {str(n).lower() for n in product.get("schemas") or []} - set(taken)
    for src in sources:
        why = (src.get("error") or (LINES["not_lakehouse"] if src.get("type", "Lakehouse") != "Lakehouse" else None)
               or (LINES["source_flat"] if src.get("schemas_enabled") is not True else None)
               or (LINES["no_schema"] if not src.get("chosen") else None))
        if why:
            refused.append({"workspace_id": src.get("workspace_id"), "item_id": src.get("item_id"), "lakehouse": src.get("name"),
                            "reason": why})
            continue
        tables = {str(s["schema"]).lower(): int(s.get("tables") or 0) for s in src.get("schemas") or []}
        for schema in src["chosen"]:
            target = _target(src["workspace_id"], src["item_id"], schema)
            entry = {"source": {"workspace_id": src["workspace_id"], "workspace": src.get("workspace_name") or src["workspace_id"],
                                "lakehouse": src["name"], "item_id": src["item_id"], "schema": schema,
                                "tables": tables.get(schema.lower())},
                     "path": PATH, "target": target}
            if product.get("item_id") and str(product["item_id"]).lower() == str(src["item_id"]).lower():
                proposed.append({**entry, "name": schema, "state": "in_place"})        # already a schema of the product
                continue
            same = next((s for s in existing if _same_target(s.get("target"), target)), None)
            if same is not None:
                proposed.append({**entry, "name": same.get("name"), "state": "reused"})
                continue
            proposed.append({**entry, "name": name_of(src["name"], schema), "state": "create"})
    clashes: list[dict] = []
    seen: dict[str, dict] = {}
    for e in proposed:
        if e["state"] != "create":
            continue
        low = e["name"].lower()
        if not NAME.match(e["name"]):
            e["clash"] = f"{e['name']} is not a schema name Fabric allows (letters, digits and _, at most 128)."
        elif low in seen:
            e["clash"] = f"{seen[low]['source']['lakehouse']}.{seen[low]['source']['schema']} has the same name {e['name']}."
            seen[low].setdefault("clash", f"{e['source']['lakehouse']}.{e['source']['schema']} has the same name {e['name']}.")
        elif low in taken:
            e["clash"] = f"{product['name']} already has a shortcut named {taken[low].get('name')} that points elsewhere."
        elif low in own:
            e["clash"] = f"{product['name']} already has a schema named {e['name']}."
        seen.setdefault(low, e)
    for e in proposed:
        if e.get("clash"):
            clashes.append({"name": e["name"], "why": e["clash"]})
    new = [e for e in proposed if e["state"] == "create"]
    too_many = len(existing) + len(new) > MAX_SHORTCUTS
    granted = scopes is not None and SCOPE in scopes
    missing = scopes is not None and SCOPE not in scopes            # None: unknown; Fabric's own answer decides
    off = []
    if missing:
        off.append(f"Your sign-in lacks {SCOPE}.")
    if clashes:
        off.append("A name clashes.")
    if too_many:
        off.append(LINES["too_many"])
    if product.get("refused") or product.get("error"):
        off.append(product.get("refused") or product.get("error"))
    if refused:
        off.append("A lakehouse cannot be added; remove it or untick it.")
    if not [e for e in proposed if not e.get("clash")]:
        off.append(LINES["no_schema"])
    answer = {
        "shortcuts": proposed,
        "refused": refused,
        "clashes": clashes,
        "product": {k: product.get(k) for k in ("workspace_id", "workspace_name", "item_id", "name", "create", "suggested",
                                                 "refused", "error") if product.get(k) not in (None, False)},
        "schema": "+".join(e["name"] for e in proposed if not e.get("clash")),
        "scope": {"needs": SCOPE, "granted": granted},
        "conflict_policy": CONFLICT_POLICY,
        "deletes": 0,
        "create": {"ready": not off, "why": off},
        "plan": {"possible": False, "why": LINES["no_plan"]},
        "lines": lines(proposed, refused, product, not missing, too_many),
        "dry_run": True,
    }
    answer["confirm"] = confirm_code(answer) if not off else None    # Create is offered only when it can go ahead
    return answer


def lines(proposed: list[dict], refused: list[dict], product: dict, granted: bool, too_many: bool) -> list[dict]:
    """The dry run in the editor's words, shortcuts first: [{kind, text}]."""
    out: list[dict] = []
    name = product.get("name")
    new = [e for e in proposed if e["state"] == "create"]
    there = [e for e in proposed if e["state"] != "create"]
    if product.get("create"):
        out.append({"kind": "product", "text": f"New lakehouse {name}, with schemas, made on Create."})
    elif product.get("refused") or product.get("error"):
        out.append({"kind": "product", "text": f"{name}: {product.get('refused') or product.get('error')}"})
    head = f"{len(new)} schema shortcut{'s' if len(new) != 1 else ''} in {name}"
    head += f", {len(there)} already there" if there else ""
    out.append({"kind": "count", "text": head + ". Nothing is copied."})
    for e in proposed:
        s = e["source"]
        n = s.get("tables")
        what = {"create": "new", "reused": "already there", "in_place": "already a schema"}[e["state"]]
        text = f"{e['name']} → {s['workspace']} / {s['lakehouse']} / {s['schema']}" + (f" ({n} tables)" if n is not None else "")
        out.append({"kind": "shortcut", "text": f"{text}, {what}." + (f" Clash: {e['clash']}" if e.get("clash") else "")})
    for r in refused:
        out.append({"kind": "refused", "text": f"{r['lakehouse']}: {r['reason']}"})
    if too_many:
        out.append({"kind": "too_many", "text": LINES["too_many"]})
    if not granted:
        out.append({"kind": "scope", "text": LINES["scope"]})
    out += [{"kind": k, "text": LINES[k]} for k in ("policy", "wait", "identity", "no_plan", "dry_run")]
    return out
