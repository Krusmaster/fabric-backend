Round OS2, 1 December 2026. Updated by round OSUP1, 27 December 2026, and round FIX7, 29 December 2026.

# Submitting the Fabric semantic view converter to apache/ossie-converters

**Status, 1 January 2027:** the converter is submitted as a pull request to apache/ossie-converters, approved in review and waiting to be merged. The
checklist below is kept as it was written before that. The test counts in it are from 27 December.

A checklist for the founder. Every step that reaches outside this repository (an email, an issue, a fork, a pull request) is
yours to take, from your own GitHub account.

What the repository asks for was read again on 27 December 2026: apache/ossie-converters at commit
`fd5dee5c480b10713124f924e9a26d921892f21c` (`README.md`, `CONTRIBUTING.md`, `.github/PULL_REQUEST_TEMPLATE.md`, the
issue forms, `dev/check-license`, `dev/check-issue-templates`, `interop/`, `pr-title-check.yml`). Its `ossie` submodule
is pinned at `7a4b0845ecfd11ffbbe1d23cc086398debf96a61`. The contribution rules come from apache/ossie's
`CONTRIBUTING.md` at main, commit `f04ba81e3ba6ada74d7f19208af8709bedb10252`; its schema is the same as the pin's. The
first reading, on 1 December 2026, was at `00bee03` and `31400fe`.

No converter for Fabric semantic views was found upstream on 27 December 2026: not in the files, and not in an issue
or pull request title found by a GitHub search for "fabric", "semantic view" and "lakehouse".

## 0. What the project requires, in short

- **No CLA is needed to contribute.** apache/ossie's CONTRIBUTING: "No CLA is required to contribute. All contributions
  to Apache Ossie are made under the Apache License 2.0. By submitting a pull request or patch, you agree that your
  contribution is licensed under those terms." An ICLA is needed only if you are later elected a committer.
- **No DCO or `Signed-off-by` line** is asked for. Commits should be attributed to their real author.
- **No JIRA.** The project uses GitHub issues and the `dev@ossie.apache.org` mailing list. The README says to
  "coordinate contributions on `dev@ossie.apache.org`", and the mailing list is where decisions are recorded.
- **New converters:** the repository's CONTRIBUTING has a "New converter" issue form. Adding a converter means also
  updating the labeler, dependabot, a `converter-<name>-ci.yml` workflow and both issue forms' Converter dropdown.
  `dev/check-issue-templates` fails CI otherwise. The interop matrix must also register every converter project
  (`interop/tests/test_foundation.py`). `upstream-wiring.patch` does all of this.
- **ASF headers** are required on all new source files and are checked with Apache RAT (`dev/check-license`). Every
  file here has one. JSON and lock files are excluded by the repository's `.rat-excludes`.
- **PR title** must match `Area: Description` or `type(scope): description` (`pr-title-check.yml`).
- **PR title**: recent pull requests use `type(scope): description`; the prepared title is
  `feat(fabric-semantic-view): add a Microsoft Fabric semantic view converter`.
- **AI-assisted work:** apache/ossie's CONTRIBUTING says "You remain personally responsible for all code you submit"
  and links the [ASF Generative Tooling Guidance](https://www.apache.org/legal/generative-tooling.html) (read on 27
  December 2026). It recommends naming the tool as a token in the commit message, such as
  "Generated-by: <Name of Tool> <Version>". The prepared commit has `Generated-by: Claude Code 2.1.358 (Claude Opus
  5.5)`. The guidance also asks the contributor to check that the tool's terms grant enough rights in the output to
  license it to the ASF.

## 1. Optional: the ASF contributor agreements

- ICLA (individual): <https://www.apache.org/licenses/contributor-agreements.html#clas>. The form is at
  <https://www.apache.org/licenses/icla.pdf>. It is **not required** for this pull request. You only need it if you are
  invited to become a committer.
- The code's copyright holder is Kruse Consulting AB, not you personally. The project says a Corporate CLA (CCLA) "is
  likewise not required for contributions". Signing one would still record on paper that the company lets you
  contribute its code. The same page links the CCLA. This is your choice, and nothing is blocked without it.

## 2. Announce it first (recommended, the project's own process)

1. Subscribe to the list: send an empty email to `dev-subscribe@ossie.apache.org` and answer the confirmation.
2. Optionally open a **New converter** issue in apache/ossie-converters. Fill in: Platform "Microsoft Fabric semantic
   views", Documentation
   <https://learn.microsoft.com/fabric/fundamentals/semantic-views-yaml-reference>, Direction "Both", and tick "I'm
   willing to contribute this converter."
