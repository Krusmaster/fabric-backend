"""Start Krusgraph (round n219): one guided path through the tools for a customer who has just connected the connector.

Founder, 11 November 2026: customers who connect https://krusgraph.com/mcp in Claude do not know what to type. They say
"start" or "start Krusgraph" (or pick "Start Krusgraph" from the connector's prompts) and are led through the path the
home page shows, step by step: the workspace, the source (a lakehouse, warehouse or mirrored database), the schema
(every schema listed), the map of keys and links with their rules, the check against the rows, the decisions (accept or
reject), the doubled totals, a dry run of what would be built, and creating it only on the user's explicit confirmation.

How it works. `guide()` is the `start` tool's answer, a stepper: where the user is in the path, what was chosen so far,
and the next step as a call of one of the existing tools (tool, arguments, a button label and `say`, the exact sentence a
host that cannot run tools from a card puts in the chat). It calls no other tool and reads no rows (since WB12 the start
tool reads the names to choose from on steps 1-3: workspaces, sources, schemas with table counts): every step is the existing
tool, so the result is the one that tool gives when called directly. The flow is stateless: what was chosen (workspace,
source, schema, keys, confirmed, decisions) travels in the arguments, and `after` is the `start` call that shows the
next step with everything carried over.

Honesty on the first run: each step says whether it reads or writes. Steps 1-4 only read (the dry runs create nothing).
Step 5 writes, and only after the dry run (step 4) and a second, explicit confirmation that names the items: `create`
must list exactly names the dry run showed, and `confirm` must be true. Without both, step 5 answers what to confirm and
hands over no call with dry_run=false. SC1: step 5 confirms the three defaults (silver and gold, the semantic model, the
data agent) and offers the API for GraphQL and the ontology unticked; every name is free in the workspace (a taken one
moves to _2), and Done lists what was made. No row values: the steps return counts (sample_rows is never part of the path).
A user without Fabric data gets the same path on the synthetic shop (`sample=true`, demo.py: the engine's own output on
fabric_backend/seed.py's shop), which reads and creates nothing in Fabric.

Wording: the replay of Krusgraph's answers on the docs page "What you can ask" (page_templates/session_replay.html, "A
replay of Krusgraph's answers"; on the home page until YT1) and the chat demo (static/chat-demo.js) say each step as a
short question and a short answer with counts and the tool's name; the steps below say theirs the same way.

Sources for the prompt (read 11 November 2026): the MCP specification, server/prompts ("Prompts are designed to be
user-controlled ... For example, as slash commands"; prompts/list gives name, title, description, arguments;
prompts/get gives messages), modelcontextprotocol/modelcontextprotocol, docs/specification/2025-11-25/server/prompts.mdx
at commit 0b22bfed6e94c0c7751046d2e845fac954cac8a7; claude.com/docs/connectors/building ("Your server can expose these
to Claude: Tools, prompts, and resources"); code.claude.com/docs/en/mcp, "Use MCP prompts as commands" (Claude Code lists
a prompt as /servername:promptname (MCP)). Unverified: where claude.ai on the web, the desktop app and the mobile app
show a connector's prompts (no Anthropic page that says so could be opened), so the docs say "type start Krusgraph",
which works in every client.
"""
from __future__ import annotations

import json

from . import errors

TOOL = "start"
LATEST = "latest"   # BL47 (#104): the card's read-only "is this card still the latest?" (server._start_latest)
PROMPT = "start"
PROMPT_TITLE = "Start Krusgraph"
VAGUE = ("start", "start Krusgraph", "help", "what can you do", "check my data",
         "help me with my SAP data in Fabric")                  # CO1: a plain sentence starts the path too

# (key, title, reads or writes, the tool that runs it)
# SM2 (docs/SMOOTH/PLAN.md, row 1): five steps instead of nine. Steps 1-3 of before (workspace, source, schema) are one
# step, "Your data", that collapses into one line when each has one usable option; the map, the row check and the
# doubled totals run on their own in one step, "Check"; the three dry runs are one button.
STEPS = (
    ("data", "Your data: the workspace, the source and the schema", "reads", "list_sources"),
    ("check", "Check: the map, the rows and the totals, counted for you", "reads", "review_plan"),
    ("decide", "Decide: accept or reject what needs a person", "reads", "review_plan"),
    ("dry_run", "Dry run: what would be built; nothing is created", "reads", "create_pipeline"),
    ("create", "Create, only on your confirmation", "writes", "create_pipeline"),
)
KEYS = tuple(s[0] for s in STEPS)
# The stages inside the steps: choosing (workspace, source, schema) is step 1, the closing line after Create is step 5.
# The names of the nine steps before SM2 still work as `step` (a text client or an older card may send them).
STAGE = {"workspace": "data", "source": "data", "schema": "data", "data": "data", "map": "check", "check": "check",
         "totals": "check", "decide": "decide", "dry_run": "dry_run", "create": "create", "done": "create"}
# WB15 (B, F): the card's header and every text that names a step use these: "Step 2 of 5: Check".
# One path, one total, the same numbers in the card, in the Coach block and in what Claude is asked to write.
SHORT = {"data": "Your data", "check": "Check", "decide": "Decide", "dry_run": "Dry run", "create": "Create"}
# WB15: the mascot who speaks on each step, as the demo chat: Onto points the way, the Thinker checks, the Builder builds
WHO = {"data": "onto", "check": "thinker", "decide": "thinker", "dry_run": "builder", "create": "builder"}
# WB15 (item 11): the names suggested on step 5, the path of the coach: silver and gold, the model, the data agent
SUGGESTED = ("create_pipeline", "create_semantic_model", "create_data_agent")
# SC1 (the founder's live run of 26 November 2026): step 5 also offers the API for GraphQL and the ontology, unticked, so
# the default build (SM3: the same three in the chat and the editor) and Dry run everything stay as they are. A ticked one
# is confirmed with the others and gets its own Create button; their dry runs are under the dry run step's Details.
OPTIONAL = ("create_backend", "create_ontology")
BY_KEY = {s[0]: s for s in STEPS}

# What the dry run shows and step 5 creates, in the order they are built: (tool, suffix, what it is). The report binds to
# the semantic model, so its dry run can run only once the model exists (create_report finds the model by name).
BUILDS = (
    ("create_pipeline", "pipeline", "silver and gold notebooks and a pipeline that runs them, then the check"),
    ("create_semantic_model", "model", "a Power BI semantic model (Direct Lake) with the links as relationships"),
    ("create_report", "report", "a Power BI report on that model"),
    ("create_backend", "api", "an API for GraphQL"),
    ("create_ontology", "ontology", "a Fabric IQ ontology"),
    ("create_data_agent", "agent", "a Fabric data agent with the plan as instructions"),
)
# LS1 (B-12, XA1 of the 13 November findings): a lakehouse created without schemas cannot hold materialized lake views,
# so the gold views and the pipeline that runs them answer `unsupported` there. On such a source (the start tool reads
# the lakehouse's REST flag) the path builds the silver notebook in their place; the rest is the same.
FLAT_SWAP = {"create_pipeline": ("create_silver_notebook", "silver",
                                 "a silver notebook: one row per key, references checked (no gold views: this lakehouse has no schemas)")}
BUILDS_FLAT = tuple(FLAT_SWAP.get(t, (t, s_, w)) for t, s_, w in BUILDS)
NO_GOLD = ("This lakehouse was created without schemas, so it cannot hold gold views (materialized lake views need "
           "Lakehouse schemas): the silver notebook takes the pipeline's place, and the model reads the source tables.")


def builds(c: dict | None = None) -> tuple:
    """BUILDS, or BUILDS_FLAT on a lakehouse without schemas (c["flat"])."""
    return BUILDS_FLAT if (c or {}).get("flat") else BUILDS


def suggested_tools(c: dict | None = None) -> tuple:
    return tuple(FLAT_SWAP[t][0] if (c or {}).get("flat") and t in FLAT_SWAP else t for t in SUGGESTED)


# The data flow, as data_flow.COLUMNS draws it: bronze -> silver -> gold, the check last; the model, the API, the
# ontology and the data agent read the source tables; the report reads the model.
FLOW = (
    "source tables (bronze) -> silver (one row per key, references checked) -> gold views -> the check, in one pipeline",
    "source tables -> semantic model -> report",
    "source tables -> API for GraphQL",
    "source tables -> ontology",
    "source tables -> data agent",
)
FLOW_FLAT = ("source tables (bronze) -> silver (one row per key, references checked), in one notebook; no gold views "
             "(a lakehouse without schemas cannot hold them)",) + FLOW[1:]
# WB12 (#72): the full sentence on the first card, then this line, which opens to the full sentence.
HONEST_SHORT = "Only step 5 writes."
# WB12 (#71): each rule code in words, once per card (infer.RULES says the same at length).
RULE_WORDS = {
    "R0": "the source declares this foreign key",
    "R1": "the column is named after the table it points at",
    "R2": "the column has the same name as the other table's key",
    "R3": "the table holds every column of the other table's composite key",
    "R4": "a weaker name match: through the synonym table, a role or an abbreviation, or the table's name alone",
    "R5": "a code column checked against the rows of the table with the same stem",
    "R6": "every value was found in the other table's key, counted in the rows",
    "X3": "a link between two schemas you accepted: its values were found in the other schema's key, counted in the rows",
    "X4": "a link between two schemas by a weaker name you accepted: 10 or more values found in the other schema's key",
}
ARROW = "\u2192"
# WB12 (#76): steps 1-3 list what the account can open as buttons; a long list gets a search box on the card.
CHOICES_MAX = 60
CHOOSE = {"workspace": "Choose a workspace first.", "source": "Choose a source first.", "schema": "Choose a schema first."}
SKIPPED_ON_SAMPLE = ("data",)
# APPGAP3 (d7): the sample skips step 1, so its workspace, source and schema never show. The path's note says it in
# a few words; `skipped` on every sample answer says it in one sentence (/app shows it on the sample's Check).
SKIPPED_NOTE = "skipped on the sample: nothing to choose"
SKIPPED_LINE = ("The sample skips step 1, Your data: the shop has no workspace, source or schema to choose. On your own "
                "Fabric data you choose those three first, then the same steps follow.")
