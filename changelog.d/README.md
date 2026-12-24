# Changelog fragments

Each change adds one file here, `<YYYY-MM-DD>-<round>.md` (for example `2026-12-22-cl1.md`), holding exactly the one
line it would have added to `CHANGELOG.md`, starting with `- Round <NAME>: ` or `- `. Never edit `CHANGELOG.md` in a
pull request. `python tools/changelog.py --check` checks the fragments; the maintainer (or a later round) runs
`python tools/changelog.py --build`, which puts them at the top of the newest section of `CHANGELOG.md`, newest first,
and deletes them. Tests that read the changelog read `CHANGELOG.md` with the pending fragments in place.
