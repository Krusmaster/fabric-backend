"""Build everything that passed: the seam to its engine (round ACC3).

The button's screen in the Krusgraph item is in this repository (workload/Workload, round ACC3). The engine behind it,
which decides what the button builds, is part of the hosted Krusgraph service and is not in this open-source
repository: the hosted build installs it as the module `build_all` of the private package `krusgraph_sap_pack`. This
module finds it when it is installed and the operator has switched the feature on (KRUSGRAPH_BUILD_ALL, off by default).

Without the engine, or with the switch off: the route POST /workload/v1/build-all is not there, /access does not tell
the editor about the button (so the editor shows nothing new), `only_passed` is refused, and every other answer is
byte for byte as before. Nothing here connects to anything.

The contract the engine module keeps (API 1):

    API = 1
    parse(body) -> dict              the route's request; raises workload_api.BadRequest for a body it cannot take
    run(req) -> dict                 the route's answer (read-only: nothing is written in Fabric)
    held_back(plan, review) -> dict  {item id: {"because": words}}: what a build with `only_passed` leaves out
    may_default(item) -> bool        whether review.json may keep an item's `accepted_by: "default"`
"""
from __future__ import annotations

import importlib
import os
from contextlib import contextmanager

SWITCH = "KRUSGRAPH_BUILD_ALL"
BUTTON = "Build everything that passed"
PACKAGE = "krusgraph_sap_pack"
MODULE = f"{PACKAGE}.build_all"
API = 1
OFF = "KRUSGRAPH_SAP_PACK"          # "off": ignore an installed package (a check of the open-source build)
NOT_IN_BUILD = (f"{BUTTON} is part of the hosted Krusgraph service and is not in this build; review, check and build "
                "step by step instead.")
_ON = {"1", "true", "yes", "on"}
_state: dict = {"loaded": False, "module": None, "error": None}


def _import():
    if os.environ.get(OFF, "").strip().lower() in ("off", "0", "false", "no"):
        return None, None
    try:
        module = importlib.import_module(MODULE)
    except ModuleNotFoundError as e:
        if e.name and (e.name == PACKAGE or e.name.startswith(PACKAGE + ".")):
            return None, None
        return None, f"{MODULE} could not be imported: {e}"
    except ImportError as e:
        return None, f"{MODULE} could not be imported: {e}"
    if getattr(module, "API", None) != API:
        return None, f"{MODULE} has API {getattr(module, 'API', None)!r}; this build reads API {API}"
    return module, None


def engine():
    """The engine module, or None. Imported once; an import that fails for another reason than the package being absent
    is kept in error() and the build runs without it."""
    if not _state["loaded"]:
        _state["module"], _state["error"] = _import()
        _state["loaded"] = True
    return _state["module"]


def error() -> str | None:
    engine()
    return _state["error"]


def switched_on(environ=None) -> bool:
    return (os.environ if environ is None else environ).get(SWITCH, "").strip().lower() in _ON


def on(environ=None) -> bool:
    """The switch is on and the engine is installed: the route, the editor's signal and `only_passed` exist."""
    return switched_on(environ) and engine() is not None


def may_default(it: dict) -> bool:
    """Whether review.json keeps a default's acceptance of this item; without the engine, never (it goes back to
    proposed, and a person decides)."""
    e = engine()
    return bool(e is not None and e.may_default(it))


def held_back(plan, review: dict) -> dict:
    e = engine()
    if e is None:
        raise RuntimeError(NOT_IN_BUILD)
    return e.held_back(plan, review)


def parse(body) -> dict:
    return engine().parse(body)


def run(req: dict) -> dict:
    if not on():
        return {"error": f"{BUTTON} is switched off on this server." if engine() is not None else NOT_IN_BUILD,
                "kind": "switched_off", "hint": f"The operator switches it on with {SWITCH}=1."}
    return engine().run(req)


@contextmanager
def use(module):
    """Tests only: `module` (or None) as the engine while the block runs, then the one found before."""
    saved = dict(_state)
    _state.update(loaded=True, module=module, error=None)
    try:
        yield module
    finally:
        _state.clear()
        _state.update(saved)