# APPGAP3 (d6): the sample is its own offer, never one of the workspaces: it says what it is, and it is the first and
# main button where no workspace can be used (an empty list, or no workspace on a capacity).
SAMPLE_HINT = "A synthetic shop: no Fabric is read and nothing is created"
# SM5 (G1 in docs/SMOOTH/MULTI-LAKEHOUSE.md): with several sources, step 1 suggests one by name rules, never by reading
# rows. A name's words are its parts split at anything that is not a letter or a digit ("bronze_lh" -> bronze, lh).
#   L1 layer: exactly one source is named as the raw layer (bronze, raw, landing, staging): it is the source, and the
#      ones named silver or gold are left as they are (they are where a build may write, SM6).
#   L2 product: no raw layer, exactly one source is named as a data product (product): it holds the sources as
#      schemas (layout (c), COMBINE-SOURCES.md section 1).
# Otherwise nothing is suggested and Next waits, as before. A suggestion is taken like a single option (0 extra taps)
# and is one tap from Change.
LAYERS = {"bronze": ("bronze", "raw", "landing", "staging"), "silver": ("silver", "curated", "cleansed"),
          "gold": ("gold", "serving", "mart")}
PRODUCT_WORDS = ("product",)


def _words(name: str) -> set[str]:
    import re
    return {w for w in re.split(r"[^0-9a-z]+", str(name).lower()) if w}


def layer_of(name: str) -> str | None:
    """'bronze', 'silver' or 'gold' when the name says so by one of LAYERS' words, else None."""
    w = _words(name)
    hit = [k for k, words in LAYERS.items() if w & set(words)]
    return hit[0] if len(hit) == 1 else None


def layer_targets(source: str | None, names: list[str]) -> dict | None:
    """SM6 (G2): {"silver": lakehouse, "gold": lakehouse} where a build from `source` writes, by name rule L1: the source
    is named as the raw layer and exactly one other source is named silver; gold goes to the one named gold, else beside
    silver. None otherwise: the build writes into the source, as before."""
    if not source or layer_of(source) != "bronze":
        return None
    others = [str(n) for n in names if str(n) != source]
    silver = [n for n in others if layer_of(n) == "silver"]
    gold = [n for n in others if layer_of(n) == "gold"]
    if len(silver) != 1:
        return None
    return {"silver": silver[0], "gold": gold[0] if len(gold) == 1 else silver[0]}


def targets_line(t: dict) -> str:
    """SM6: the one line the dry run says: "silver → silver_lh, gold → gold_lh"."""
    return f"silver {ARROW} {t['silver']}, gold {ARROW} {t['gold']}"


# SM6: the arguments a build tool takes for the layer lakehouses (tool_params TargetLakehouse, GoldLakehouse)
TARGET_ARGS = {"create_pipeline": ("target_lakehouse", "gold_lakehouse"), "create_semantic_model": ("target_lakehouse",),
               "create_ontology": ("target_lakehouse",)}


def _build_args(c: dict, tool: str) -> dict:
    """_plan_args, plus SM6's layer lakehouses for the tools that take them."""
    out = _plan_args(c)
    t = c.get("targets")
    if isinstance(t, dict):
        for k in TARGET_ARGS.get(tool, ()):
            out[k] = t["silver"] if k == "target_lakehouse" else t["gold"]
    return out


def suggest_source(items: list[dict]) -> dict | None:
    """SM5: {name, rule, why, say, others: {name: what happens to it}} for the source the name rules point at, or None.
    `items` are the source step's options ({name, hint})."""
    names = [str(x.get("name") or "").strip() for x in items if isinstance(x, dict) and str(x.get("name") or "").strip()]
    if len(names) < 2:
        return None
    raw = [n for n in names if layer_of(n) == "bronze"]
    if len(raw) == 1:
        pick = raw[0]
        layered = [n for n in names if n != pick and layer_of(n) in ("silver", "gold")]
        others = {n: f"{layer_of(n)} layer: not read" for n in layered}
        rest = ", ".join(layered[:2]) if layered else ""
        targets = layer_targets(pick, names)
        say = (f"I picked {pick}: its name says raw data." + (f" S{targets_line(targets)[1:]}." if targets else
                                                              f" {rest} stay untouched." if rest else ""))
        return {"name": pick, "rule": "L1", "why": "the name says raw data (bronze)", "say": say, "others": others,
                **({"targets": targets} if targets else {})}
    product = [n for n in names if _words(n) & set(PRODUCT_WORDS) and layer_of(n) is None]
    if len(product) == 1:
        pick = product[0]
        return {"name": pick, "rule": "L2", "why": "the name says data product: the sources as schemas",
                "say": f"I picked {pick}: its name says data product.", "others": {}}
    return None


# SM2: after Create, one closing step: open it in Fabric, add a source, schedule it
FABRIC_URL = "https://app.fabric.microsoft.com/"
HONEST = ("Steps 1-4 only read: they list, count and draft, and the dry runs create nothing. Only step 5 writes, and only "
          "after the dry run and a second confirmation from you that names each item. The answers are counts and names, "
          "no row values, unless you ask to see rows.")


def base_name(source: str | None, schema: str | None) -> str:
    """The stem of the names the dry run proposes: the schema, or the source's name when the schema is dbo."""
    stem = schema if schema and schema.lower() != "dbo" else (source or "krusgraph")
    out = "".join(c if c.isalnum() or c == "_" else "_" for c in str(stem)).strip("_").lower()
    return out or "krusgraph"


def build_names(source: str | None, schema: str | None, taken=None, flat: bool = False) -> dict[str, str]:
    """{tool: proposed name}: <stem>_pipeline, <stem>_model, ... SC1: with `taken` (the workspace's item names) a name an
    item already has moves to <name>_2, <name>_3 ..., as the build card does, so nothing that exists is overwritten.
    LS1: `flat` (a lakehouse without schemas) names the silver notebook in the pipeline's place."""
    stem = base_name(source, schema)
    out = {tool: f"{stem}_{suffix}" for tool, suffix, _ in builds({"flat": flat})}
    if taken:
        from .mcp_apps_build import free_name
        used = {str(t) for t in taken}
        for tool in out:
            out[tool] = free_name(out[tool], used)
            used.add(out[tool])
    return out


def renamed_lines(source: str | None, schema: str | None, taken, tools=None, flat: bool = False) -> list[str]:
    """SC1: one plain line per suggested name that moved to _2, _3 ... because the name before it is taken."""
    if not taken:
        return []
    from .mcp_apps_build import name_why
    base, names = build_names(source, schema, flat=flat), build_names(source, schema, taken, flat)
    return [w for t in (tools or names) if (w := name_why(base[t], names[t], taken))]


def _shown(args: dict) -> str:
    return ", ".join(f"{k}={json.dumps(v, ensure_ascii=False)}" for k, v in args.items())


def _call(label: str, tool: str, arguments: dict, kind: str = "call") -> dict:
    """One button, in the shape of mcp_apps_build.action: {kind, label, who, tool, arguments, say}."""
    # DIR1: `say` describes the option (the tool and its arguments); it instructs nobody
    say = f"{label} ({tool} with {_shown(arguments)})." if arguments else f"{label} ({tool})."
    if kind == "dry_run":
        say = f"{label} ({tool} as a dry run with {_shown(arguments)})."
    elif kind == "create":
        say = f"{label} ({tool} with {_shown(arguments)})."
    # n227: `ask` is the step in plain words: what the card shows and sends to the chat; `say` names the tool and its
    # arguments for a text client.
    name = arguments.get("name") if isinstance(arguments, dict) else None
    return {"kind": kind, "label": label, "who": "builder" if kind in ("dry_run", "create") else "onto", "tool": tool,
            "arguments": arguments, "say": say, "ask": f"{label}." if kind != "create" else f"{label} in Fabric, as confirmed.",
            **({"name": name} if name else {})}


def _plan_args(c: dict) -> dict:
    out = {k: c[k] for k in ("workspace", "source", "schema") if c.get(k)}
    for k in ("keys", "confirmed"):
        if c.get(k):
            out[k] = c[k]
    return out


def _start_args(c: dict, step: str) -> dict:
    """The `start` tool's arguments for `step`, with everything chosen so far: workspace, source, schema, and keys,
    confirmed and decisions together in `plan`."""
    if c.get("sample"):
        out = {"sample": True, "step": step}
        plan = {k: c[k] for k in ("confirmed", "decisions") if c.get(k)}
        if plan:
            out["plan"] = plan
        return out
    out = {k: c[k] for k in ("workspace", "source", "schema") if c.get(k)}
    plan = {k: c[k] for k in ("keys", "confirmed", "decisions") if c.get(k)}
    if plan:
        out["plan"] = plan
    out["step"] = step
    return out


def _next_key(key: str) -> str | None:
    """The stage after `key`: data -> check -> decide -> dry_run -> create (choosing ends on data)."""
    order = ("data", "check", "decide", "dry_run", "create", "done")
    k = STAGE.get(key, key) if key not in order else key
    i = order.index(k)
    return order[i + 1] if i + 1 < len(order) else None


def current(step: str | None, c: dict) -> str:
    """Which stage to show: the one asked for, unless what it needs has not been chosen yet. A stage of before SM2
    maps onto its step (map and totals are part of check). With everything chosen and no step, "data": the one line
    of what was chosen, with Change."""
    s = (step or "").strip().lower() or None
    if c.get("sample"):
        k = STAGE.get(s or "", "check")
        return "check" if k == "data" else ("done" if s == "done" else k)
    if s in CHOOSE:                                      # Change: the list again, even when something was chosen
        if s == "source" and c.get("workspace"):
            return "source"
        if s == "schema" and c.get("workspace") and c.get("source"):
            return "schema"
        if s == "workspace":
            return "workspace"
    if not c.get("workspace"):
        return "workspace"
    if not c.get("source"):
        return "source"
    if not c.get("schema"):
        return "schema"
    if s in (None, "data") or s in CHOOSE:
        return "data"
    if s not in STAGE:
        return "check"
    return "done" if s == "done" else STAGE[s]


def only_choice(stage: str, options: dict | None) -> str | None:
    """SM2: the one usable option of a choosing stage (as _choices marks it), else None."""
    if not isinstance(options, dict) or options.get("step") != stage or not isinstance(options.get("items"), list):
        return None
    usable = [x for x in options["items"] if isinstance(x, dict) and str(x.get("name") or "").strip()
              and not str(x.get("hint") or "").startswith("no capacity")
              and (stage != "schema" or int(x.get("tables") or 0) > 0)
              and (stage != "schema" or "+" not in str(x.get("name")))]          # SM5: "all together" is never taken alone
    if len(usable) == 1:
        return str(usable[0]["name"])
    hit = suggest_source(usable) if stage == "source" else None             # SM5: the name rules' suggestion
    return hit["name"] if hit else None


def _path(now: str, sample: bool = False) -> list[dict]:
    """The five steps, each done, now or later; on the sample, step 1 is `skipped` (WB12, #73): nothing was chosen."""
    i = KEYS.index(STAGE.get(now, now))
    out = []
    for n, (k, t, d, _) in enumerate(STEPS):
        state = "done" if n < i else ("now" if n == i else "later")
        if sample and k in SKIPPED_ON_SAMPLE:
            state = "skipped"
        out.append({"n": n + 1, "key": k, "title": t, "does": d, "state": state,
                    **({"note": SKIPPED_NOTE} if state == "skipped" else {})})
    return out


