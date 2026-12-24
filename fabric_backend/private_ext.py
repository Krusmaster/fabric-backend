"""The seam for private modules (round SEAM1, 22 December 2026).

The hosted Krusgraph service may add private modules to this engine; the open-source build runs without them and
behaves exactly as it does without this module. Nothing is moved out of this repository: every public module, pack and
test stays here (docs/PRIVATE-MODULES.md). This module finds a private package when it is installed in the same Python
environment and says plainly when it is not. Nothing here connects to anything.

The contract a private package keeps (API 1), all of it module attributes of the package:

    API = 1
    PACKS: pathlib.Path | None   optional: a directory with one sub-directory per knowledge pack, in the format of
                                 `fabric_backend/packs/` (docs/PACKS.md). Its packs join the registry (sap_pack.available)
    PARTS: tuple[str, ...]       optional: the modules it provides, imported as `<package>.<part>` and asked for by name
                                 with part(name); a public entry point, where one is needed, is a thin shim here
    BROWSER: bool                optional, default False: whether /check's in-browser engine (browser_check.engine_zip,
                                 a public download) may carry the package's files. False keeps them on the server only

Precedence: a private pack with the same name as a public one in `fabric_backend/packs/` wins, and that is logged once
per pack (logger `fabric_backend.private_ext`, level INFO). Among private packages, the first in PACKAGES wins.

    packages()        -> the private packages found, in the order of PACKAGES ([] without them)
    installed(name)   -> whether that package was found (default: any)
    status()          -> one line: "not installed" or what was found
    errors()          -> {package: why it was not used} for a package that is there but could not be used
    plugin_packs()    -> {pack name: directory} of the packs the packages add ({} without them)
    shadowed()        -> the names of public packs a private pack replaces ([] without them)
    part(name)        -> the module `name` of the first package that lists it in PARTS, or None
    browser_files()   -> [(path in the zip, file)] of the packages with BROWSER = True ([] without them)
    use(*modules)     -> tests only: a context manager that puts (fake) packages in place, then restores
"""
from __future__ import annotations

import importlib
import logging
import os
from contextlib import contextmanager
from pathlib import Path

PACKAGES = ("krusgraph_sap_pack",)   # the private packages looked for, in order
API = 1
BUILTIN = Path(__file__).parent / "packs"
OFF = "KRUSGRAPH_PRIVATE_EXT"        # set to "off" to ignore installed private packages (a check of the open-source path)
NOT_INSTALLED = "not installed"

log = logging.getLogger(__name__)
_state: dict = {"loaded": False, "modules": [], "errors": {}, "logged": set()}


def _import(name: str):
    """(module, None), (None, None) when the package is absent, or (None, why) when it is there but cannot be used."""
    try:
        module = importlib.import_module(name)
    except ModuleNotFoundError as e:
        if e.name and (e.name == name or e.name.startswith(name + ".")):
            return None, None
        return None, f"{name} could not be imported: {e}"
    except ImportError as e:
        return None, f"{name} could not be imported: {e}"
    if getattr(module, "API", None) != API:
        return None, f"{name} has API {getattr(module, 'API', None)!r}; this build reads API {API}"
    return module, None


def packages() -> list:
    """The private packages found. Imported once; a package that is there but fails to import, or keeps another API,
    is kept in errors() and the build runs without it, never with half of it."""
    if not _state["loaded"]:
        modules, errors = [], {}
        if os.environ.get(OFF, "").strip().lower() not in ("off", "0", "false", "no"):
            for name in PACKAGES:
                module, why = _import(name)
                if module is not None:
                    modules.append(module)
                elif why:
                    errors[name] = why
        _state.update(loaded=True, modules=modules, errors=errors)
    return list(_state["modules"])


def installed(package: str | None = None) -> bool:
    return any(package is None or m.__name__ == package for m in packages())


def errors() -> dict[str, str]:
    packages()
    return dict(_state["errors"])


def status() -> str:
    found = packages()
    if not found:
        return NOT_INSTALLED
    return "; ".join(f"{m.__name__} (packs: {', '.join(sorted(_packs_of(m))) or 'none'}; "
                     f"parts: {', '.join(getattr(m, 'PARTS', ()) or ()) or 'none'})" for m in found)


def _packs_of(module) -> dict[str, Path]:
    root = getattr(module, "PACKS", None)
    if root is None or not Path(root).is_dir():
        return {}
    return {p.name: p for p in sorted(Path(root).iterdir()) if p.is_dir()}


def plugin_packs() -> dict[str, Path]:
    out: dict[str, Path] = {}
    for m in packages():
        for name, d in _packs_of(m).items():
            out.setdefault(name, d)
    for name in out:
        if (BUILTIN / name).is_dir() and name not in _state["logged"]:
            _state["logged"].add(name)
            log.info("private pack %r replaces the public pack of the same name (%s)", name, out[name])
    return out


def shadowed() -> list[str]:
    return sorted(n for n in plugin_packs() if (BUILTIN / n).is_dir())


def part(name: str):
    for m in packages():
        if name in tuple(getattr(m, "PARTS", ()) or ()):
            return importlib.import_module(f"{m.__name__}.{name}")
    return None


def browser_files() -> list[tuple[str, Path]]:
    """The files of each package that sets BROWSER = True, as (path in /check's engine zip, file): its .py files and
    its pack files (.json, .include). Empty for a package with BROWSER False or without the attribute."""
    out = []
    for m in packages():
        if getattr(m, "BROWSER", False) is not True or not getattr(m, "__file__", None):
            continue
        root = Path(m.__file__).resolve().parent
        for p in sorted(root.rglob("*")):
            rel = p.relative_to(root)
            if not p.is_file() or "__pycache__" in rel.parts:
                continue
            if p.suffix == ".py" or (p.suffix in (".json", ".include") and "packs" in rel.parts):
                out.append((f"{m.__name__}/{rel.as_posix()}", p))
    return out


def _clear_caches() -> None:
    from . import browser_check, pack_manifest, sap_pack, sources_page
    for module in (sap_pack, sources_page, pack_manifest):
        for value in list(vars(module).values()):
            if callable(getattr(value, "cache_clear", None)):
                value.cache_clear()
    browser_check._ZIP = None


@contextmanager
def use(*modules):
    """Tests only: `modules` (none, for a build without private packages) as the packages found while the block runs;
    the caches that hold pack data are cleared on the way in and out."""
    saved = {k: (set(v) if isinstance(v, set) else list(v) if isinstance(v, list) else dict(v) if isinstance(v, dict) else v)
             for k, v in _state.items()}
    _state.update(loaded=True, modules=[m for m in modules if m is not None], errors={}, logged=set())
    _clear_caches()
    try:
        yield modules
    finally:
        _state.clear()
        _state.update(saved)
        _clear_caches()
