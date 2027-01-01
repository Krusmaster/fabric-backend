"""SYSPAGE1: the repository's system pages and the table in docs/SYSTEMS.md, written from the site's sources.

One file per system, fabric_backend/page_templates/systems/<slug>.md, is the text of both the page on the site
(/docs/systems/<slug>, fabric_backend/system_pages.py) and the page in the repository (docs/systems/<NAME>.md).

    python3 tools/system_pages.py             write docs/systems/*.md and the table in docs/SYSTEMS.md
    python3 tools/system_pages.py --check     exit 1 when one of them differs, or a page has no source file
    python3 tools/system_pages.py --fill SLUG run a page's examples and write their answers into its source file

A page's examples are fenced blocks: ```csv NAME is a file (NAME is a path such as data/orders.csv), ```bash a krusgraph
command run beside those files, ```json plan_backend the `keys` and `confirmed` arguments of plan_backend on the same
files, ```json ingest_plan_draft the arguments of that tool with the page's switches on, and the ```text block after each
the answer (for the two tools: the lines that matter, not the whole JSON). tests/test_syspage1_system_pages.py runs them all and compares. A line
with only an ellipsis (…) in the answer stands for lines left out. Nothing here uses the network.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import re
import shlex
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from fabric_backend import system_pages as sp                                                    # noqa: E402

REPO_DIR = ROOT / "docs" / "systems"
OVERVIEW = ROOT / "docs" / "SYSTEMS.md"
START, END = "<!-- systems:start (written by tools/system_pages.py) -->", "<!-- systems:end -->"
BLOB = "https://github.com/Krusmaster/fabric-backend/blob/main/"
SITE = "https://krusgraph.com"
REFRESH = "python3 tools/system_pages.py"


def _repo_links(text: str, up: str) -> str:
    """The site's links as the repository's: a system page to its file, a file on GitHub to a relative path, and any
    other page of the site to its full address. `up` is the way from the written file to docs/."""
    repo = {s["path"]: s["repo"] for s in sp.systems()}
    text = re.sub(r"\]\((/docs/systems/[a-z0-9-]+)\)", lambda m: f"]({up}systems/{repo[m.group(1)]})", text)
    text = text.replace(f"]({BLOB}docs/", f"]({up}").replace(f"]({BLOB}", f"]({up}../")
    return re.sub(r"\]\((/[^)]*)\)", rf"]({SITE}\1)", text)


def mermaid(s: dict) -> str:
    steps = sp.flow_steps(s)
    boxes = [steps[0][0], steps[1][0], f"OneLake: {steps[2][1]}", "Krusgraph: plan, check, decisions",
             "Fabric items: API for GraphQL, semantic model, report, Fabric IQ ontology, views, notebooks, data agent"]
    names = "SPLKI"
    lines = [f'  S["{boxes[0]}"] --> P["{boxes[1]}"]'] + [f'  {names[i - 1]} --> {names[i]}["{boxes[i]}"]' for i in (2, 3, 4)]
    return "```mermaid\nflowchart LR\n" + "\n".join(lines) + "\n```"


def repo_page(s: dict) -> str:
    kind = dict(sp.KINDS)[s["kind"]]
    rest = re.sub(r"^#### ", "## ", sp.named_files(s["body"][len(s["intro"]):].strip("\n")), flags=re.M)
    text = (f"<!-- written by tools/system_pages.py from fabric_backend/page_templates/systems/{s['slug']}.md: edit that file -->\n"
            f"# {s['name']}\n\n{s['intro']}\n\n"
            f"**Kind:** {kind}. **Keys:** {s['keys']}. **Switch:** {s['switch']}.\n\n"
            f"One page of [the systems overview](../SYSTEMS.md); the same page is on the site at "
            f"[krusgraph.com{s['path']}]({SITE}{s['path']}).\n\n"
            f"## {sp.FLOW_PART}\n\n{mermaid(s)}\n\n{rest}\n")
    text = re.sub(r"\{\{#IF CHECK_[A-Z]+\}\}|\{\{/IF\}\}", "", text)          # CHKSRC1: the repository has the text about a switch also when it is off
    return _repo_links(text.replace("{{PRODUCT}}", "Krusgraph"), "../").replace("](../systems/", "](")


def overview(text: str) -> str:
    """docs/SYSTEMS.md with its table written again between the two marks."""
    a, rest = text.split(START, 1)
    _old, b = rest.split(END, 1)
    table = sp.table_md("###", lambda s: f"systems/{s['repo']}").replace("{{PRODUCT}}", "Krusgraph")
    return f"{a}{START}\n\n{_repo_links(table, '')}\n\n{END}{b}"


def wanted() -> dict[Path, str]:
    out = {REPO_DIR / s["repo"]: repo_page(s) for s in sp.systems()}
    out[OVERVIEW] = overview(OVERVIEW.read_text(encoding="utf-8"))
    return out


def differs() -> list[str]:
    want = wanted()
    wrong = [f"{p.relative_to(ROOT)} differs from its source" for p, t in want.items()
             if not p.exists() or p.read_text(encoding="utf-8") != t]
    return wrong + [f"{p.relative_to(ROOT)} has no source file in fabric_backend/page_templates/systems"
                    for p in sorted(REPO_DIR.glob("*.md")) if p not in want]


# ---------------------------------------------------------------- the examples ------------------------------------------

def blocks(body: str) -> list[tuple[str, str]]:
    """(info string, text) of each fenced block."""
    return [(i.strip(), t.rstrip("\n")) for i, t in re.findall(r"^```([^\n]*)\n(.*?)^```$", body, flags=re.M | re.S)]


@contextlib.contextmanager
def _switches(names):
    """Only these KRUSGRAPH_ switches on while the block runs."""
    keep = {k: v for k, v in os.environ.items() if k.startswith("KRUSGRAPH_")}
    for k in keep:
        del os.environ[k]
    os.environ.update({k: "1" for k in names})
    try:
        yield
    finally:
        for k in names:
            os.environ.pop(k, None)
        os.environ.update(keep)


def _cli(command: str) -> str:
    """One `krusgraph ...` line, with the switches written before it (NAME=1 krusgraph ...), run in this process."""
    from fabric_backend import krusgraph_cli
    words = shlex.split(command)
    env = []
    while words and re.fullmatch(r"KRUSGRAPH_[A-Z0-9_]+=1", words[0]):
        env.append(words.pop(0).split("=")[0])
    if not words or words[0] != "krusgraph":
        raise ValueError(f"an example runs krusgraph, not {command!r}")
    out = io.StringIO()
    with _switches(env), contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        krusgraph_cli.main(words[1:])
    return out.getvalue().rstrip("\n")


def _plan_backend(args: dict, files: list[str]) -> str:
    """The keys and links plan_backend's engine gives for the same files with the page's `keys` and `confirmed`."""
    from fabric_backend import infer
    from fabric_backend.platforms import local
    if set(args) - {"keys", "confirmed"}:
        raise ValueError("only keys and confirmed are shown")
    folder = files[0].split("/")[0] if "/" in files[0] else ""
    src = local.folder_source(Path(folder), "data") if folder else local.columns_source(Path(files[0]), "dbo")
    p = infer.plan(src.schema, execute=src.execute if src.has_data else None, **args)
    lines = [p.summary().splitlines()[0]]
    lines += [f"  key {t}({', '.join(k)})  [{p.label(r, t)}]" for t, (k, r) in p.keys.items()]
    lines += [f"  {r.source}.{'+'.join(r.source_cols)} -> {r.target}.{'+'.join(r.target_cols)}  [{p.label(r.rule, r.source)}]"
              for r in p.relationships]
    return "\n".join(lines)


def _ingest_plan(args: dict, switches: list[str]) -> str:
    """The route, the tables and the questions ingest_plan_draft gives, with the page's switches on."""
    from fabric_backend import ingest_plan
    with _switches(switches):
        p = ingest_plan.build(**args)
    lines = []
    for x in p["systems"]:
        lines.append(f"{x['system']}: route {x['route']['rule']}, {x['route']['what']}")
        lines += [f"  table {o['object']}" for o in x["objects"]]
        lines += [f"  question: {q}" for q in x["questions"]]
    return "\n".join(lines)