def _finished(path: list[dict]) -> str:
    """'Done: 1-5' for the card's one collapsed line (WB12, #73); '' when nothing is finished yet."""
    def span(ns: list[int]) -> str:
        return str(ns[0]) if len(ns) == 1 else f"{ns[0]}-{ns[-1]}"
    done = [p["n"] for p in path if p["state"] == "done"]
    skipped = [p["n"] for p in path if p["state"] == "skipped"]
    parts = ([f"Done: {span(done)}"] if done else []) + ([f"skipped on the sample: {span(skipped)}"] if skipped else [])
    line = "; ".join(parts)
    return line[:1].upper() + line[1:]


def _honest(out: dict, first: bool) -> None:
    out["honest"] = HONEST
    out["honest_short"] = HONEST_SHORT
    out["honest_open"] = bool(first)


def rule_words(rules) -> list[str]:
    """'R1: the column is named after the table it points at', once per rule code, in the order met."""
    seen = []
    for r in rules:
        if r in RULE_WORDS and r not in seen:
            seen.append(r)
    return [f"{r}: {RULE_WORDS[r]}" for r in seen]


def _choice(label: str, hint: str, arguments: dict, disabled: str = "") -> dict:
    """WB12 (#76): one option of steps 1-3 as a button that calls start with the choice set."""
    return {"kind": "choose", "label": label, "who": "onto", "tool": TOOL, "arguments": arguments, "hint": hint,
            "say": f"{label} (start with {_shown(arguments)}).", "ask": f"Use {label}.",
            **({"disabled": disabled} if disabled else {})}


def _choices(now: str, c: dict, options: dict | None) -> tuple[list[dict], dict]:
    """The options the start tool read for this step (server.start: names and counts only), as buttons."""
    if not isinstance(options, dict) or options.get("step") != now or not isinstance(options.get("items"), list):
        return [], {}
    items = [x for x in options["items"] if isinstance(x, dict) and str(x.get("name") or "").strip()]
    shown, out = items[:CHOICES_MAX], []
    for x in shown:
        name = str(x["name"])
        if now == "workspace":
            out.append(_choice(name, str(x.get("hint") or ""), {"workspace": name}))
        elif now == "source":
            out.append(_choice(name, str(x.get("hint") or ""), {"workspace": c["workspace"], "source": name}))
        else:
            n = int(x.get("tables") or 0)
            hint = f"{n} table" + ("" if n == 1 else "s") + (", one plan" if "+" in name else "")
            out.append(_choice(name, hint, {"workspace": c["workspace"], "source": c["source"], "schema": name,
                                            "step": "check"},                 # SM2: the last choice goes on
                               disabled="" if n else "no tables"))
    meta = {"count": len(items), "shown": len(shown), "search": len(items) > 8}
    usable = [a for a in out if not a.get("disabled") and not str(a.get("hint", "")).startswith("no capacity")
              and not (now == "schema" and "+" in a["label"])]
    if len(usable) == 1:                                   # WB15 (A): one usable option is chosen for you
        usable[0]["selected"] = True
        meta["preselected"] = usable[0]["label"]
    elif now == "source" and (hit := suggest_source([{"name": a["label"]} for a in usable])):
        for a in out:                                      # SM5: the name rules' suggestion, chosen like one option
            if a["label"] == hit["name"]:
                a["selected"] = True
                a["hint"] = (a.get("hint") + "; " if a.get("hint") else "") + "suggested"
            elif a["label"] in hit["others"]:
                a["hint"] = (a.get("hint") + "; " if a.get("hint") else "") + hit["others"][a["label"]]
        meta["preselected"] = hit["name"]
        meta["suggested"] = {k: hit[k] for k in ("rule", "why")}
    return out, meta


