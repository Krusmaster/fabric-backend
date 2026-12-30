#!/usr/bin/env python3
"""Write THIRD_PARTY_NOTICES.md from the pinned versions in deploy/constraints.txt and the extras in pyproject.toml.

    python tools/third_party_notices.py            # rewrite THIRD_PARTY_NOTICES.md (asks PyPI for each package's metadata)
    python tools/third_party_notices.py --check    # exit 1 when the committed file differs from what would be written (for CI)
    python tools/third_party_notices.py --from-installed   # read the metadata of the packages installed here instead of PyPI

CI runs `--check --from-installed` (the `notices` job in .github/workflows/ci.yml) after installing the pins with the
`server`, `test` and `databricks` extras, so the check needs nothing from PyPI beyond the install itself.

What it reads, per package: the licence (the `License-Expression` field, else a short `License` field, else the
licence classifiers), the licence files the package ships, and its home page. Nothing is guessed: a package whose
metadata states no licence is written as "not stated in metadata", and the row says so. The text outside the tables
is in this file, so a run is reproducible and the committed file can be checked in CI.

The notices for what is vendored into the repository without a package manager (Pyodide, the two fonts) and for the
container image are written by hand below, from the licence files next to those assets (`fabric_backend/static/pyodide/README.txt`,
`fabric_backend/static/fonts/OFL-*.txt`) and the `Dockerfile`. Standard library only, no dependencies.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import tomllib
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONSTRAINTS = ROOT / "deploy" / "constraints.txt"
PYPROJECT = ROOT / "pyproject.toml"
OUT = ROOT / "THIRD_PARTY_NOTICES.md"
PYPI = "https://pypi.org/pypi/{name}/{version}/json"
PYPI_LATEST = "https://pypi.org/pypi/{name}/json"
# Classifier text -> SPDX-style short name. A classifier that names a family without the variant (BSD) stays a family.
CLASSIFIERS = {
    "MIT License": "MIT", "Apache Software License": "Apache-2.0", "BSD License": "BSD (variant not in the classifier)",
    "Mozilla Public License 2.0 (MPL 2.0)": "MPL-2.0", "Python Software Foundation License": "PSF-2.0", "ISC License (ISCL)": "ISC",
    "GNU Lesser General Public License v2 or later (LGPLv2+)": "LGPL-2.0-or-later", "GNU Lesser General Public License v3 (LGPLv3)": "LGPL-3.0-only",
    "GNU General Public License v3 (GPLv3)": "GPL-3.0-only", "GNU Affero General Public License v3": "AGPL-3.0-only",
    "The Unlicense (Unlicense)": "Unlicense", "zlib/libpng License": "Zlib",
}
# Licences this repository does not take code from (CONTRIBUTING.md, "Reusing external code"). A dependency under one of
# them is a decision, not an accident: the script stops on it.
REFUSED = ("AGPL", "SSPL")


def pins(text: str) -> list[tuple[str, str]]:
    out = []
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        m = re.fullmatch(r"([A-Za-z0-9][A-Za-z0-9._-]*)\s*==\s*([^\s;]+)", line)
        if not m:
            raise SystemExit(f"deploy/constraints.txt: not a pin: {line!r}")
        out.append((m.group(1).lower().replace("_", "-"), m.group(2)))
    return out


def extras(text: str) -> dict[str, list[str]]:
    """extra name -> requirement names (without specifiers or extras), from pyproject.toml."""
    project = tomllib.loads(text)["project"]
    out = {}
    for extra, reqs in project.get("optional-dependencies", {}).items():
        out[extra] = [re.split(r"[\[<>=!~ ;]", r, maxsplit=1)[0].lower().replace("_", "-") for r in reqs]
    return out


def licence_from(info: dict) -> str:
    expr = (info.get("license_expression") or "").strip()
    if expr:
        return expr
    lic = (info.get("license") or "").strip()
    if lic and "\n" not in lic and len(lic) <= 60:
        return lic
    found = [CLASSIFIERS.get(c.split("::")[-1].strip(), c.split("::")[-1].strip())
             for c in info.get("classifiers", []) if c.startswith("License ::") and c != "License :: OSI Approved"]
    if found:
        return " / ".join(dict.fromkeys(found))
    if lic:
        return "licence text in metadata (see the package's licence file)"
    return "not stated in metadata"


def home_of(info: dict) -> str:
    urls = info.get("project_urls") or {}
    for key in ("Homepage", "Home", "homepage", "Source", "Source Code", "Repository", "Documentation", "Changelog"):
        if urls.get(key):
            return urls[key]
    return info.get("home_page") or ""


def fetch(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "krusgraph-third-party-notices (tools/third_party_notices.py)"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)["info"]
    except urllib.error.HTTPError as e:
        raise SystemExit(f"PyPI answered {e.code} for {url}") from e
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise SystemExit(f"PyPI could not be reached ({e}); use --from-installed, or run where pypi.org is reachable") from e


def installed(name: str, version: str | None) -> dict:
    from importlib import metadata
    try:
        dist = metadata.distribution(name)
    except metadata.PackageNotFoundError as e:
        raise SystemExit(f"{name} is not installed here; install with: pip install -c deploy/constraints.txt -e '.[server,test,databricks]'") from e
    if version and dist.version != version:
        raise SystemExit(f"{name}: installed {dist.version}, pinned {version}")
    md = dist.metadata
    urls = {}
    for u in md.get_all("Project-URL") or []:
        k, _, v = u.partition(",")
        urls[k.strip()] = v.strip()
    # PyPI's JSON puts the Home-page field among the project URLs as "Homepage"; doing the same here makes
    # --from-installed write the same file as a run against PyPI (PyYAML names both pyyaml.org and its GitHub source)
    if md.get("Home-page") and "Homepage" not in urls:
        urls["Homepage"] = md.get("Home-page")
    return {"license_expression": md.get("License-Expression", ""), "license": md.get("License", ""),
            "classifiers": md.get_all("Classifier") or [], "license_files": md.get_all("License-File") or [],
            "project_urls": urls, "home_page": md.get("Home-page", ""), "summary": md.get("Summary", ""), "version": dist.version}


def row(name: str, version: str, info: dict) -> str:
    files = ", ".join(f"`{f}`" for f in (info.get("license_files") or [])) or "—"
    home = home_of(info)
    link = f"[{name}](https://pypi.org/project/{name}/{version}/)" if version else f"[{name}](https://pypi.org/project/{name}/)"
    home_cell = f"[{re.sub(r'^https?://', '', home).rstrip('/')}]({home})" if home else "—"
    return f"| {link} | {version or '(not pinned)'} | {licence_from(info)} | {files} | {home_cell} |"


HEAD = """# Third-party notices