def run(s: dict) -> list[tuple[str, str, str]]:
    """(the call, what it answers, what the page shows) for each example of a page, run in an empty folder."""
    found, done, here = blocks(s["body"]), [], os.getcwd()
    with tempfile.TemporaryDirectory() as tmp:
        os.chdir(tmp)
        try:
            files = []
            for n, (info, text) in enumerate(found):
                lang, _, name = info.partition(" ")
                if lang == "csv":
                    path = Path(name)
                    if not name or path.is_absolute() or ".." in path.parts:
                        raise ValueError(f"a csv block names its file: {info!r}")
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(text + "\n", encoding="utf-8")
                    files.append(name)
                elif lang == "bash" or info in ("json plan_backend", "json ingest_plan_draft"):
                    got = (_cli(text) if lang == "bash" else _plan_backend(json.loads(text), files) if name == "plan_backend"
                           else _ingest_plan(json.loads(text), re.findall(r"KRUSGRAPH_\w+", s["switch"])))
                    got = got.replace(os.path.realpath(tmp) + os.sep, "")
                    shown = found[n + 1] if n + 1 < len(found) else ("", "")
                    done.append((text, got, shown[1] if shown[0] == "text" else ""))
        finally:
            os.chdir(here)
    return done


def same(got: str, shown: str) -> bool:
    """The page shows the answer whole, or with … on a line of its own where lines are left out."""
    if not shown:
        return False
    line = r"[^\n]*\n"
    want = "".join(rf"(?:{line})*?" if x == "…" else re.escape(x) + r"\n" for x in shown.splitlines())
    return re.fullmatch(want, got + "\n") is not None


def fill(s: dict) -> str:
    """The source file's text with each example's answer written again (an answer with … is left as it is)."""
    path = sp.DIR / f"{s['slug']}.md"
    text = path.read_text(encoding="utf-8")
    for call, got, shown in run(s):
        if not same(got, shown) and "…" not in shown.splitlines():
            old = f"{call}\n```"
            a = text.index(old) + len(old)
            b = text.index("```text\n", a) + len("```text\n")
            text = text[:b] + got + "\n" + text[text.index("```", b):]
    return text


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true", help="compare with the files instead of writing them")
    ap.add_argument("--fill", metavar="SLUG", help="run one page's examples and write their answers into its source")
    a = ap.parse_args(argv)
    if a.fill:
        s = next(x for x in sp.systems() if x["slug"] == a.fill)
        (sp.DIR / f"{a.fill}.md").write_text(fill(s), encoding="utf-8")
        sp.systems.cache_clear()
    wrong = differs()
    if a.check:
        print("\n".join(wrong + ([f"Refresh with: {REFRESH}"] if wrong else [f"{len(sp.systems())} systems, up to date"])))
        return 1 if wrong else 0
    want = wanted()
    for p, t in want.items():
        p.write_text(t, encoding="utf-8")
    print(f"wrote {len(want) - 1} pages in {REPO_DIR.relative_to(ROOT)} and the table in {OVERVIEW.relative_to(ROOT)}")
    for w in (left := differs()):
        print(w)
    return 1 if left else 0


if __name__ == "__main__":
    sys.exit(main())