def guide(workspace: str | None = None, source: str | None = None, schema: str | None = None, step: str | None = None,
          keys: dict | None = None, confirmed: list | None = None, decisions: list | None = None,
          create: list | None = None, confirm: bool = False, sample: bool = False, options: dict | None = None,
          review: dict | None = None, picked: list | None = None, suggested: dict | None = None,
          targets: dict | None = None, combine: dict | None = None, taken: list | None = None,
          taken_error: str | None = None, flat: bool = False, since: dict | None = None,
          document_links: list | None = None) -> dict:
    """The stepper's answer (see the module docstring). Pure: no Fabric, no SQL. `options` (WB12, #76) is what the
    start tool read for a choosing stage: {step, items: [{name, hint?, tables?}]} or {step, error}. `review` (WB13, #66)
    is review_plan's file with the checks counted, built by the start tool for Check and Decide, or {error}. `picked`
    (SM2) names the stages the start tool chose on its own because each had one usable option. `since` (CS1) is what
    changed since the saved plan (since_last.compare), read by the start tool on Check, with the workspace's item names
    under `taken` when something changed. `document_links` (APDL2) are the links between documents the dry run's line
    names (the review file's cards or plan_backend's candidates), read-only."""
    c = {"workspace": (workspace or "").strip() or None, "source": (source or "").strip() or None,
         "schema": (schema or "").strip() or None, "keys": keys or None, "confirmed": confirmed or None,
         "decisions": decisions or None, "sample": bool(sample)}
    if taken is not None and not sample:                    # SC1: the workspace's item names, read by the start tool
        c["taken"] = [str(t) for t in taken]
    if taken_error and not sample:
        c["taken_error"] = str(taken_error)[:200]
    if isinstance(targets, dict) and targets.get("silver") and targets.get("gold") and not c["sample"]:
        c["targets"] = {"silver": str(targets["silver"]), "gold": str(targets["gold"])}       # SM6: one lakehouse per layer
    if flat and not c.get("targets") and not c["sample"]:  # LS1: no gold views in a lakehouse without schemas
        c["flat"] = True
    if c["sample"]:
        return _sample(step, c, run=bool(confirm))
    now = current(step, c)
    key = STAGE[now]
    _, title, does, tool = BY_KEY[key]
    n = KEYS.index(key) + 1
    out = {"flow": PROMPT_TITLE, "step": {"n": n, "of": len(STEPS), "key": key, "title": title, "does": does,
                                          "short": SHORT[key]},
           "stage": now, "who": WHO[key], "path": _path(key), "chosen": {k: v for k, v in c.items() if v and k not in ("sample", "targets", "taken", "taken_error", "flat")}}
    out["done_line"] = _finished(out["path"])
    actions: list[dict] = []
    nxt = _next_key(now) if now not in CHOOSE else None
    picks, meta = _choices(now, c, options)
    if picks:
        out["choices"] = meta
    elif isinstance(options, dict) and options.get("step") == now and options.get("error"):
        out["choices_error"] = str(options["error"])[:200]
    sample_button = {"kind": "sample", "label": "Show me on the synthetic shop sample", "who": "thinker", "tool": TOOL,
                     "arguments": {"sample": True}, "say": "Show me on the synthetic shop sample (start with sample=true).",
                     "ask": "Show me on the synthetic shop sample.", "hint": SAMPLE_HINT}

    if now == "workspace":
        out["say"] = "Hi! Which workspace shall we start in?"
        listed = isinstance(options, dict) and options.get("step") == "workspace" and isinstance(options.get("items"), list)
        no_capacity = bool(picks) and not meta.get("preselected") and all(
            str(a.get("hint", "")).startswith("no capacity") for a in picks)
        if listed and not options["items"]:
            # ONB2 (K4): the list was read and is empty. Learn, Workspaces - List Workspaces (rest/api/fabric/core/
            # workspaces/list-workspaces, read 24 December 2026): "Returns a list of workspaces the principal can access";
            # a workspace without capacity is listed too (server.start marks it), so an empty list means no workspace role.
            out["say"] = ("Hi! Your account sees no Fabric workspaces yet. That usually means it has no role on any "
                          "workspace: ask a workspace admin to add you (Viewer is enough to plan, Contributor to create), "
                          "or create a workspace on a Fabric capacity (a trial capacity is fine). Until then, try the "
                          "synthetic shop sample.")
            out["learn"] = errors.LEARN_TRIAL
            actions.append({**sample_button, "primary": True})              # APPGAP3 (d6): the way on without Fabric
            actions.append(_call("List my workspaces", "list_workspaces", {}))
        elif no_capacity:
            # ONB2 (K2): every listed workspace lacks a capacity, so nothing can run in any of them yet
            out["say"] = (f"Hi! None of your workspaces is on a Fabric capacity, so nothing can run there yet. Assign "
                          f"one (a trial capacity is fine) in {errors.WORKSPACE_TYPE_PATH}, or try the synthetic shop "
                          "sample first.")
            out["learn"] = errors.LEARN_REASSIGN
            actions.append({**sample_button, "primary": True})              # APPGAP3 (d6): first, before the workspaces
            actions += picks
        else:
            if picks:
                if meta.get("preselected"):
                    out["say"] = f"Hi! You have one workspace I can use, {meta['preselected']}. Shall we start there?"
                actions += picks
            else:
                actions.append(_call("List my workspaces", "list_workspaces", {}))
            actions.append({**sample_button, **({"more": True} if picks else {})})   # SM2: into Details when you have data
        out["then"] = "Next: start with workspace set to the one the user names."
    elif now == "source":
        out["say"] = f"Which lakehouse or warehouse in {c['workspace']} holds your tables?"
        if picks:
            if meta.get("suggested"):                  # SM5: several sources, one named as the source
                out["say"] = f"I suggest {meta['preselected']}: {meta['suggested']['why']}."
            elif meta.get("preselected"):
                out["say"] = f"{c['workspace']} has one source, {meta['preselected']}. I picked it for you."
            actions += picks
        elif isinstance(options, dict) and options.get("step") == "source" and options.get("items") == []:
            out["say"] = (f"{c['workspace']} has no lakehouse, warehouse or mirrored database I can read. Choose another "
                          "workspace, or try the synthetic shop sample.")
            actions.append(_call("Choose another workspace", TOOL, {"step": "workspace"}))
        else:
            actions.append(_call("List the sources", "list_sources", {"workspace": c["workspace"]}))
        out["then"] = "Next: start with workspace and source set to the user's choice."
    elif now == "schema":
        args = {"workspace": c["workspace"], "source": c["source"]}
        out["say"] = f"Which schema in {c['source']} shall I read?"
        if picks:
            if meta.get("preselected"):
                out["say"] = f"{c['source']} has one schema with tables, {meta['preselected']}. I picked it for you."
            actions += picks
        else:
            actions.append(_call("List the schemas", "plan_backend", args))
        out["then"] = "Next: start with schema set to the user's choice and step=\"check\"."
    elif now == "data":
        # SM2: steps 1-3 of before in one line: "demo › demo_lh › dbo ✓", with Change on tap
        out["line"] = f"{c['workspace']} › {c['source']} › {c['schema']} ✓"
        auto = [x for x in (picked or []) if x in CHOOSE]
        out["say"] = ("Your data, picked for you. Change it if it is wrong." if auto else "Your data. Change it if it is wrong.")
        if auto:
            out["picked"] = auto
        if isinstance(suggested, dict) and suggested.get("name") == c["source"]:    # SM5: why this source, in one line
            out["suggested"] = {k: suggested[k] for k in ("rule", "why", "others") if k in suggested}
            out["say"] = str(suggested.get("say") or out["say"])
        actions.append({**_call("Change", TOOL, {"step": "workspace"}), "kind": "call", "secondary": True,
                        "ask": "Change the workspace, source or schema."})
        actions.append({**sample_button, "more": True})
    elif now == "check":
        out.update(_check(c, review))
        actions += out.pop("actions")
        _since_check(out, actions, since, c)
        _combine_check(out, combine, c)
    elif now == "decide":
        out["say"] = "Some links need you. The count supports it, and you decide."
        out["then"] = ("review_plan records the decisions (item ids are in its file); an accepted link goes into confirmed "
                       "for the next steps.")
        args = _plan_args(c)
        sent = [d for d in c.get("decisions") or [] if isinstance(d, dict) and d.get("review") in ("accepted", "rejected")]
        if sent:
            args["decisions"] = sent
        if c.get("decisions"):
            out["decided"] = [_decided_line(d, False) for d in c["decisions"] if isinstance(d, dict)]
        if isinstance(review, dict) and isinstance(review.get("items"), list):        # WB13 (#66): per decision
            decisions = review_decisions(review, c)
            waiting = [x for x in decisions if x["state"] == "open"]
            out["found"] = {"tool": "review_plan", "summary": _review_summary(review).split(" The check also")[0], "decisions":
                            [{k: v for k, v in x.items() if k != "actions"} for x in decisions]}
            for x in decisions:
                if x["state"] == "open":
                    actions += x["actions"]
                else:                                    # answered: one button to change it
                    other = [a for a in x["actions"] if a["decision"] != x["state"] and a["decision"] != "skipped"]
                    actions += [{**a, "label": "Change to " + ("Reject" if a["decision"] == "rejected" else "Accept")}
                                for a in other[:1]]
            if not decisions:
                out["say"] = "Nothing needs your decision: every link holds in the rows."
            elif waiting:
                out["say"] = ("One link needs you." if len(waiting) == 1 else f"{len(waiting)} links need you.")
            else:
                out["say"] = "Every decision is answered. Next: the dry run."
            out["then"] = ("Each button sends its decision to start in plan.decisions; an accepted link goes into "
                           "plan.confirmed for the next steps. Deciding writes nothing to Fabric. Next leaves an open "
                           "decision open.")
            out["open_decisions"] = len(waiting)
            _combine_decide(out, actions, combine, c)
            if sent:                                     # the file to keep, once something is decided: under Details
                actions.append({**_call("Keep my decisions as a review file", "review_plan", args), "secondary": True,
                                "more": True})
        else:
            if isinstance(review, dict) and review.get("error"):
                out["review_error"] = str(review["error"])[:200]
            actions.append(_call("Record my decisions", "review_plan", args))
    elif now == "dry_run":
        names = build_names(c["source"], c["schema"], c.get("taken"), bool(c.get("flat")))
        out["say"] = "Dry run: see every item before anything is written. Nothing is created."
        if c.get("flat"):                                  # LS1: one sentence on why gold is left out
            out["no_gold"] = NO_GOLD
        moved = renamed_lines(c["source"], c["schema"], c.get("taken"), flat=bool(c.get("flat")))
        if moved:                                          # SC1: a taken name moved to _2, said plainly
            out["renamed"] = moved
        if c.get("targets"):                               # SM6: where the build writes, in one line
            out["layers_to"] = targets_line(c["targets"])
            out["say"] = f"Dry run: see every item before anything is written: {out['layers_to']}."
        if isinstance(combine, dict) and combine.get("accepted"):      # SM7: the match the person accepted
            out["combined"] = combine["accepted"]["line"]
            out["say"] = f"Dry run over both sources, nothing written yet: {combine['accepted']['customers']} customers in one dim_customer."
        elif isinstance(combine, dict) and combine.get("proposed"):
            out["combined"] = "No match accepted: each source is built apart. Accept the match on Decide to combine them."
        out["would_build"] = [{"tool": t, "name": names[t], "what": w} for t, _, w in builds(c)]
        from . import document_links as _DL
        docs = _DL.dry_run_view(document_links)            # APDL2: one line; Accept stays in the item's Decide step
        if docs:
            out["document_links"] = docs
        out["data_flow"] = list(FLOW_FLAT if c.get("flat") else FLOW)
        runs = []
        for t, _, w in builds(c):
            if t == "create_report":
                continue
            args = {**_build_args(c, t), "name": names[t]}
            label = {"create_pipeline": "Dry run: silver and gold", "create_silver_notebook": "Dry run: silver",
                     "create_semantic_model": "Dry run: semantic model",
                     "create_data_agent": "Dry run: data agent", "create_backend": "Dry run: API for GraphQL",
                     "create_ontology": "Dry run: ontology"}.get(t, f"Dry run: {w}")
            a = _call(label, t, args, kind="dry_run")
            a["more"] = True                               # SM2: one button runs them all; each one under Details
            actions.append(a)
            if t in suggested_tools(c):
                runs.append({k: a[k] for k in ("label", "tool", "arguments", "name") if k in a})
        everything = _call("Dry run everything", runs[0]["tool"], runs[0]["arguments"], kind="dry_run")
        everything.update({"kind": "dry_run_all", "primary": True, "runs": runs,
                           "say": "Dry run everything: " + "; ".join(f"{r['tool']} as a dry run with "
                                                                    f"{_shown(r['arguments'])}" for r in runs) + ".",
                           "ask": ("Dry run the silver notebook, the semantic model and the data agent." if c.get("flat") else
                                   "Dry run the silver and gold pipeline, the semantic model and the data agent.")})
        actions.insert(0, everything)
        out["needs"] = _settings_line([r["tool"] for r in runs])               # BL40: tenant settings, never blocks
        out["access"] = _access_line()                     # BL54: roles proposed, labels read; nothing written
        out["contract"] = _contract_line()                 # BL54: the data contract comes along, as a draft
        out["then"] = ("Next, once the user has read the dry runs: start with step=\"create\" and create set to the names "
                       "the user wants, e.g. " + json.dumps(sorted(names.values())[:2]) + "; nothing is created before "
                       "the user confirms them.")
    elif now == "create":
        out.update(_create(c, create, confirm))
        actions = out.pop("actions")
        if out.get("confirmed_by_user"):                 # SM2: never a dead end after Create
            nxt = "done"
        else:
            nxt = None
    elif now == "done":
        out.update(_closing(c, create))
        actions = out.pop("actions")
        nxt = None
    if isinstance(review, dict) and isinstance(review.get("items"), list) and now in ("check", "decide"):
        from . import mcp_apps_pictures as pictures, review as _review       # WB13 (#71): the small map
        m = pictures.map_from_review({"review": review}) or {}
        taken = {str(d.get("item")): str(d.get("review")) for d in c.get("decisions") or [] if isinstance(d, dict)}
        opened = {it["id"] for it in _review.open_decisions(review)}
        if m.get("tables"):
            out.update(start_map(m["tables"], m.get("relationships") or [], opened, taken))
            if now == "check":
                out.setdefault("found", {})["rules"] = rule_words(r.get("rule") for r in m.get("relationships") or [])
    asked = (step or "").strip()
    if asked and asked.lower() not in STAGE:             # F1 B13: an unknown step keeps the place and says so
        out["unknown_step"] = {"asked": asked, "steps": list(KEYS)}
        out["say"] = (f"I don't know a step called “{asked[:40]}”, so this is where you are. " + out.get("say", ""))
    out["actions"] = actions
    if c.get("decisions") and now in ("dry_run", "create", "done"):          # WB12 (#66): the decisions travel on
        out["decided"] = [_decided_line(d, False) for d in c["decisions"] if isinstance(d, dict)]
    pre = (out.get("choices") or {}).get("preselected")
    if now in CHOOSE and pre:                                                # WB15 (A): one option, chosen: Next works
        nc = {**c, now: pre}
        args = _choice_args(now, nc)
        out["after"] = {"tool": TOOL, "arguments": args, "label": "Next: Check" if now == "schema" else "Next",
                        "say": f"Next step (start with {_shown(args)}).", "ask": f"Use {pre}."}
    elif now in CHOOSE:                                                      # WB12 (#77): no Next before the choice
        out["next_waits"] = {"label": "Next", "why": CHOOSE[now]}
    elif nxt:
        label = "Next: what now?" if nxt == "done" else f"Next: {SHORT[STAGE[nxt]]}"
        nargs = _start_args(c, nxt)
        if nxt == "done" and out.get("confirmed_by_user"):     # SC1: Done lists what was made from these names
            nargs["create"] = list(out["confirmed_by_user"])
        out["after"] = {"tool": TOOL, "arguments": nargs, "label": label,
                        "say": f"Next step (start with {_shown(nargs)}).", "ask": f"{label}."}
        if now == "decide" and out.get("open_decisions"):    # WB13 (#66): secondary until each is answered or skipped
            out["after"]["secondary"] = True
            out["after"]["why"] = "Next leaves the open decision open."
        if now in ("dry_run", "create"):                      # the step's own button is the primary one
            out["after"]["secondary"] = True
    _honest(out, now in CHOOSE or now == "data")
    out["summary"] = (f"Step {n} of {len(STEPS)}: {SHORT[key]} ({does}). "
                      + ("Run the button's tool, show its answer, then continue with `after`." if actions else ""))
    return out


def _choice_args(stage: str, c: dict) -> dict:
    """The start arguments once `stage` is chosen: the next choice is read (and taken when it is the only one)."""
    out = {k: c[k] for k in ("workspace", "source", "schema") if c.get(k)}
    if stage == "schema":
        out["step"] = "check"
    return out


