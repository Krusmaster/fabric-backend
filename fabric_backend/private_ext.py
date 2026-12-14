"""The seam for Krusgraph's private extensions (round SAPX1, 14 December 2026).

Some parts of the hosted Krusgraph service are not in this open-source repository. The first is the SAP pack: the
known SAP keys and links (`packs/sap/`) and the SAP-specific rules (the SAP Data Dictionary, SR2, `ddic`; SAP's texts
and customizing, SR4, `sap_terms`; a declared rules file, SR5, `declared_rules`). The hosted build installs them as
the Python package `krusgraph_sap_pack`; this module finds such packages when they are installed and says so plainly
when they are not. More than one private module can come through here: a package lists the parts it provides, and
a public shim module asks for a part by name.

Without the SAP pack, nothing changes for any other pack (Salesforce, Dynamics 365, Younium): the SAP pack's rules
simply do not fire, a plan is the generic rules' alone (K0-K5, R0-R5), and the tools that need the pack
(sap_pack_draft, a declared rules file) answer that it is not installed in this build. Nothing here connects to
anything.

The contract a private package keeps (API 1), all of it module attributes of the package:

    API = 1
    PACKS: pathlib.Path          optional: a directory with one sub-directory per knowledge pack it adds (`sap/`), in
                                 the format of `fabric_backend/packs/` (docs/PACKS.md)
    PARTS: tuple[str, ...]       the modules it provides, imported as `<package>.<part>`; a public shim module of the
                                 same name (`fabric_backend.ddic`, `.sap_terms`, `.declared_rules`) hands every
                                 attribute on to the part (shim())
    BROWSER: bool                optional, default False: whether /check's in-browser engine (browser_check.engine_zip,
                                 a public download) may carry the package's .py files and pack files. False keeps the
                                 package on the server only; /check then runs without it, like the open-source build

    packages()           -> the private packages found, in the order of PACKAGES
    installed(package)   -> whether that package was found (default: the SAP pack's package)
    sap_installed()      -> whether the SAP pack is here: a package that adds the pack `sap`
    plugin_packs()       -> {pack name: directory} of the packs the packages add ({} without them)
    part(name)           -> the first package's module `name` among their PARTS, or None
    attr(part, name, fallback) -> what a public shim module hands on: the part's attribute, or the fallback's
    errors()             -> {package: why it was not used} for a package that is there but could not be used
    browser_files()      -> [(path in the zip, file)] of the packages with BROWSER = True, for /check's engine zip
    use(*modules)        -> tests only: a context manager that puts (fake) packages in place, then restores
"""
from __future__ import annotations

import importlib
import os
from contextlib import contextmanager
from pathlib import Path

SAP_PACKAGE = "krusgraph_sap_pack"
PACKAGES = (SAP_PACKAGE,)          # the private packages looked for, in order; a part is taken from the first that has it
API = 1
BUILTIN = Path(__file__).parent / "packs"
PLUGIN_PACKS = ("sap",)            # the packs only a private package provides; load() of one of them without it is empty
OFF = "KRUSGRAPH_PRIVATE_EXT"      # set to "off" to ignore installed private packages (a check of the fallback)
NOT_INSTALLED = ("The SAP pack is part of the hosted Krusgraph service and is not installed in this build, so the SAP "
                 "pack's keys and links and its SAP-specific rules (the Data Dictionary, SAP's texts and customizing, a "
                 "declared rules file) do not apply here: the plan is the generic rules' alone (K0-K5, R0-R5).")

_state: dict = {"loaded": False, "modules": [], "errors": {}}


class NotInstalled(ValueError):
    """A call that needs the SAP pack, in a build without it. A ValueError, so the tools answer it as bad input."""

    def __init__(self, what: str = ""):
        super().__init__((f"{what}: " if what else "") + NOT_INSTALLED)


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


def installed(package: str = SAP_PACKAGE) -> bool:
    return any(m.__name__ == package for m in packages())


def errors() -> dict[str, str]:
    packages()
    return dict(_state["errors"])


def plugin_packs() -> dict[str, Path]:
    out: dict[str, Path] = {}
    for m in packages():
        root = getattr(m, "PACKS", None)
        if root is not None and Path(root).is_dir():
            for p in sorted(Path(root).iterdir()):
                if p.is_dir():
                    out.setdefault(p.name, p)
    return out


def sap_installed() -> bool:
    return "sap" in plugin_packs()


def pack_roots() -> list[Path]:
    return [BUILTIN] + [Path(m.PACKS) for m in packages() if getattr(m, "PACKS", None) is not None]


def part(name: str):
    for m in packages():
        if name in tuple(getattr(m, "PARTS", ())):
            return importlib.import_module(f"{m.__name__}.{name}")
    return None


def attr(part_name: str, name: str, fallback: dict):
    """A public shim module's __getattr__: the part's attribute when a private package provides the part, else the
    fallback's; anything else is an AttributeError that says the part is not installed."""
    real = part(part_name)
    if real is not None:
        return getattr(real, name)
    if name in fallback:
        return fallback[name]
    raise AttributeError(f"{part_name}.{name}: {NOT_INSTALLED}")


def browser_files() -> list[tuple[str, Path]]:
    """The files of each package that sets BROWSER = True, as (path in /check's engine zip, file): its .py files and
    its pack files (.json, .include), as the engine zip takes fabric_backend's own. None without such a package."""
    out = []
    for m in packages():
        if getattr(m, "BROWSER", False) is not True or not getattr(m, "__file__", None):
            continue
        root = Path(m.__file__).resolve().parent
        for p in sorted(root.rglob("*")):
            rel = p.relative_to(root)
            if not p.is_file() or "__pycache__" in rel.parts:
                continue
            if p.suffix == ".py" or ("packs" in rel.parts and p.suffix in (".json", ".include")):
                out.append((f"{m.__name__}/{rel.as_posix()}", p))
    return out


def _clear_caches() -> None:
    from . import browser_check, sap_pack, sources_page
    for module in (sap_pack, sources_page):
        for value in list(vars(module).values()):
            if callable(getattr(value, "cache_clear", None)):
                value.cache_clear()
    browser_check._ZIP = None                                  # /check's engine zip is built again, with or without


@contextmanager
def use(*modules):
    """Tests only: `modules` (none, for a build without private packages) as the packages found while the block runs;
    the caches that hold pack data are cleared on the way in and out."""
    saved = {k: (list(v) if isinstance(v, list) else dict(v) if isinstance(v, dict) else v) for k, v in _state.items()}
    _state.update(loaded=True, modules=[m for m in modules if m is not None], errors={})
    _clear_caches()
    try:
        yield modules
    finally:
        _state.clear()
        _state.update(saved)
        _clear_caches()
