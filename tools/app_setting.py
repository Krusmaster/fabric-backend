#!/usr/bin/env python3
"""Round ENV1 (17 December 2026): the checks behind .github/workflows/app-setting.yml, which sets one plain
environment variable on the running container app from GitHub (Actions → App setting → Run workflow), for when the
Azure portal and Cloud Shell are out of reach. Standard library only.

    python tools/app_setting.py plan --name N --mode set|add|remove --value V --current-json FILE

reads the app's current `env` list (as `az containerapp show --query properties.template.containers[0].env` prints
it) and prints the one `NAME=value` argument for `az containerapp update --set-env-vars`, or fails with a reason.

Rules, all enforced here so the workflow holds no logic of its own:
- the name is KRUSGRAPH_ followed by capitals, digits and underscores;
- never a secret: a name with SECRET, TOKEN, KEY, SALT, PASSWORD or CONNECTION in it is refused, and so is any
  variable the app already reads from a secret reference;
- the value is one line of at most 2000 printable characters with no quote, backslash, dollar or backtick;
- add and remove treat the value as one item of a comma-separated list (for example a tenant id), keep the other items
  and their order, and do nothing twice.
"""
from __future__ import annotations

import argparse
import json
import re
import sys

NAME = re.compile(r"KRUSGRAPH_[A-Z0-9_]{1,80}")
SECRET_WORDS = ("SECRET", "TOKEN", "KEY", "SALT", "PASSWORD", "CONNECTION")
VALUE = re.compile(r"[A-Za-z0-9 ._:/,=@+\-]{0,2000}")
MODES = ("set", "add", "remove")


class Refused(ValueError):
    pass


def plan(name: str, mode: str, value: str, current_env: list) -> tuple[str, str]:
    """(set-env-vars argument, one-line summary). Raises Refused with a reason that never repeats a secret."""
    name, value = (name or "").strip(), (value or "").strip()
    if not NAME.fullmatch(name):
        raise Refused("The name must be KRUSGRAPH_ followed by capital letters, digits and underscores.")
    if any(word in name for word in SECRET_WORDS):
        raise Refused(f"{name} looks like a secret; secrets are set in Azure, never from GitHub.")
    if mode not in MODES:
        raise Refused(f"The mode must be one of {', '.join(MODES)}.")
    if not VALUE.fullmatch(value):
        raise Refused("The value must be one line of letters, digits, spaces and . _ : / , = @ + - (at most 2000).")
    if mode != "set" and (not value or "," in value):
        raise Refused("add and remove take exactly one list item, without commas.")
    entry = next((e for e in current_env or [] if isinstance(e, dict) and e.get("name") == name), None)
    if entry and entry.get("secretRef"):
        raise Refused(f"{name} is read from a secret reference in Azure; it is not changed from GitHub.")
    old = (entry or {}).get("value") or ""
    items = [item.strip() for item in old.split(",") if item.strip()]
    if mode == "set":
        new = value
    elif mode == "add":
        new = ",".join(items if value in items else items + [value])
    else:
        new = ",".join(item for item in items if item != value)
    if entry and new == old:
        return "", f"{name} already has that value; nothing to change."
    if mode == "set":
        return f"{name}={new}", f"{name} is set."
    count = len([item for item in new.split(",") if item])
    return f"{name}={new}", f"{name}: one item {'added' if mode == 'add' else 'removed'}; {count} in the list now."


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--name", required=True)
    p.add_argument("--mode", required=True)
    p.add_argument("--value", default="")
    p.add_argument("--current-json", required=True)
    args = parser.parse_args(argv)
    with open(args.current_json, encoding="utf-8") as handle:
        current = json.load(handle) or []
    try:
        argument, summary = plan(args.name, args.mode, args.value, current)
    except Refused as exc:
        print(f"Refused: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"argument": argument, "summary": summary}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