What Krusgraph's server image and its optional extras are built from, with each package's licence as its own metadata
states it. Generated by `tools/third_party_notices.py` from `deploy/constraints.txt` (the image's exact versions) and the
extras in `pyproject.toml`; regenerate after a pin changes, and `python tools/third_party_notices.py --check` fails when
this file is stale. Krusgraph itself is under the Business Source License 1.1 (`LICENSE`); code up to the cutoff
commit of 24 December 2026 stays MIT (`NOTICE`). Nothing here is legal advice: the licence files inside each
package govern, and every package below ships its own (`License-File` column) in its `.dist-info` directory when
installed.

Rules for taking code into this repository, as opposed to depending on a package, are in `CONTRIBUTING.md` under
"Reusing external code": a verified licence file at a pinned commit, notices preserved, no AGPL or SSPL code.

## The server image (`deploy/constraints.txt`)

Installed into `python:3.12-slim-bookworm` by the `Dockerfile` with `pip install -c deploy/constraints.txt ".[server]"`;
CI installs the same pins. Versions are exact.

| Package | Version | Licence (from metadata) | Licence files in the package | Home |
| --- | --- | --- | --- | --- |
"""

EXTRAS_HEAD = """
## Extras that are not in the image (`pyproject.toml`)

Installed only where someone asks for them: `[databricks]` for the Databricks adapter, `[test]` for the test suite,
`[deploy]`, `[sql]` and `[mcp]` for the local tools. Not pinned, so the licence is the one on the package's current
PyPI release when this file was generated, and no version is written.

| Package | Extras | Licence (from metadata) | Licence files in the package | Home |
| --- | --- | --- | --- | --- |
"""

VENDORED = """
## Vendored into the repository (no package manager)

| What | Where | Version | Licence | Notice |
| --- | --- | --- | --- | --- |
| Pyodide (CPython compiled to WebAssembly, for `/check` in the browser) | `fabric_backend/static/pyodide/` | 0.27.7, unmodified, from the npm package `pyodide@0.27.7` and the release archive | Mozilla Public License 2.0 | `fabric_backend/static/pyodide/README.txt` names the files and their SHA-256 sums; `pyodide-lock.json` says the bundle carries CPython 3.12.7 (PSF licence) and the `sqlite3` wheel Pyodide builds from CPython's module over SQLite |
| sqlglot (a SQL parser, for `/trace` in the browser; used to parse only) | `fabric_backend/static/trace/sqlglot-30.41.0-py3-none-any.whl` | 30.41.0, the pure-Python wheel from PyPI, unmodified | MIT | Copyright (c) 2026 Toby Mao; the licence text is in the wheel (`sqlglot-30.41.0.dist-info/licenses/LICENSE`); `fabric_backend/static/trace/README.txt` has the SHA-256 sum |
| Fredoka (variable font) | `fabric_backend/static/fonts/fredoka-var.woff2` | — | SIL Open Font License 1.1 | `fabric_backend/static/fonts/OFL-Fredoka.txt` (Copyright 2016 The Fredoka Project Authors) |
| KaTeX (math typesetting, for the formulas on the docs page "The mathematics behind the rules and checks"): its stylesheet and its 20 fonts; no KaTeX script is shipped, the formulas are typeset ahead of time (`tools/render_math.py`) | `fabric_backend/static/katex/` (`katex.min.css`, `fonts/*.woff2`) | 0.16.47, from the npm package `katex@0.16.47` (`dist/`); the fonts unmodified, the stylesheet with each `@font-face` listing only its `.woff2` file | MIT | Copyright (c) 2013-2020 Khan Academy and other contributors; the licence text in `fabric_backend/static/katex/LICENSE.txt`, and `fabric_backend/static/katex/README.txt` names the files and the stylesheet's SHA-256 |
| Nunito (variable font) | `fabric_backend/static/fonts/nunito-var.woff2` | — | SIL Open Font License 1.1 | `fabric_backend/static/fonts/OFL-Nunito.txt` (Copyright 2014 The Nunito Project Authors) |
| Alex Brush (script font): only the outlines of the words "Gustav Kruse", converted to one SVG path with fontTools for the signature on `/docs/why`; no font file is shipped | `fabric_backend/static/signature-gustav.svg` | `AlexBrush-Regular.ttf` from github.com/google/fonts (`ofl/alexbrush/`, SHA-256 `df702038d8e27797230c77959c139eeea38cac0caf53e19ea5b513d3b0d3362d`) | SIL Open Font License 1.1 | `fabric_backend/static/fonts/OFL-AlexBrush.txt` (Copyright 2011 The Alex Brush Project Authors); a comment in the SVG names the font and the licence |
| Ontology Playground (Microsoft): its RDF/XML subset and its RDF validation rules, written again in Python; one catalogue file as a test fixture | `fabric_backend/ontology.py` (`ontology_rdfxml`), `tests/playground_rdf.py`, `tests/fixtures/rdf/cosmic-coffee.rdf` (the file `catalogue/official/cosmic-coffee/cosmic-coffee.rdf`, unmodified) | commit `7bf7acb427424ce68f917fa26f484fb06ca42051` of github.com/microsoft/Ontology-Playground (`src/lib/rdf/serializer.ts`, `docs/external-rdf-generators.md`, `docs/rdf-export-profiles.md`, `scripts/validate-rdf.ts`, `scripts/catalogue-validation.ts`) | MIT (the `LICENSE` file at that commit) | Copyright (c) Microsoft Corporation; the licence text in `tests/fixtures/rdf/LICENSE-Ontology-Playground.txt` and a comment at the top of each piece |
| Microsoft MCP Server for Microsoft Fabric (microsoft/mcp): how a long-running operation, throttling and its result are handled, written again in Python (no code copied); Fabric's ontology payload limits; the WindFarm sample ontology definition (35 parts) as a test fixture | `fabric_backend/deploy.py` (`send`, `write_and_wait`, `wait_operation`, `operation_result`, `retry_after_seconds`), `fabric_backend/limits.py` (`ONTOLOGY_LIMITS`, `ontology_problems`), `tests/fixtures/ontology_windfarm/` (the parts of the section "Full WindFarm ontology definition example", base64-decoded, otherwise unmodified) | commit `7257a94355dd63ba4f1ba43fc5ae5dfcd1a7203d` of github.com/microsoft/mcp (`tools/Fabric.Mcp.Tools.Core/src/Services/FabricOperationRunner.cs`, `FabricOperationHttp.cs`, `tools/Fabric.Mcp.Tools.Docs/src/Resources/long-running-operation.md`, `throttling.md`, `item-definitions/ontology-definition.md`) | MIT (the `LICENSE` file at that commit) | Copyright (c) Microsoft Corporation; the licence text in `tests/fixtures/ontology_windfarm/LICENSE-microsoft-mcp.txt` and a comment at the top of each piece |
| Rayfin CLI (Microsoft): `rayfin/tsconfig.json` of its `data-app` template, written into a generated Rayfin project where the project has none | `fabric_backend/rayfin.py` (`RAYFIN_TSCONFIG`), unmodified | the npm package `@microsoft/rayfin-cli@1.36.2` (`templates/data-app/rayfin/tsconfig.json`) | MIT (the `LICENSE` file of that package at 1.36.2) | Copyright (c) Microsoft Corporation; the licence reference in a comment above the copied text |
| power-bi-mcp (Freelex Ho): the layout of its error catalog (an ordered list of pattern, category and hint, first match wins), the loop that applies it and two pattern fragments (capacity limit exceeded, timed out), adapted for Spark and Fabric job errors | `fabric_backend/run_results.py` (`CATALOG`, `classify`) | commit `8d2e873` of github.com/FreelexHo/power-bi-mcp (`error_catalog.py`, `diagnostics.py`) | MIT (the `LICENSE` file at that commit) | Copyright (c) 2026 Freelex Ho; the licence text in a comment at the top of `fabric_backend/run_results.py` |
| OpenLineage specification: the RunEvent JSON schema and three facet schemas as test fixtures; `fabric_backend/openlineage.py` is written from the specification (no code copied) | `tests/fixtures/openlineage/` (`OpenLineage.json`, `SchemaDatasetFacet.json`, `JobTypeJobFacet.json`, `DocumentationJobFacet.json`, unmodified from `spec/` and `spec/facets/`) | commit `6e9fd64478313b77884dd578cae94a1d9d32bc9a` of github.com/OpenLineage/OpenLineage | Apache License 2.0 (the `LICENSE` file at that commit; the repository has no `NOTICE` file) | The licence file names no copyright holder; its text is in `tests/fixtures/openlineage/LICENSE-OpenLineage.txt`, and `tests/test_openlineage.py` names the source in its docstring |
| Public Qlik load scripts as test fixtures for the Qlik reader (58 files; one line naming the source added at the top of each, encodings normalised, two private IP addresses in comments replaced; the list is in `tests/fixtures/qlik/SOURCES.md`) | `tests/fixtures/qlik/qdf/` (34 files), `tests/fixtures/qlik/core-data-loading/` (16), `tests/fixtures/qlik/corectl/` (7), `tests/fixtures/qlik/butler/` (1) | commit `0e0adaaffc26fa79087b6867e80fa3aa70cf91a7` of github.com/QlikDeploymentFramework/Qlik-Deployment-Framework; commit `0b79c835e30af66f06590b93e5dfa4d4d8bc1ff5` of github.com/qlik-oss/core-data-loading (`scripts/`); commit `38cdf7a4ff697892f89ef12b95019eb5129d1286` of github.com/qlik-oss/corectl (`examples/`, `test/projects/`); commit `ccc017cb883940d3318c6ca765e1dab420d7708f` of github.com/ptarmiganlabs/butler (`docs/sense_script/butler_subs.qvs`) | MIT (each repository's `LICENSE` file at that commit) | Copyright (c) 2019 Qlik; Copyright (c) 2018 Qlik - Open Source Software; Copyright (c) 2017-present QlikTech International AB; Copyright (c) 2016-2023, Göran Sander. The licence texts are in each folder (`LICENSE-*.txt`). Qlik is a trademark of QlikTech International AB; Krusgraph is not affiliated with Qlik |
| Microsoft JSON schemas for Fabric items: the report definition (PBIR) schemas create_report's parts are validated against, as test fixtures | `tests/fixtures/pbir_schemas/` (13 files under `fabric/item/report/`, unmodified; the list is in its `README.md`) | commit `eecc60d35b9ab18b884d35c50abe7d09d2753cdf` of github.com/microsoft/json-schemas | MIT (the `LICENSE` file at that commit) | Copyright (c) Microsoft Corporation; the licence text in `tests/fixtures/pbir_schemas/LICENSE-microsoft-json-schemas.txt` |
| Open Data Contract Standard (Bitol, LF AI & Data): the ODCS v3.1.0 JSON schema as a test fixture; `fabric_backend/data_contract.py` writes contracts from the specification (no code copied) | `tests/fixtures/odcs/odcs-json-schema-v3.1.0-20251208.json` (the file `schema/odcs-json-schema-v3.1.0-20251208.json`, unmodified) | commit `7c7597ee04ec58f67ea4a9cbcddab2043ff7d01f` of github.com/bitol-io/open-data-contract-standard | Apache License 2.0 (the `LICENSE` file at that commit; the repository has no `NOTICE` file) | The licence file names no copyright holder; its text is in `tests/fixtures/odcs/LICENSE-open-data-contract-standard.txt`, and `tests/fixtures/odcs/README.md` names the source |
| SAP Datasphere sample content (SAP-samples): the CSN file of its Bike Sales sample's ER model, as a test fixture of the CSN reader | `tests/fixtures/csn/datasphere_bike_sales_model.json` (the file `Sample_Bikes_Sales_content/Bike Sales Model.json`, unmodified; its SHA-256 is in `tests/fixtures/csn/README.md`) | commit `695af09278d8a57d0fb0a441f247060eaea5daf5` of github.com/SAP-samples/datasphere-content | Apache License 2.0 (the `LICENSE` file at that commit; `.reuse/dep5` names Apache-2.0 for all files; the repository has no `NOTICE` file) | Copyright 2019-2023 SAP SE or an SAP affiliate company and data-warehouse-cloud-content (`.reuse/dep5`); the licence text in `tests/fixtures/csn/LICENSE-datasphere-content.txt` |
| SAP CSN Interop specification (SAP): two example CSN files as test fixtures of the CSN reader | `tests/fixtures/csn/interop_airline.json`, `tests/fixtures/csn/interop_cap_ariba_supplier_service.json` (the files `spec/v1/examples/airline.json` and `spec/v1/examples/cap/ariba-supplier-service.json`, unmodified; SHA-256 in `tests/fixtures/csn/README.md`) | commit `ccf90cbba0be6eae411be4cf8356c2989c40bd30` of github.com/SAP/csn-interop-specification | Apache License 2.0 (the `LICENSE` file at that commit; `REUSE.toml` names Apache-2.0 for all files; the repository has no `NOTICE` file) | Copyright 2024 SAP SE or an SAP affiliate company and csn-interop-specification contributors (`REUSE.toml`); the licence text in `tests/fixtures/csn/LICENSE-csn-interop-specification.txt` |
| Apache Ossie (incubating): the core specification's JSON schema as a test fixture; `fabric_backend/ossie.py` is written from the specification (no code copied) | `tests/fixtures/ossie/ossie-schema.json` (the file `core-spec/ossie-schema.json`, unmodified; its SHA-256 is in `tests/fixtures/ossie/README.md`) | commit `7504e1899cad5af2910cf319a327f6b382bd2f36` of github.com/apache/ossie | Apache License 2.0 (the `LICENSE` file at that commit) | Apache Ossie (incubating), Copyright 2026 The Apache Software Foundation (its `NOTICE` file, kept as `tests/fixtures/ossie/NOTICE-apache-ossie.txt`); the licence text in `tests/fixtures/ossie/LICENSE-apache-ossie.txt` |
| Apache Ossie (incubating): the project's logo mark, shown once on the docs page "Ossie and Krusgraph" as a link to ossie.apache.org | `fabric_backend/static/ossie-logo/logo-mark.svg`, unmodified; its SHA-256 is in `README.md` there | https://ossie.apache.org/, downloaded 29 December 2026 | Apache License 2.0; a trademark of the Apache Software Foundation, used under https://www.apache.org/foundation/marks/ | Apache Ossie (incubating), Copyright 2026 The Apache Software Foundation; `LICENSE-apache-ossie.txt` and `NOTICE-apache-ossie.txt` in that folder |
| Simple Icons: four tool logos, shown small beside the heading of their page under `/docs/connect` (the founder's decision of 21 December 2026); the path unmodified, the package's own brand colour set as the `fill` | `fabric_backend/static/tool-logos/` (`cursor.svg`, `githubcopilot.svg`, `mistralai.svg`, `qwen.svg`; the list with each source is `LOGOS.md` there) | the npm package `simple-icons@16.41.0` | CC0 1.0 (the package's `LICENSE.md`); `githubcopilot.svg` MIT, from Primer Octicons | `fabric_backend/static/tool-logos/LICENSE-simple-icons.txt`; `LICENSE-primer-octicons.txt` (Copyright (c) 2026 GitHub Inc., from `@primer/octicons@19.44.0`). The marks are their owners' trademarks; Krusgraph is independent of these tools |
| Microsoft Fabric Extensibility Toolkit (the starter kit for Fabric workloads): forked as the Krusgraph workload; the HelloWorld item renamed to the Model item (`Org.Krusgraph.Model`, displayed as "Krusgraph") and its editor rewritten; the rest as copied, with the changes marked `Krusgraph:` in comments; its npm dependencies are in `workload/Workload/package-lock.json`, not in the tables above | `workload/` (from the repository's `Workload/`, `scripts/` and `tools/`; Microsoft's README as `workload/README.starter-kit.md`) | commit `dacab1b391d03010ba61a0446126d05515c487f0` (6 August 2026) of github.com/microsoft/fabric-extensibility-toolkit | MIT (the `LICENSE` file at that commit) | Copyright (c) Microsoft Corporation; the licence text in `workload/LICENSE` |

### Microsoft Fabric item icons in the workload editor

The Model editor shows Microsoft's Fabric item icons beside the names of Fabric item types (the output cards since n184;
since WB11 also the next steps, the data product, Retire, the catalog and the source) from the npm package
`@fabric-msft/svg-icons@12.0.0` (a dependency of `workload/Workload`, pinned exactly; thirteen files, unmodified, named with their SHA-256 in
`workload/Workload/app/items/ModelItem/fabricIcons.json`; none stored in this repository for the workload; see the VIS1 films below). Terms: Microsoft Learn,
*Microsoft Fabric product, experience, and item icons* (https://learn.microsoft.com/fabric/fundamentals/icons), which
offers the package "for use in Microsoft Fabric platform extension development"; Microsoft reserves all other rights.
Microsoft, Microsoft Fabric and Power BI are trademarks of the Microsoft group of companies.


### Microsoft Fabric icons in a docs sketch

The docs sketches `fabric_backend/static/needs-hourglass.svg` and `fabric_backend/static/business-flow.svg` (and their
portrait versions), on the docs page "Business value", and `fabric_backend/static/assistant-business-flow.svg` (and its
portrait version), on the docs page "Copilot Studio, Joule and Krusgraph", and `bps-business-flow.svg` and
`mk-business-flow.svg` (and their portrait versions), on the pages about Business Process Solutions and Measure Killer,
and `business-first-hood.svg`, `business-first-owners.svg` and `business-first-trace.svg` (and their portrait versions),
on the docs page "Business first",
embed Microsoft's Fabric icons from the same package,
`@fabric-msft/svg-icons@12.0.0`: data agent, report, data science, notebook, ontology, OneLake, mirrored database, Copy
job, semantic model, Power BI, Copilot, lakehouse and Fabric. Their paths are copied unchanged and only scaled evenly, each with
the product or item name beside it. Terms: Microsoft Learn, *Microsoft Fabric product,
experience, and item icons* (https://learn.microsoft.com/fabric/fundamentals/icons): "Microsoft permits the use of these
icons in architectural diagrams, training materials, or documentation"; Microsoft reserves all other rights. No
Microsoft icon stands for Krusgraph. Microsoft, Microsoft Fabric, OneLake and Power BI are trademarks of the Microsoft
group of companies.


### Microsoft Fabric item icons in the docs architecture diagram

The diagram "What the app reads and builds" on the docs page `/docs/concepts/architecture` (round
ARCH1 (2), `fabric_backend/fabric_diagram.py`) shows nine of Microsoft's Fabric item icons from the npm package
`@fabric-msft/svg-icons@13.0.0`, stored in `fabric_backend/static/fabric-icons/` and copied byte for byte from the
package's `svg/` folder: `lakehouse_48_item.svg`, `data_warehouse_48_item.svg`, `sql_database_48_item.svg`,
`notebook_48_item.svg`, `pipeline_48_item.svg`, `semantic_model_48_item.svg`, `report_48_item.svg`,
`data_agent_48_item.svg` and `ontology_48_item.svg`. `manifest.json` in that folder names each file with its SHA-256
and the item name shown beside it, and `README.md` there quotes the terms. They are shown unchanged, only scaled evenly,
each with its item name beside it, in documentation only: in that diagram, and (round ICON1) three of them, Lakehouse,
Warehouse and SQL database, in the docs sketches `fabric_backend/static/hosted-architecture.svg` and
`fabric_backend/static/mcp-call.svg` (and their portrait versions), which hold a copy of each icon's markup, unchanged.
**These files, and the copies of their markup in those four sketches, are not under this repository's MIT
licence.** The package's `package.json` says MIT, but the tarball holds no licence file, so the terms relied on are
Microsoft Learn's, *Microsoft Fabric product, experience, and item icons*
(https://learn.microsoft.com/fabric/fundamentals/icons): "Microsoft permits the use of these icons in architectural
diagrams, training materials, or documentation"; Microsoft reserves all other rights. No Microsoft icon stands for
Krusgraph. Microsoft, Microsoft Fabric and Power BI are trademarks of the Microsoft group of companies.


### Microsoft Fabric icons in the VIS1 films

The nine films of round VIS1 and their three Swedish versions of round VIS2-SV (`social/films/2026-12-05-vis1-*`,
drafts) show six of Microsoft's Fabric icons from the
same package, `@fabric-msft/svg-icons@12.0.0`. The files are stored in `social/films/2026-12-05-vis1-source/icons/`,
copied byte for byte from the package: `one_lake_48_color.svg`, `lakehouse_64_item.svg`, `pipeline_64_item.svg`,
`semantic_model_64_item.svg`, `report_64_item.svg` and `ontology_64_item.svg`. They are shown unchanged, only scaled
evenly, each with the product or item name beside it. Since round LANG2 the voiced films are also shown on the website,
on the pages `/de`, `/ch` and `/dk`, and since round VIS2-SV the Swedish ones on `/sv`
(`fabric_backend/static/media/krusgraph-vis1-*`), with the same icons and a note under
them that the icons are used unchanged for training purposes. Terms: Microsoft Learn, *Microsoft Fabric product,
experience, and item icons* (https://learn.microsoft.com/fabric/fundamentals/icons): "Microsoft permits the use of these
icons in architectural diagrams, training materials, or documentation"; Microsoft reserves all other rights. No
Microsoft icon stands for Krusgraph. Microsoft, Microsoft Fabric, OneLake and Power BI are trademarks of the Microsoft
group of companies.

## The container image

| Component | Source | Licence |
| --- | --- | --- |
| `python:3.12-slim-bookworm` | the official Docker image (`Dockerfile`, `FROM`) | Python: the PSF licence; Debian bookworm: the licences of its packages (`/usr/share/doc/*/copyright` in the image) |
| `msodbcsql18` (ODBC Driver 18 for SQL Server) | `packages.microsoft.com`, installed with `ACCEPT_EULA=Y` in the `Dockerfile` | Microsoft's end-user licence agreement for the driver, accepted at build time; not open source |
| `unixodbc-dev`, `gcc`, `curl`, `gnupg2`, `ca-certificates`, `apt-transport-https` | Debian bookworm packages, installed by the `Dockerfile` | each package's own licence, in `/usr/share/doc/<package>/copyright` inside the image; this script does not read the image, so no licence is written here |

## Licences this repository does not take code from

No dependency above is under the AGPL or the SSPL, and the script stops if one appears. Code under those licences is not
copied into this repository either (`CONTRIBUTING.md`, "Reusing external code"). Depending on a package and copying its
code are different acts: this file covers the first; the contributing rules cover the second.
"""


def build(from_installed: bool) -> str:
    pinned = pins(CONSTRAINTS.read_text(encoding="utf-8"))
    ex = extras(PYPROJECT.read_text(encoding="utf-8"))
    pinned_names = {n for n, _ in pinned}
    lines = [HEAD.rstrip("\n")]
    for name, version in pinned:
        info = installed(name, version) if from_installed else fetch(PYPI.format(name=name, version=version))
        lic = licence_from(info)
        if any(bad in lic.upper() for bad in REFUSED):
            raise SystemExit(f"{name}=={version} is under {lic}: not accepted (CONTRIBUTING.md, Reusing external code)")
        lines.append(row(name, version, info))
    unpinned: dict[str, list[str]] = {}
    for extra, names in ex.items():
        for n in names:
            if n not in pinned_names:
                unpinned.setdefault(n, []).append(extra)
    lines.append(EXTRAS_HEAD.rstrip("\n"))
    for name in sorted(unpinned):
        info = installed(name, None) if from_installed else fetch(PYPI_LATEST.format(name=name))
        lic = licence_from(info)
        if any(bad in lic.upper() for bad in REFUSED):
            raise SystemExit(f"{name} (extra {', '.join(unpinned[name])}) is under {lic}: not accepted (CONTRIBUTING.md, Reusing external code)")
        files = ", ".join(f"`{f}`" for f in (info.get("license_files") or [])) or "—"
        home = home_of(info)
        home_cell = f"[{re.sub(r'^https?://', '', home).rstrip('/')}]({home})" if home else "—"
        lines.append(f"| [{name}](https://pypi.org/project/{name}/) | {', '.join(unpinned[name])} | {lic} | {files} | {home_cell} |")
    lines.append(VENDORED)
    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="compare with the committed file; exit 1 when it differs")
    ap.add_argument("--from-installed", action="store_true", help="read the installed packages' metadata instead of PyPI")
    args = ap.parse_args()
    text = build(args.from_installed)
    if args.check:
        current = OUT.read_text(encoding="utf-8") if OUT.exists() else ""
        if current != text:
            import difflib
            sys.stdout.writelines(difflib.unified_diff(current.splitlines(True), text.splitlines(True), "THIRD_PARTY_NOTICES.md (committed)", "THIRD_PARTY_NOTICES.md (generated)"))
            print("THIRD_PARTY_NOTICES.md is stale: run python tools/third_party_notices.py", file=sys.stderr)
            return 1
        print("THIRD_PARTY_NOTICES.md is up to date")
        return 0
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