def _check(c: dict, review: dict | None) -> dict:
    """SM2: step 2. The map, the row check and the doubled totals have run on their own (review_plan's file with the
    checks counted, read by the start tool): one line each, the map and every count under Details."""
    from . import review as _review
    args = _plan_args(c)
    more = [{**_call("Show the map's answer", "plan_backend", args), "more": True},
            {**_call("Every check against the rows", "validate_plan", args), "more": True},
            {**_call("Doubled totals in full", "validate_plan", {**args, "fixes": True}), "more": True}]
    if not (isinstance(review, dict) and isinstance(review.get("items"), list)):
        err = str((review or {}).get("error") or "") if isinstance(review, dict) else ""
        return {"say": "I could not count the rows yet. Check against the rows tries again.",
                **({"review_error": err[:200]} if err else {}),
                "actions": [{**_call("Check against the rows", "validate_plan", args), "primary": True}] + more[:1] + more[2:]}
    items = review["items"]
    keys = sum(1 for it in items if it.get("type") == "key")
    rels = sum(1 for it in items if it.get("type") == "relationship")
    status = [(it.get("check") or {}).get("status", "not_checked") for it in items]
    counted = [x for x in status if x in ("passed", "failed", "stale")]
    held = sum(1 for x in status if x == "passed")
    waiting = len(_review.open_decisions(review))
    need = f"{waiting} {'needs' if waiting == 1 else 'need'} you" if waiting else "nothing needs you"
    lines = []
    if counted:
        lines.append(f"{held} of {len(counted)} checks hold.")
    amounts = ((review.get("other_checks") or {}).get("header_amounts") or {})
    bad = int(amounts.get("repeat_on_every_line") or 0)
    if amounts.get("checked"):
        lines.append(f"{bad} header {'amount' if bad == 1 else 'amounts'} would count twice." if bad else
                     "No total counts twice.")
    found = {"tool": "review_plan", "summary": _review_summary(review)}
    lines += products_line(review.get("data_products"), found)
    out = {"say": f"{keys} tables, {rels} links, {need}.", "lines": lines,
           "counts": {"tables": keys, "links": rels, "checks": len(counted), "hold": held, "open_decisions": waiting,
                      "doubled_totals": bad},
           "found": found,
           "actions": more}
    from . import document_links as _DL
    docs = _DL.check_view(review.get("document_links"))   # APDL1: links between documents, read-only; Accept is in Decide
    if docs:
        out["document_links"] = docs
    return out


# CS1: what changed since the saved plan, on Check. The update is a dry run of the creating tools under the names an
# earlier path built (base_name's <stem>_pipeline, _model, ...), when the workspace has items of those names: a creating
# tool given an existing name updates it in place, and its dry run shows what would change (the semantic model's diff,
# #333). Nothing is built without that dry run and the user's yes on step 5 or on the creating tool's own answer.
UPDATE_ORDER = ("create_pipeline", "create_silver_notebook", "create_semantic_model", "create_data_agent", "create_backend",
                "create_ontology")
UPDATE_LABEL = "Dry run the update"


def update_targets(c: dict, taken) -> list[dict]:
    """[{tool, name}]: the outputs an earlier path built under the usual names, found in the workspace's item names."""
    if not taken:
        return []
    stem, have = base_name(c.get("source"), c.get("schema")), {str(t) for t in taken}
    suffix = {t: s_ for t, s_, _ in BUILDS + BUILDS_FLAT}
    return [{"tool": t, "name": f"{stem}_{suffix[t]}"} for t in UPDATE_ORDER if f"{stem}_{suffix[t]}" in have]


def _since_check(out: dict, actions: list, since: dict | None, c: dict) -> None:
    """CS1: the Check step on a source with a saved plan: what changed since then first, in counts and names, and one
    action, a dry run of the update. No saved plan: said in the block, the step as before."""
    if not isinstance(since, dict) or c.get("sample"):
        return
    taken, taken_error = since.get("taken"), since.get("taken_error")
    block = {k: v for k, v in since.items() if k not in ("taken", "taken_error")}
    out["since_last"] = block
    state = block.get("state")
    if state == "not_compared":                          # a file the user passed is said on the card; a table not
        if (block.get("saved") or {}).get("from") == "your saved review file":    # read stays in the block
            out["lines"] = [block["say"]] + list(out.get("lines") or [])
        return
    if state != "compared":
        return
    out["say"] = f"{block['say']} {out.get('say', '')}".strip()
    out["lines"] = list(block.get("lines") or [])[:6] + list(out.get("lines") or [])
    if not block.get("changed"):
        return
    targets = update_targets(c, taken)
    if not targets:
        why = (f"The workspace's item names could not be read ({taken_error}), so the items to update are not known."
               if taken_error else "No item under the names this path builds is in the workspace, so there is nothing to "
               "update here; step 4's dry run shows what would be built.")
        block["update"] = {"targets": [], "why": why}
        out["lines"].append(why)
        return
    runs = []
    for x in targets:
        a = _call(f"Dry run the update: {x['name']}", x["tool"], {**_build_args(c, x["tool"]), "name": x["name"]}, kind="dry_run")
        runs.append({k: a[k] for k in ("label", "tool", "arguments", "name") if k in a})
    names = ", ".join(x["name"] for x in targets)
    first = runs[0]
    action = _call(UPDATE_LABEL, first["tool"], first["arguments"], kind="dry_run")
    action.update({"kind": "dry_run_all", "primary": True, "runs": runs,
                   "say": f"{UPDATE_LABEL}: " + "; ".join(f"{r['tool']} as a dry run with {_shown(r['arguments'])}" for r in runs) + ".",
                   "ask": f"Dry run the update of {names}. Nothing is changed until I confirm."})
    block["update"] = {"targets": targets, "why": "A creating tool given an existing name updates that item in place; "
                                                  "its dry run shows what would change, and nothing is written without "
                                                  "dry_run=false and your yes."}
    actions.insert(0, action)


def sample_products() -> dict | None:
    """DP2: the catalog data products on the synthetic shop, counted on its rows (demo.py's SQLite), as on your data.
    Worked out once per process; None when it cannot be (the step stands without it). FIX6: a catalog that cannot be
    read is said, and read again at the next call."""
    from . import data_product_catalog as dpc, product_suggestions as _more
    if "products" not in _SAMPLE or _SAMPLE.get("products_more", False) != _more.on():        # DPROD1: one answer per setting
        _SAMPLE["products_more"] = _more.on()
        try:
            from . import data_product_match as dpm, demo, seed
            from .infer import plan
            p = plan(seed.schema("shop"), keys=demo.DEMO_KEYS)
            _SAMPLE["products"] = dpm.brief(dpm.suggest(p, demo.demo_validation(), demo._demo_db()), max_tables=25)
        except dpc.CatalogUnreadable as e:
            return dpc.not_read(e)
        except Exception:                                                # noqa: BLE001
            _SAMPLE["products"] = None
    return _SAMPLE["products"]


_SAMPLE: dict = {}


def products_line(products: dict | None, found: dict) -> list[str]:
    """DP2: the check step's one line about catalog data products (data_product_match.brief's `line`), and its detail
    for Details in found["data_products"]: each process's coverage, then each table with its product, role, confidence
    and evidence. Shared words for any card that shows a check: [] when there is nothing to say."""
    if not isinstance(products, dict) or not products.get("line"):
        return []
    found["data_products"] = ([p["line"] for p in products.get("processes") or []]
                              + [f"{t['table']}: {t['product'].replace('_', ' ')} ({t['role']}), {t['confidence']}. "
                                 + "; ".join(t.get("evidence") or []) + "." for t in products.get("tables") or []])
    if products.get("suggestions"):                                     # DPROD1: what can be built, its gaps and what to do next
        from . import product_suggestions as _more
        said = _more.lines(products["suggestions"])
        found["data_products"] = said[1:] + found["data_products"]
        return [products["line"], said[0]]
    return [products["line"]]


def _settings_line(tools: list[str]) -> str:
    """BL40: tenant_settings.dry_run_line for the outputs these tools build; 'could not check' if that fails."""
    from . import tenant_settings as ts
    try:
        return ts.dry_run_line([o for t in tools for o in ts.TOOL_OUTPUTS.get(t, [])])
    except Exception:  # noqa: BLE001 — a line about settings never blocks the dry run
        return "Tenant settings: could not check them."


def _access_line() -> str:
    """BL54 (B-25): workspace_access.dry_run_line for everything step 5 may create (BUILDS); never blocks the dry run.
    Roles are proposed and labels read, never assigned or set."""
    from . import tenant_settings as ts, workspace_access as wa
    try:
        return wa.dry_run_line([o for t, _, _ in BUILDS for o in ts.TOOL_OUTPUTS.get(t, [])])
    except Exception:  # noqa: BLE001 — a line about roles never blocks the dry run
        return "Workspace roles and labels: could not propose them. Nothing is written."


def _contract_line() -> str:
    """BL54 (P-29): the dry run's line on the data contract that comes with the data product (data_contract.draft, BL38)."""
    from .data_contract import API_VERSION
    return (f"Data contract: an ODCS {API_VERSION} draft from the counted checks (data_contract.draft) comes with the data "
            "product. Nothing is written to Fabric.")


def _schedule_preview(names: dict) -> dict:
    """BL40 (B-26): what Schedule would send (schedules.draft), shown and not sent: the pipeline daily at 02:00 UTC from
    tomorrow, the model's refresh as its last step. The ids are placeholders until the items exist."""
    from . import schedules
    built = {"created": [{"type": "DataPipeline", "name": names["create_pipeline"]},
                         {"type": "SemanticModel", "name": names["create_semantic_model"]}]}
    d = schedules.draft(built)
    return {"dry_run": True, "sent": [], "time_zone": d["timezone"], "at": d["time"], "start": d["start"],
            "schedules": [{k: x for k, x in sch.items() if k in ("what", "name", "every", "at", "after", "method", "url", "body")}
                          for sch in d["schedules"]]}


def _made_names(c: dict, create: list | None) -> dict[str, str]:
    """SC1: {tool: name} of the names confirmed on step 5 (they travel to the closing step in `create`), matched to their
    tool by the stem's suffix (<stem>_model, <stem>_model_2 ...); the plain names for the rest."""
    import re
    names = build_names(c["source"], c["schema"], flat=bool(c.get("flat")))
    for x in create or []:
        for t, n in names.items():
            if str(x) == n or re.fullmatch(re.escape(n) + r"_[0-9]+", str(x)):
                names[t] = str(x)
    return names


