"""HEALTH1 (24 December 2026): the git commit the running image was built from, for /healthz.

KRUSGRAPH_BUILD is a hash of the image's source files ("src-…"), so it tells two revisions apart but not which commit
runs. The image build may pass the commit as the build argument KRUSGRAPH_COMMIT (Dockerfile; set by the deploy
script's `az acr build` from the checkout's HEAD), and /healthz then adds "commit" next to "build".

Switch: the variable itself. Unset, empty or anything but 40 hexadecimal characters: no "commit" key, and /healthz
answers byte for byte as before. The value is baked into the image, not set on the container app, so a rollback to an
earlier image reports that image's commit.
"""
from __future__ import annotations

import os
import re

ENV = "KRUSGRAPH_COMMIT"
_SHA = re.compile(r"[0-9a-f]{40}")


def commit(environ=None) -> str:
    """The full commit id in lower case, or "" when KRUSGRAPH_COMMIT is unset or is not a 40-character hex id."""
    value = str((os.environ if environ is None else environ).get(ENV) or "").strip().lower()
    return value if _SHA.fullmatch(value) else ""


def add_to(body: dict, environ=None) -> dict:
    """Adds "commit" to the /healthz body when there is a valid one; otherwise leaves the body as it is."""
    value = commit(environ)
    if value:
        body["commit"] = value
    return body
