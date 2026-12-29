"""SUPA1: run what /check's PostgreSQL panel writes on a real PostgreSQL server, and record its answers.

    python tools/check_postgres_live.py            # run and compare with tests/fixtures/supa1/
    python tools/check_postgres_live.py --record   # run and write the recordings again

It makes a server of its own in a temporary directory (a Unix socket only, no port), fills it with the invented shop in
tests/fixtures/supa1/shop.sql, runs both queries, the queries that list broken rows and the proposed SQL, and stops
and removes the server. It connects to no other database. CI has no PostgreSQL server: tests/test_supa1_check_postgres.py
reads the recordings, and compares the hash of the SQL written today with the hash of the SQL that was run.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
FIX = ROOT / "tests" / "fixtures" / "supa1"


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _bin() -> Path:
    found = sorted(Path("/usr/lib/postgresql").glob("*/bin/initdb"), key=lambda p: int(p.parts[-3]))
    initdb = found[-1] if found else shutil.which("initdb")
    if not initdb:
        raise SystemExit("no PostgreSQL server is installed here (initdb was not found)")
    return Path(initdb).parent


@contextlib.contextmanager
def server():
    """A throwaway server; yields run(sql) -> psql's unaligned output. Stopped and removed at the end."""
    b, who = _bin(), {}
    if os.geteuid() == 0:                                               # PostgreSQL refuses to run as root
        import pwd
        p = pwd.getpwnam("postgres")
        who = {"user": p.pw_uid, "group": p.pw_gid}
    with tempfile.TemporaryDirectory(prefix="supa1-", dir="/tmp") as d:
        if who:
            os.chown(d, who["user"], who["group"])

        def go(*a):
            subprocess.run([str(x) for x in a], check=True, stdout=subprocess.DEVNULL, timeout=120, cwd="/", **who)

        def run(sql: str) -> str:
            r = subprocess.run([str(b / "psql"), "-h", d, "-U", "postgres", "-X", "-q", "-A", "-t", "-v", "ON_ERROR_STOP=1"],
                               input=sql, capture_output=True, text=True, timeout=300)
            if r.returncode:
                raise SystemExit(f"psql: {r.stderr}")
            return r.stdout
        go(b / "initdb", "-D", f"{d}/data", "-U", "postgres", "-A", "trust", "-E", "UTF8", "--no-sync")
        go(b / "pg_ctl", "-D", f"{d}/data", "-o", f"-c listen_addresses='' -c unix_socket_directories={d}", "-l", f"{d}/log", "-w", "start")
        try:
            yield run
        finally:
            go(b / "pg_ctl", "-D", f"{d}/data", "-m", "immediate", "-w", "stop")


def live() -> dict[str, str]:
    """{file name: content} of the recordings, from a run on a server of its own."""
    from fabric_backend import check_postgres as C

    def ask(**a):
        r = C.answer(a)
        if not r["ok"]:
            raise SystemExit(r["says"])
        return r
    rows = "SELECT count(*), sum(id) FROM orders"
    with server() as run:
        run((FIX / "shop.sql").read_text(encoding="utf-8"))
        first = C.export_sql()
        export = json.dumps(json.loads(run(first)), indent=1) + "\n"
        second = ask(step="count", text=export, chosen=[c["id"] for c in ask(step="map", text=export)["count"]])["sql"]
        counts = run(second).strip() + "\n"
        r = ask(step="result", text=export, counts=counts)
        ran = {"server": run("SHOW server_version").strip(), "first_query": sha(first), "counting_query": sha(second),
               "broken_rows": {x["what"]: {"sql": sha(x["sql"]), "rows": run(x["sql"]).strip().splitlines()} for x in r["look"]},
               "add": sha(r["add"]), "validate": sha(r["validate"]), "orders_before": run(rows).strip()}
        run(r["add"])
        run(r["validate"])
        ran |= {"orders_after": run(rows).strip(), "constraints_not_validated": int(run("SELECT count(*) FROM pg_constraint WHERE NOT convalidated"))}
        after = json.dumps(json.loads(run(first)), indent=1) + "\n"
    return {"export.json": export, "counts.txt": counts, "after.json": after, "run.json": json.dumps(ran, indent=1) + "\n"}


def main(argv: list[str]) -> int:
    got = live()
    if "--record" in argv:
        for name, text in got.items():
            (FIX / name).write_text(text, encoding="utf-8")
        print("recorded: " + ", ".join(got) + f" on PostgreSQL {json.loads(got['run.json'])['server']}")
        return 0
    import re

    def same(text: str) -> str:                                         # when it ran and on which version may differ
        return re.sub(r'\|at=\d+\||\|version=\d+\||"server(?:_version)?": "[^"]*"', "", text)
    bad = [n for n, text in got.items() if same(text) != same((FIX / n).read_text(encoding="utf-8"))]
    print("differs from the recording: " + ", ".join(bad) if bad else f"as recorded, on PostgreSQL {json.loads(got['run.json'])['server']}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