def _closing(c: dict, create: list | None = None) -> dict:
    """SM2: step 5 after Create. Open it in Fabric, add another source, or schedule the pipeline. BL40: Schedule shows
    the schedule's draft (schedules.draft) and creates nothing. SC1: it lists what was made: the confirmed names that
    are in the workspace now (the start tool reads its item names), and the ones that are not, plainly."""
    names = _made_names(c, create)
    pipe = names.get("create_pipeline")                  # LS1: none on a lakehouse without schemas: nothing to schedule
    preview = _schedule_preview(names) if pipe else None
    asked = [str(x) for x in create or []]
    made: dict = {}
    if asked and isinstance(c.get("taken"), list):
        there = {t.lower() for t in c["taken"]}
        made = {"made": [x for x in asked if x.lower() in there], "not_made": [x for x in asked if x.lower() not in there]}
        lines = ([f"Made: {', '.join(made['made'])}."] if made["made"] else []) + \
                ([f"Not in Fabric yet: {', '.join(made['not_made'])}."] if made["not_made"] else [])
        made["lines"] = lines
    elif asked:
        made = {"confirmed": asked, "lines": [f"Confirmed: {', '.join(asked)}. Open in Fabric shows which were created."]}
    return {"say": "Done. What next?", **made,
            "actions": [{"kind": "link", "label": "Open in Fabric", "who": "builder", "tool": TOOL, "arguments": {},
                         "url": FABRIC_URL, "primary": True, "say": f"Open Fabric ({FABRIC_URL}).",
                         "ask": f"Open {c['workspace']} in Fabric."},
                        {**_call("Add a source", TOOL, {"workspace": c["workspace"], "step": "source"}),
                         "ask": f"Add another source in {c['workspace']}."}]
            + ([{"kind": "chat", "label": "Schedule it", "who": "builder", "tool": TOOL, "arguments": {},
                 "say": f"Schedule {pipe} daily at {preview['at']} {preview['time_zone']}; the model refreshes as its last step. Nothing is created yet.",
                 "ask": f"Schedule {pipe} to run every day.", "schedule": preview}] if pipe else [])}


def _create(c: dict, create: list | None, confirm: bool) -> dict:
    """Step 9: the creating calls with dry_run=false, only for names the dry run showed and only with confirm=true.
    SC1: the names are free in the workspace (build_names with its item names), the API for GraphQL and the ontology are
    offered unticked (`optional`), and without the item names no Create button is offered: nothing is overwritten."""
    names = build_names(c["source"], c["schema"], c.get("taken"), bool(c.get("flat")))
    by_name = {v: k for k, v in names.items()}
    asked = [str(x) for x in (create or [])]
    unknown = [x for x in asked if x not in by_name]
    if not asked or unknown or not confirm:
        # WB15 (item 11): never a dead end: the names are suggested and one button confirms them
        suggest = [x for x in asked if x in by_name] or [names[t] for t in suggested_tools(c)]
        confirm_args = {**_start_args(c, "create"), "create": suggest, "confirm": True}
        why = (f"Not in the dry run: {', '.join(unknown)}. " if unknown else "")
        optional = [{"tool": t, "name": names[t], "what": w} for t, _, w in builds(c) if t in OPTIONAL and names[t] not in suggest]
        moved = renamed_lines(c["source"], c["schema"], c.get("taken"), [by_name[x] for x in suggest] + [o["tool"] for o in optional],
                              bool(c.get("flat")))
        return {"needs_confirmation": True, "would_create": [{"tool": by_name[x], "name": x} for x in suggest],
                "suggested": suggest, **({"optional": optional} if optional else {}),
                **({"renamed": moved} if moved else {}),
                "say": f"{why}Confirm these names; then each gets its own Create button.",
                "then": ("The question for the user: \"Create " + ", ".join(asked or suggest) + " in " +
                         str(c["workspace"]) + "? Say yes to create exactly these.\" After a yes: start with "
                         "step=\"create\", create=[the names] and confirm=true."
                         + (" Also offered, if the user wants them: " + ", ".join(f"{o['name']} ({o['what']})" for o in optional)
                            + "." if optional else "")),
                "actions": [{**_call("Confirm these names", TOOL, confirm_args), "kind": "confirm", "primary": True,
                             "ask": "Yes, use the names " + ", ".join(suggest) + "."},
                            {**_call("Back to the dry run", TOOL, _start_args(c, "dry_run")), "secondary": True}]}
    ordered = [t for t, _, _ in builds(c) if names[t] in asked]
    if c.get("taken_error"):                     # SC1: a name may be taken: no Create from here, said plainly
        return {"needs_confirmation": True, "would_create": [{"tool": t, "name": names[t]} for t in ordered],
                "names_unread": c["taken_error"],
                "say": "I could not read the item names in this workspace, so I cannot promise these names are free. "
                       "Nothing is created from here.",
                "actions": [{**_call("Try again", TOOL, {**_start_args(c, "create"), "create": asked, "confirm": True}),
                             "primary": True},
                            {**_call("Back to the dry run", TOOL, _start_args(c, "dry_run")), "secondary": True}]}
    actions = []
    for t in ordered:
        if t == "create_report":                 # no dry run of it could run before the model existed: one now, first
            args = {"workspace": c["workspace"], "model": names["create_semantic_model"], "name": names[t]}
            actions.append(_call(f"Dry run: {names[t]} on {names['create_semantic_model']}, once the model exists",
                                 t, args, kind="dry_run"))
            continue
        args = {**_build_args(c, t), "name": names[t], "dry_run": False}
        actions.append(_call(f"Create {names[t]}", t, args, kind="create"))
    return {"confirmed_by_user": [names[t] for t in ordered],
            "say": "Confirmed. Each button creates one item in Fabric, on a second tap. Nothing is deleted.",
            "then": "The calls go in this order.",
            "actions": actions}


# ------------------------------------------------------------------ decisions (WB12, #66) -----------------------------

def _decided_line(d: dict, sample: bool = True) -> str:
    item = str(d.get("item") or "")
    if item.startswith(MATCH):                            # SM7: a match of two sources' customers
        how = {"accepted": "accepted; the next steps combine the sources on it",
               "rejected": "rejected; the sources stay apart"}.get(str(d.get("review")), "kept open; the sources stay apart")
        return f"Match {item[len(MATCH):].replace('>', f' {ARROW} ')}: {how}."
    m = item[4:] if item.startswith("rel:") else item
    m = m.replace(">", f" {ARROW} ")
    how = {"accepted": "accepted", "rejected": "rejected", "skipped": "skipped for now"}.get(str(d.get("review")), str(d.get("review")))
    # APPOL2: one colon after the link ("a → b: accepted; the next steps use this link."), not two
    use = {"accepted": "; the next steps use this link", "rejected": "; the next steps leave it out",
           "skipped": "; the next steps leave it out until you decide"}.get(str(d.get("review")), "")
    if not sample and d.get("review") == "skipped":
        # WB15 (G): a rejected link is now left out of every dry run and build on the path (flow_state.BUILD_TOOLS)
        use = "; kept open, decide it before you build"
    return f"{m}: {how}{use}."


# SM7 (COMBINE-SOURCES.md): a plan over several schemas whose party tables the match rules pair. Check says the counts
# in one line, Decide asks for the match with Accept and Reject (one tap; the flow state keeps it as a decision, like a
# link), and the dry run says what it combines. Nothing is joined on a match that is not accepted.
MATCH = "match:"


def _combine_check(out: dict, combine: dict | None, c: dict) -> None:
    """Check: the proposed match's counts as the first line, and the open decision counted in "N needs you"."""
    if not isinstance(combine, dict):
        return
    from .multi_schema import parts                       # AP2b: the schemas by name, as many as there are
    if combine.get("error"):
        names = parts(c.get("schema"))
        out.setdefault("lines", []).insert(0, f"The customers of the {len(names)} schemas ({_and(names)}) could not be "
                                              "counted, so nothing is combined.")
        out["combine_error"] = str(combine["error"])[:200]
        return
    prop = combine.get("proposed")
    if not prop:
        out.setdefault("lines", []).insert(0, f"No rule pairs the customers of {_and(combine.get('sources') or parts(c.get('schema')))}, "
                                              "so each is built apart.")
        return
    out.setdefault("lines", []).insert(0, prop["line"])
    out["match"] = {k: prop[k] for k in ("id", "rule", "line", "counts", "customers")}
    taken = {str(d.get("item")): str(d.get("review")) for d in c.get("decisions") or [] if isinstance(d, dict)}
    if prop["id"] not in taken and isinstance(out.get("counts"), dict):
        n = int(out["counts"].get("open_decisions") or 0) + 1
        out["counts"]["open_decisions"] = n
        head = str(out.get("say") or "").rsplit(", ", 1)[0]
        out["say"] = f"{head}, {n} {'needs' if n == 1 else 'need'} you."


def _and(names) -> str:
    """'a and b', 'a, b and c'."""
    names = [str(n) for n in names]
    return " and ".join(names) if len(names) < 3 else ", ".join(names[:-1]) + " and " + names[-1]


def _combine_decide(out: dict, actions: list, combine: dict | None, c: dict) -> None:
    """Decide: the match as a decision with its counted evidence, Accept and Reject (each one tap), first on the card."""
    if not isinstance(combine, dict) or not combine.get("proposed"):
        return
    prop = combine["proposed"]
    item = prop["id"]
    taken = {str(d.get("item")): str(d.get("review")) for d in c.get("decisions") or [] if isinstance(d, dict)}
    state = taken.get(item, "open")
    acts = []
    for review, label in (("accepted", "Accept the match"), ("rejected", "Keep them apart")):
        args = _with_decision(c, item, review, None)
        acts.append({"kind": "decide", "decision": review, "label": label, "who": "thinker", "tool": TOOL,
                     "arguments": args, "item": item, "say": f"{label} ({item[len(MATCH):]}) (start with {_shown(args)}).",
                     "ask": f"{label}: {prop['line']}"})
    x = {"item": item, "question": f"Are these the same customers? {prop['line']}", "evidence": list(prop["evidence"]),
         "state": state, "actions": acts, "rule": prop["rule"], "count": prop["line"]}
    found = out.setdefault("found", {"tool": "start", "summary": "", "decisions": []})
    found.setdefault("decisions", []).insert(0, {k: v for k, v in x.items() if k != "actions"})
    if state == "open":
        actions[:0] = acts
    else:
        other = [a for a in acts if a["decision"] != state]
        actions[:0] = [{**a, "label": "Change to " + ("Keep them apart" if a["decision"] == "rejected" else "Accept the match")}
                       for a in other]
    waiting = int(out.get("open_decisions") or 0) + (state == "open")
    out["open_decisions"] = waiting
    if state == "open":
        out["say"] = "The match needs you: are these the same customers?" if waiting == 1 else f"{waiting} decisions need you."
    elif not waiting:
        out["say"] = ("Match accepted. Next: the dry run over both sources." if state == "accepted"
                      else "Kept apart. Next: the dry run, each source on its own.")


def _with_decision(c: dict, item: str, review: str, link: dict | None) -> dict:
    """The start arguments after one more decision: the decision in plan.decisions (one per item, the last one kept),
    and an accepted link in plan.confirmed (review_plan's and validate_plan's own `confirmed`)."""
    decisions = [d for d in c.get("decisions") or [] if isinstance(d, dict) and d.get("item") != item]
    decisions.append({"item": item, "review": review, "reason": "decided on the start card"})
    confirmed = [x for x in c.get("confirmed") or [] if x != link]
    if review == "accepted" and link:
        confirmed.append(link)
    nc = {**c, "decisions": decisions, "confirmed": confirmed or None}
    return _start_args(nc, "decide")


