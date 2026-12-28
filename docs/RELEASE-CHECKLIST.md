# Release checklist

Round REL081, 28 December 2026. The steps to release a version, here 0.8.1. Only the maintainer does them. Every other page
that mentions a release points here. For a later version, start at [The next version](#the-next-version), then use the same
steps with its number.

**What a tag does.** Pushing `v0.8.1` starts one workflow, `.github/workflows/sbom.yml`. It checks the version and the
changelog, builds the server image without sending it anywhere, and keeps lists of what the software is built from (SBOM)
for 90 days. It deploys nothing: krusgraph.com follows `main`. It sends nothing to PyPI, a container registry or the MCP
Registry. GitHub itself then offers the source at that tag to anyone, as a zip and through Git.

## Before the tag

**1. Rehearse the image step.** That part of the workflow has not run yet. Open
[Actions → SBOM](https://github.com/Krusmaster/fabric-backend/actions/workflows/sbom.yml), choose **Run workflow** on `main`,
and wait for green. It publishes nothing. If it is red, stop here: no tag has been made.

**2. Get a small copy of the repository**, without the files (a full copy is about 2 GB). On Windows, use Git Bash.

```bash
git clone --filter=blob:none --no-checkout https://github.com/Krusmaster/fabric-backend krusgraph-release && cd krusgraph-release
```

**3. Find the commit to tag.** It is the last one that changed `CHANGELOG.md`, so the notes and the code say the same thing.

```bash
COMMIT=$(git log -1 --format=%H origin/main -- CHANGELOG.md) && git log -1 --format='%H %cs %s' "$COMMIT"
```

**4. Check it.** The three version lines say 0.8.1, the heading is `## 0.8.1`, and the last command shows only `README.md`.

```bash
git show "$COMMIT:pyproject.toml" | grep '^version'
git show "$COMMIT:fabric_backend/__init__.py" | grep '^__version__'
git show "$COMMIT:server.json" | grep '"version"'
git show "$COMMIT:CHANGELOG.md" | grep -m1 '^## '
git ls-tree --name-only "$COMMIT" changelog.d/
```

Then open `https://github.com/Krusmaster/fabric-backend/commit/<the id from step 3>` and see that its checks are green.

There is no date to fill in: the heading says that the tag dates it. Changes merged after that commit wait in `changelog.d/`
and belong to the next version. To take them in now, have `python tools/changelog.py --build` run in a pull request, merge
it, and start again at step 3.

## The tag

```bash
git tag -a v0.8.1 -m "Krusgraph 0.8.1" "$COMMIT"
```

```bash
git push origin v0.8.1
```

## After the tag

**1. The workflow.** In [Actions → SBOM](https://github.com/Krusmaster/fabric-backend/actions/workflows/sbom.yml) the run for
`v0.8.1` is green. Its job `release` says that there is no GitHub release yet; that is expected.

**2. The install.** With Python 3.12 or later, in an empty environment. It downloads about 265 MB, and the second line
prints `0.8.1`.

```bash
pip install "fabric-backend @ https://github.com/Krusmaster/fabric-backend/archive/refs/tags/v0.8.1.zip"
```

```bash
python -c "import fabric_backend; print(fabric_backend.__version__)"
```

**3. The GitHub release.** Write the notes to a file. They are the summary only: the whole section is longer than a
release may be.

```bash
git show v0.8.1:CHANGELOG.md | awk '/^## /{p=($2=="0.8.1");next} /^\*\*Every change, newest first/{exit} p' > notes.md
```

Open [Draft a new release](https://github.com/Krusmaster/fabric-backend/releases/new?tag=v0.8.1), check that the tag is `v0.8.1`,
give it the title `v0.8.1`, paste the text of `notes.md`, and choose **Publish release**. This is public, and people who watch the
repository are told.

**4. The SBOM files.** Open the tag's run again and re-run the job `release`. The release then has three files:
`sbom.cdx.json`, `sbom-editor.cdx.json` and `sbom-image.cdx.json`.

**5. The MCP Registry**, when you want it: [INDEXING.md](INDEXING.md), "The founder's steps". It needs the deployed site to
say 0.8.1, not the tag. **A version published there cannot be changed or taken back.**

## Undo

**The workflow is red.** Nothing was published but the tag. When GitHub or the network failed, re-run the job. When the
code or the changelog is wrong, remove the tag, correct `main`, and start again.

**Remove a tag nobody has used.** Delete the GitHub release first, if there is one, on its own page.

```bash
git push origin :refs/tags/v0.8.1 && git tag -d v0.8.1
```

**Someone may have installed it.** Leave the tag where it is and release 0.8.2. A tag that moves gives two people different
code under one number, and the drift monitor's notebooks install the tag every night.

## The next version

In one pull request, in this order:

1. Raise the version in `pyproject.toml`, `fabric_backend/__init__.py`, `server.json` and `fabric_backend/skills/SKILL.md`.
   `server.json` is a protected path, so the pull request needs the label `needs-gustav`.
2. Put a new section at the top of `CHANGELOG.md`: the heading `## X.Y.Z — dated by its tag, vX.Y.Z`, a summary, and last a
   paragraph that starts `**Every change, newest first.**` Start the summary's points with `* `, not `- `.
3. Run `python tools/changelog.py --build`. It puts the waiting changes in the newest section, so the new heading must be
   there first; else they end up under the version that is already out.

Tests stop the pull request when the versions and the newest section disagree (`tests/test_rel081_release.py`).