3. Write to `dev@ossie.apache.org`. A draft:

   > Subject: [DISCUSS] A converter for Microsoft Fabric semantic views
   >
   > Hello, I'd like to contribute a converter between Apache Ossie and Microsoft Fabric semantic views (the YAML in
   > a lakehouse's `Context/Semantic Views/` folder that Fabric publishes as a Direct Lake semantic model; Fabric's
   > format is based on Ossie 0.2.0.dev0). It would be a new top-level `fabric-semantic-view/` project, Python and
   > PyYAML like the other spokes, with offline import and export, tests on synthetic fixtures and the TPC-DS example,
   > and registration in the interop matrix. It is separate from the `microsoft/` converter, which covers Power BI
   > semantic models (TMSL/TMDL/PBIP); if the maintainers would rather have it inside `microsoft/`, I can move it.
   > A pull request will follow. — the founder of Krusgraph

## 3. Fork and copy

On GitHub, fork apache/ossie-converters to your own account. Then:

```bash
git clone --recurse-submodules https://github.com/<your-account>/ossie-converters.git
cd ossie-converters
git checkout -b fabric-semantic-view
FB=/path/to/fabric-backend/contrib/ossie-converters          # this folder
cp -r "$FB/fabric-semantic-view" .
cp "$FB/.github/workflows/converter-fabric-semantic-view-ci.yml" .github/workflows/
git apply "$FB/upstream-wiring.patch"                         # labeler, dependabot, issue forms, interop, READMEs
rm -rf fabric-semantic-view/.venv fabric-semantic-view/.pytest_cache
```

Do **not** copy `NOTICE.md`, `README.md`, `SUBMIT.md` or `upstream-wiring.patch` themselves; they belong here.

If `git apply` fails because the repository has moved on, make the same small edits by hand. The patch shows them:

- insert `fabric-semantic-view` in alphabetical order in `.github/labeler.yml`, `.github/dependabot.yml`, both issue
  forms and both path lists in `.github/workflows/interop-ci.yml`;
- add the manifest entry in `interop/manifest.yaml`;
- add the `fabric-semantic-view` native format: three lines in `interop/checks.py` and one in `interop/manifest.py`;
- add two lines in `interop/tests/test_registration.py`;
- add one row in `interop/README.md`;
- raise the converter count from 35 to 36 in both READMEs.

The converter now writes `nonportable_dialects`, which the pinned schema (`7a4b084`) uses. The old
`--dialects-key` option is gone. The reader still accepts `dialects`, and the Fabric files (`*.semantic_view.yaml`)
keep `dialects`, because Fabric uses that key.

A prepared branch also exists outside this repository: round OSUP1 made one commit on top of `fd5dee5`, authored as
Krusmaster with the `Generated-by:` line. It is saved as a git bundle and as `git format-patch` output in the round's
scratchpad. Applying the bundle gives the same tree as the steps above.

## 4. Run the repository's checks

```bash
bash dev/check-issue-templates                                  # labeler, workflows and issue forms agree
(cd fabric-semantic-view && uv lock --check && uv sync && uv run pytest)
uv sync --project interop --locked
uv run --project interop --locked pytest interop/tests -q
uv run --project interop --locked python -m interop --converters fabric-semantic-view,dbt   # optional, report only
bash dev/check-license                                          # Apache RAT; needs Java 11+
```

On 27 December 2026, in a local copy of `fd5dee5` with the submodule at its pin, the results were:

- the converter's tests: 52 passed (also 52 with `OSSIE_ROOT` set to apache/ossie `f04ba81`);
- `interop/tests`: 520 passed and 17 skipped;
- `check-issue-templates`: passed;
- RAT 0.17: no missing headers;
- the PR title regex from `pr-title-check.yml`: matches.

With `snowflake` as the matrix partner, the imported `retail` model fails on Snowflake's side, because that converter
requires a three-part `db.schema.table` source and a view's sources have two parts.

The interop matrix reports `LOSSY` for this converter. That is expected: the converter reports everything a view cannot
hold, and the harness counts each report as a degradation. CI does not run the matrix with `--strict`.

## 5. Open the pull request

Commit as yourself, push to your fork, and open the pull request against `apache/ossie-converters:main`.

**Title** (matches the required pattern):