def _evidence_lines(s: dict) -> list[str]:
    """The counted evidence under a question: the share of values found in the target and the distinct values."""
    ev = s.get("evidence") or {}
    n, m = int(ev.get("rows_with_value") or 0), int(ev.get("matched") or 0)
    if not n:
        return []
    tgt = f"{s['target']}.{'+'.join(s.get('target_cols') or [])}"
    out = [f"{m} of {n} {s['table']}.{s['column']} values found in {tgt} ({round(100 * m / n)}%)."]
    if ev.get("distinct_values") is not None:
        out.append(f"{ev['distinct_values']} distinct values.")
    ru = s.get("runner_up") or {}
    if ru.get("rows_with_value"):
        out.append(f"The next candidate, {ru['target']}: {ru['matched']} of {ru['rows_with_value']} found.")
    return out


def open_decisions(suggestions: list[dict], c: dict) -> list[dict]:
    """Each column no naming rule linked, as a decision with its question, its evidence and its Accept, Reject and Skip
    buttons (each calls start again with the decision in plan.decisions)."""
    taken = {str(d.get("item")): str(d.get("review")) for d in c.get("decisions") or [] if isinstance(d, dict)}
    out = []
    for s in suggestions:
        item = f"rel:{s['table']}.{s['column']}>{s['target']}"
        link = s.get("confirmed")
        q = (f"Does {s['table']}.{s['column']} point at {s['target']}? {s['table']}.{s['column']} is not named after "
             f"any table, so no naming rule linked it.")
        acts = []
        for review, label in (("accepted", "Accept"), ("rejected", "Reject"), ("skipped", "Skip for now")):
            args = _with_decision(c, item, review, link)
            acts.append({"kind": "decide", "decision": review, "label": f"{label}", "who": "thinker", "tool": TOOL,
                         "arguments": args, "item": item,
                         "say": f"{label} {s['table']}.{s['column']} {ARROW} {s['target']} (start with {_shown(args)}).",
                         "ask": f"{label}: {s['table']}.{s['column']} points at {s['target']}."
                         if review == "accepted" else f"{label}: {s['table']}.{s['column']} {ARROW} {s['target']}."})
        ev = s.get("evidence") or {}
        n, m = int(ev.get("rows_with_value") or 0), int(ev.get("matched") or 0)
        out.append({"item": item, "question": q, "evidence": _evidence_lines(s), "state": taken.get(item, "open"),
                    "actions": acts, **({"count": f"{m} of {n} found ({round(100 * m / n)}%)."} if n else {})})
    return out


def start_map(tables: list[dict], rels: list[dict], open_ids: set[str], taken: dict[str, str]) -> dict:
    """WB13 (#71): the start card's map: every table with its key, every link with its rule and its state for the
    person: accepted (a decision, or a link the names prove), open (it waits for a decision) or rejected. Drawn small
    first (mcp_apps_pictures.mini_map) when there are more than six tables."""
    from . import mcp_apps_pictures as pictures
    out_rels = []
    for r in rels:
        rid = "rel:" + r["id"]
        state = taken.get(rid) or ("open" if rid in open_ids else r.get("review") or "proposed")
        out_rels.append({**r, "review": {"skipped": "open"}.get(state, state)})
    m = {"tables": tables, "relationships": out_rels, "checked": any(r.get("state") not in (None, "not_checked") for r in rels),
         "reviewed": True, "rules": rule_words(r.get("rule") for r in rels)}
    small = pictures.mini_map(m)
    return {"map": m, **({"map_mini": small} if small else {})}


def _review_summary(review: dict) -> str:
    from . import review as _review
    return _review.summary(review)


def review_decisions(review: dict, c: dict) -> list[dict]:
    """WB13 (#66): step 6 on your own data. The items review_plan's rule says wait for a person (review.needs_decision:
    a failed or stale check, a weaker rule, an item left open), each with review_plan's own evidence (the item's
    check counts) and its Accept, Reject and Skip buttons. A link with rows that point at nothing is accepted "with
    quarantine": the silver notebook puts those rows in krusgraph_quarantine with the reason. Each button calls start
    again with the decision in plan.decisions (and an accepted link in plan.confirmed); nothing is written to Fabric."""
    from . import review as _review
    taken = {str(d.get("item")): str(d.get("review")) for d in c.get("decisions") or [] if isinstance(d, dict)}
    out = []
    for it in _review.open_decisions(review, include=set(taken)):
        item = it["id"]
        failed = (it.get("check") or {}).get("status") == "failed"
        link = {"source": it["source"], "source_cols": list(it["columns"]), "target": it["target"],
                "target_cols": list(it.get("target_columns") or [])}
        what = f"{it['source']}.{'+'.join(it['columns'])} {ARROW} {it['target']}"
        q = f"Is {what} right? {_review.why_decide(it)}"
        acts = []
        labels = (("accepted", "Accept with quarantine" if failed else "Accept"), ("rejected", "Reject"), ("skipped", "Skip for now"))
        for review_, label in labels:
            args = _with_decision(c, item, review_, link)
            acts.append({"kind": "decide", "decision": review_, "label": label, "who": "thinker", "tool": TOOL,
                         "arguments": args, "item": item,
                         "say": f"{label} {what} (start with {_shown(args)}).",
                         "ask": f"{label}: {what}."})
        ev = _review.decision_evidence(it)
        r = (it.get("check") or {}).get("result") or {}
        n, o = int(r.get("rows_with_value") or 0), int(r.get("orphans") or 0)
        count = f"{n - o} of {n} found ({round(100 * (n - o) / n)}%)." if n and "rows_with_value" in r else ""
        if failed:
            ev.append("Accept with quarantine keeps the link; the silver step puts the rows that point at nothing in "
                      "quarantine with the reason, so nothing is lost.")
        out.append({"item": item, "question": q, "evidence": ev, "state": taken.get(item, "open"), "actions": acts,
                    **({"count": count} if count else {}),
                    "rule": it.get("rule"), "check": (it.get("check") or {}).get("status", "not_checked")})
    return out


# ------------------------------------------------------------------ the synthetic shop ---------------------------------

_PROOF: dict = {}


_COUNTED: dict = {}


def _sample_counted() -> dict:
    """validate_plan's counts on seed.py's rows of the synthetic shop, once: what sample_proof's tiles and the sample
    map's links say (APFIX1: one count for both)."""
    if not _COUNTED:
        from . import demo, evidence
        from .infer import plan
        from .seed import schema
        _COUNTED.update(evidence.validate(plan(schema("shop"), keys=demo.DEMO_KEYS), demo._demo_db(), max_items=200))
    return _COUNTED


def _sample_link_counts(rels: list[dict]) -> list[dict]:
    """APFIX1: the sample map's links with what the check counted on the shop's rows, as the map on your own data has
    them (mcp_apps_pictures.map_from_review): state passed or failed with orphans and rows_with_value. A link the check
    did not count (the proposed one, which waits for a decision) stays not_checked: the map draws it, the counts leave
    it out, so the map's links and the Check's "6 of 6 links hold" say the same."""
    counted = {(r["source"], tuple(c.lower() for c in r["columns"]), r["target"]): r
               for r in _sample_counted()["relationships"]}
    out = []
    for r in rels:
        k = counted.get((r["source"], tuple(c.lower() for c in r["source_cols"]), r["target"]))
        if k is None:
            out.append({**r, "state": "not_checked"})
        else:
            out.append({**r, "state": "passed" if not k.get("orphans") else "failed",
                        "orphans": k.get("orphans"), "rows_with_value": k.get("rows_with_value")})
    return out


def sample_proof() -> dict:
    """WB12 (#70): what the check proved on the synthetic shop, as the Fabric item's proof tiles say it (ProofStrip in
    workload/.../NextStepsView.tsx): rows counted, keys unique, links holding, orphans, duplicate keys, and the grain
    line of the first link whose table has more rows than the one it points at. Counted on seed.py's rows."""
    if _PROOF:
        return _PROOF
    from .number_words import count
    v = _sample_counted()
    keys, rels = v["keys"], v["relationships"]
    rows = sum(int(k.get("rows") or 0) for k in keys)
    unique = [k for k in keys if k.get("nulls") == 0 and k.get("distinct") == k.get("rows")]
    held = [r for r in rels if r.get("orphans") == 0]
    orphans = sum(int(r.get("orphans") or 0) for r in rels)
    dups = sum(max(0, int(k.get("rows") or 0) - int(k.get("nulls") or 0) - int(k.get("distinct") or 0)) for k in keys)
    by = {k["table"]: int(k.get("rows") or 0) for k in keys}
    grain = ""
    key_cols = {k["table"]: {c.lower() for c in k.get("columns") or []} for k in keys}
    # the item's grain line: a line table over its header first (order_items over orders), then any other link
    held = sorted(held, key=lambda r: 0 if {c.lower() for c in r.get("columns") or r.get("source_cols") or []}
                  <= key_cols.get(r.get("source"), set()) else 1)
    for r in held:
        child, parent = r.get("source"), r.get("target")
        cr, pr = by.get(child, 0), by.get(parent, 0)
        if pr > 0 and cr > pr:
            ratio = round(cr / pr, 1)
            grain = (f"{count(cr)} {child} rows over {count(pr)} {parent} rows: an amount on {parent} summed over {child} "
                     f"would count each {parent} row {ratio}× on average. Sum {child} per {parent} row first.")
            break
    _PROOF.update({"rows": rows, "keys_unique": len(unique), "keys": len(keys), "links_holding": len(held),
                   "links": len(rels), "orphans": orphans, "duplicates": dups, "grain": grain,
                   "tiles": [[count(rows), "rows counted"], [f"{len(unique)} of {len(keys)}", "keys unique"],
                             [f"{len(held)} of {len(rels)}", "links holding"],
                             [count(orphans), "orphan" if orphans == 1 else "orphans"],
                             [count(dups), "duplicate key" if dups == 1 else "duplicate keys"]]})
    return _PROOF


def _singular(t: str) -> str:
    return t[:-3] + "y" if t.endswith("ies") else t[:-1] if t.endswith("s") and not t.endswith("ss") else t


def doubled_lines(findings: list[dict]) -> tuple[list[str], list[str]]:
    """WB12 (#67): each doubled total with its sums formatted (number_words), the factor, and one plain sentence."""
    from .number_words import amount, factor
    lines, advice = [], []
    for x in findings:
        sums = x.get("sums") or {}
        over, once = sums.get("summed_over_lines"), sums.get("summed_per_header")
        f = factor(over, once)
        lines.append(f"{x['table']}.{x['column']} summed over the joined {x['joined_with']} rows: {amount(over)}; "
                     f"once per {x['table']} row: {amount(once)}" + (f" ({f})." if f else "."))
        one = _singular(str(x["table"]))
        advice.append(f"A sum of {x['column']} after joining {x['joined_with']} counts each {one} once per "
                      f"{x['joined_with']} row; sum per {one} first.")
    return lines, advice


SAMPLE_SAY = {
    "decide": "Nothing needs your decision on the shop.",
    "dry_run": "Dry run: see every item on the shop before anything is written.",
    "create": "This is the sample, so nothing is created. Try it on your own data.",
}


def _sample(step: str | None, c: dict | None = None, run: bool = False) -> dict:
    """The same path on the synthetic shop (demo.py: the engine's output on seed.py's shop). Nothing in Fabric is read
    or created; each step shows what the tool answered on the shop, and `after` moves on. WB12: the decisions made on
    step 3 (plan.decisions, plan.confirmed) travel with `after` into steps 4-5. SM2: the dry run has the same button as
    on your own data ("Dry run everything"); on the sample it is the start call with confirm=true on step dry_run, and
    its answer is the three dry runs, one line each."""
    from . import demo
    c = {"sample": True, **(c or {})}
    p = demo.demo_plan()
    now = current(step, c)
    if now == "done":
        now = "create"
    key = STAGE[now]
    _, title, does, tool = BY_KEY[key]
    n = KEYS.index(key) + 1
    d = p["drafts"]["as_is"]
    found: dict = {}
    actions: list[dict] = []
    decisions = open_decisions(p["suggestions"], c) if p["suggestions"] else []
    waiting = [x for x in decisions if x["state"] == "open"]
    lines: list[str] = []
    if now == "check":
        proof = sample_proof()
        f = [x for x in d["fixes"]["findings"] if x.get("sums")]
        doubled, advice = doubled_lines(f)
        found = {"tool": "plan_backend", "summary": p["summary"].splitlines()[0],
                 "links": [f"{r['source']}.{'+'.join(r['source_cols'])} {ARROW} {r['target']} ({r['rule']})" for r in p["relationships"]],
                 "rules": rule_words(r["rule"] for r in p["relationships"]),
                 "no_key": p["keyless"], "proof": proof, "doubled": doubled, "advice": advice,
                 "check": d["validation"]["summary"],
                 # F1 B4, START3: the sample's plan is made from the names alone (demo.demo_plan, no rows read); the hosted
                 # plan (server._hosted_plan) also counts, and applies the R5 link where the rows support it
                 "note": ("This sample plan reads the names only. On your own data the plan also counts columns like "
                          "orders.ship_to_id against the rows and applies that link (rule R5) when the rows support it; "
                          "otherwise it stays proposed, not applied. The sample asks you about it in step 3.")}
        need = f"{len(waiting)} {'needs' if len(waiting) == 1 else 'need'} you" if waiting else "nothing needs you"
        lines = [f"{len(p['tables'])} tables, {len(p['relationships'])} links, {need}.",
                 f"{proof['links_holding']} of {proof['links']} links hold.",
                 (f"{len(f)} {'amount' if len(f) == 1 else 'amounts'} would count twice." if f else "No total counts twice.")]
        lines += products_line(sample_products(), found)                 # DP2: the same line as on your own data
    elif now == "decide":
        first = decisions[0] if decisions else None
        found = {"tool": "review_plan", "decisions": [{k: v for k, v in x.items() if k != "actions"} for x in decisions],
                 "question": (first["question"] + " Accept or reject.") if first else "Nothing needs a decision on the shop."}
        for x in decisions:
            if x["state"] == "open":
                actions += x["actions"]
            else:                                    # answered: one button to change it
                other = [a for a in x["actions"] if a["decision"] != x["state"] and a["decision"] != "skipped"]
                actions += [{**a, "kind": "decide", "label": "Change to " + ("Reject" if a["decision"] == "rejected" else "Accept")}
                            for a in other[:1]]
    elif now == "dry_run":
        names = build_names("shop", "shop")
        found = {"would_build": [{"tool": t, "name": names[t], "what": w} for t, _, w in BUILDS], "data_flow": list(FLOW)}
        if run:                                          # the three dry runs on the shop, one line each
            rels = len(p["relationships"]) + sum(1 for x in decisions if x["state"] == "accepted")
            found["dry_runs"] = [
                {"name": names["create_pipeline"], "line": f"{len(p['tables'])} silver tables, gold views, then the check."},
                {"name": names["create_semantic_model"], "line": f"{len(p['tables'])} tables, {rels} relationships."},
                {"name": names["create_data_agent"], "line": f"{len(p['tables'])} tables, the plan as instructions."}]
            lines = [f"\u2713 {x['name']}" for x in found["dry_runs"]]
        else:
            args = _start_args(c, "dry_run")
            actions.append({"kind": "dry_run_all", "label": "Dry run everything", "who": "builder", "tool": TOOL,
                            "arguments": {**args, "confirm": True}, "primary": True,
                            "say": f"Dry run everything on the sample (start with {_shown({**args, 'confirm': True})}).",
                            "ask": "Dry run everything on the synthetic shop."})
    elif now == "create":
        found = {"note": "This is the synthetic shop: nothing can be created here. Start on your own data to run the same "
                         "path on your Fabric workspace, or look at the dry run again."}
        actions.append({"kind": "call", "label": "Start on my data", "who": "onto", "tool": TOOL, "arguments": {},
                        "primary": True, "say": "Start on my data (start with no arguments; it lists my workspaces).",
                        "ask": "Start Krusgraph on my own Fabric data."})
        back = _start_args(c, "dry_run")
        actions.append({"kind": "call", "label": "Show the dry run again", "who": "onto", "tool": TOOL, "arguments": back,
                        "secondary": True,
                        "say": f"Show the dry run again (start with {_shown(back)}).", "ask": "Show the dry run again."})
    if c.get("decisions") and now in ("dry_run", "create"):
        found["decided"] = [_decided_line(x) for x in c["decisions"] if isinstance(x, dict)]
    pic = {}
    if now in ("check", "decide"):                       # WB13 (#71): the small map of the shop
        taken = {str(x.get("item")): str(x.get("review")) for x in c.get("decisions") or [] if isinstance(x, dict)}
        tables = [{"name": t["name"], "key": list(t.get("key") or []), "key_rule": t.get("key_rule") or "K3",
                   "columns": len(t.get("columns") or [])} for t in p["tables"]]
        rels = [{"id": f"{r['source']}.{'+'.join(r['source_cols'])}>{r['target']}", "source": r["source"],
                 "source_cols": list(r["source_cols"]), "target": r["target"], "target_cols": list(r["target_cols"]),
                 "rule": r["rule"], "review": "accepted"} for r in p["relationships"]]
        for x in decisions:                              # the open suggestion is a link too, dashed until accepted
            src, _, tgt = x["item"][4:].partition(">")
            t, _, col = src.partition(".")
            sug = next((s_ for s_ in p["suggestions"] if s_["table"] == t and s_["column"] == col), {})
            rels.append({"id": f"{t}.{col}>{tgt}", "source": t, "source_cols": [col], "target": tgt,
                         "target_cols": list(sug.get("target_cols") or []), "rule": "R5", "review": "proposed"})
        pic = start_map(tables, _sample_link_counts(rels), {x["item"] for x in decisions if x["state"] == "open"}, taken)
    nxt = _next_key(now)
    out = {"flow": PROMPT_TITLE, "sample": True, "step": {"n": n, "of": len(STEPS), "key": key, "title": title, "does": does,
                                                         "short": SHORT[key]}, "stage": now, "who": WHO[key],
           "path": _path(key, sample=True), "found": found,
           "note": "Synthetic shop sample (fabric_backend/seed.py): no Fabric is read and nothing is created.",
           "actions": actions, **({"lines": lines} if lines else {}), **pic}
    out["skipped"] = {"steps": [x["n"] for x in out["path"] if x["state"] == "skipped"], "line": SKIPPED_LINE}  # APPGAP3 (d7)
    out["done_line"] = _finished(out["path"])
    # SM1: each sample step says its own sentence, as on your own data. Without one the card fell back to the coach's
    # line, which on the sample is the step before's.
    out["say"] = SAMPLE_SAY.get(now, "")
    if now == "check":                                   # SM2: the first line is the sentence; the others under it
        out["say"], out["lines"] = lines[0], lines[1:]
    if now == "dry_run":                                 # BL54: the same two lines as on your own data
        out["access"], out["contract"] = _access_line(), _contract_line()
    if now == "dry_run" and run:
        out["say"] = "Dry run done on the shop. Nothing was created."
    if now == "decide" and decisions:
        out["say"] = (("One link needs you." if len(waiting) == 1 else f"{len(waiting)} links need you.") if waiting
                      else "Every decision is answered. Go on to the dry run.")
    _honest(out, now == "check")
    if nxt and now != "create":
        args = _start_args(c, nxt)
        out["after"] = {"tool": TOOL, "arguments": args, "label": f"Next: {SHORT[STAGE[nxt]]}",
                        "say": f"Next step (start with {_shown(args)}).", "ask": f"Next: {SHORT[STAGE[nxt]]}."}
        if (now == "decide" and waiting) or (now == "dry_run" and not run):   # the step's own buttons come first
            out["after"]["secondary"] = True
            if now == "decide":
                out["after"]["why"] = "Next leaves the open decision open."
        out["actions"].append({"kind": "next", "label": out["after"]["label"], "who": "onto", "tool": TOOL,
                               "arguments": args, "say": out["after"]["say"], "ask": out["after"]["ask"],
                               **({"secondary": True} if out["after"].get("secondary") else {})})
    out["summary"] = f"Step {n} of {len(STEPS)} on the synthetic shop: {title}."
    return out


YES = ("yes", "y", "true", "1", "sample", "ja", "on")
NO = ("", "no", "n", "false", "0", "off", "nej")


def wants_sample(answer) -> bool:
    """WB12 (#75): the prompt's field: yes/true (and the like) for the sample; empty, no or false for your own data.
    Anything else is read as your own data, the path that asks before it reads anything."""
    return str(answer if answer is not None else "").strip().lower().rstrip(".!") in YES


def prompt_text(sample: bool = False) -> str:
    """The `start` prompt's user message (prompts/get)."""
    if sample:
        return ("Start Krusgraph on the synthetic shop sample (the start tool with sample=true) and lead me through "
                "each step, one at a time.")
    return ("Start Krusgraph (the start tool) and lead me through it one step at a time: my data (workspace, source "
            "and schema), the check (the map, the rows and the doubled totals), my decisions and a dry run of what "
            "would be built. Create nothing unless I confirm the names after the dry run.")