```
feat(fabric-semantic-view): add a Microsoft Fabric semantic view converter
```

The full body that round OSUP1 prepared is in its `PR.md`. The older draft below is kept for reference.

**Body** (follows the repository's template):

```markdown
## Summary

Adds `fabric-semantic-view/`, a converter between Apache Ossie and Microsoft Fabric semantic views
(preview): the YAML files in a lakehouse's `Context/Semantic Views/<view>/` folder, which Fabric
publishes as a read-only Direct Lake semantic model. Fabric's format is based on Ossie
`0.2.0.dev0` with its own rules (no fields or keys, one column per relationship side, every
relationship active, metrics published only with DAX), per Microsoft's
[semantic view YAML reference](https://learn.microsoft.com/fabric/fundamentals/semantic-views-yaml-reference).

- **Import** (view -> Ossie `0.3.0.dev0`): merges a view split across files as Fabric does;
  every column a relationship or DAX metric uses becomes a field; a relationship's `to` column
  becomes the target's primary key (Fabric requires unique values there); single-table DAX
  aggregations become dataset-scoped metrics with portable SQL beside the DAX; `custom_extensions`
  become `nonportable_extensions` with object `data`.
- **Export** (Ossie -> view): writes only what Fabric publishes, translates single SQL
  aggregations to DAX (`SUM`, `AVG`, `MIN`, `MAX`, `COUNT`, `COUNT(DISTINCT)` ->
  `DISTINCTCOUNTNOBLANK`, `COUNT(*)` -> `COUNTROWS`), keeps existing `DAX` dialect entries, and
  reports everything else with a stable code: composite relationships, second filter paths, query
  sources, computed fields, keys and fields a view cannot hold, metrics without DAX.
- CLI `ossie-fabric-semantic-view import|export` with `--strict`, `--quiet` and `--report`;
  issues print as `[WARNING] CODE: [site] message`, which the interop harness reads.
- Offline; the only runtime dependency is PyYAML.

It is separate from `microsoft/`, which converts Power BI semantic models (TMSL/TMDL/PBIP); a
semantic view is the YAML Fabric compiles into such a model. Happy to fold it into `microsoft/` if
maintainers prefer.

Also wires the converter into the repository as CONTRIBUTING.md asks: labeler, dependabot, a CI
workflow, the issue forms' Converter dropdown, and the interop manifest with a small
`fabric-semantic-view` native format (a view declares no columns, so its members are datasets,
relationships and metrics).

## Related Issues

<!-- the New converter issue, if you opened one, and the dev@ thread -->

## Checklist

### Converters
- [x] Converter logic is updated to reflect spec or ontology changes in [apache/ossie-converters](https://github.com/apache/ossie-converters)
- [x] New converters include tests under the converter's test directory
- [x] If adding a new converter, `.github/labeler.yml`, `.github/dependabot.yml`, a `converter-<name>-ci.yml` workflow and the `Converter` dropdown in `.github/ISSUE_TEMPLATE/bug_report.yml` and `feature_request.yml` are updated for the new path

### Documentation
- [x] The converter's `README.md` is updated to reflect any user-facing changes

### Tests
- [x] All existing tests pass (`pytest` / `mvn verify` / CI green)
- [x] New functionality is covered by tests

### Compliance
- [x] ASF license headers are present on all new source files
- [x] No third-party dependencies are added without PMC/IPMC approval
- [x] If third-party source code is vendored/copied (not just declared as a dependency), `NOTICE` and/or `LICENSE` have been updated per [ASF policy](https://infra.apache.org/licensing-howto.html)

The fixtures are synthetic. Tests validate every Ossie document against the pinned
`core-spec/ossie-schema.json` and convert the TPC-DS example; the `retail` fixture round-trips
byte for byte in both directions. The output has not been published in a Fabric workspace by
these tests. The code was written with AI assistance and reviewed by me; I'm responsible for it.
```

Before you send the body, edit the last sentence to match what you have checked yourself. The dependency line is
ticked because the converter needs only PyYAML, plus pytest and jsonschema for tests. The other converters use the same
ones.

## 6. After you open it

- The repository's CI runs the converter workflow, the interop job, the license check and the title check. A committer
  needs to approve workflows for a first-time contributor, so a wait is normal.
- Reviewers may ask you to move the converter into `microsoft/`, to rename it, or to change how much the converter
  reports. Each of these is a small change here.
- Link the pull request in your `dev@` thread.
