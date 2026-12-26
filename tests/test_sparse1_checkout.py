"""Round SPARSE1 (26 December 2026): no workflow job downloads the film sources. social/films holds about 1.8 GB of
.mp4 files that no job reads, and every actions/checkout fetched them. Each checkout step is now a sparse checkout
without social/**/*.mp4 (the action then fetches with a partial-clone filter, so the files are not downloaded at all)
and has its own timeout-minutes. A step can be left as it was only through EXEMPT, with a reason."""
import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.y*ml"))
EVERYTHING_BUT_THE_FILMS = ["/*", "!/social/**/*.mp4"]
STEP_LIMIT = {False: 5, True: 10}   # minutes; True: the full history (fetch-depth: 0)

# "<workflow file>:<job id>" -> why its checkout fetches social/**/*.mp4.
EXEMPT: dict[str, str] = {}


def _checkouts():
    for path in WORKFLOWS:
        for job_id, job in (yaml.safe_load(path.read_text(encoding="utf-8")).get("jobs") or {}).items():
            for n, step in enumerate(s for s in job.get("steps") or [] if re.match(r"actions/checkout@", s.get("uses", ""))):
                yield f"{path.name}:{job_id}" + (f":{n + 1}" if n else ""), step


CHECKOUTS = dict(_checkouts())


def _patterns(step) -> list[str]:
    return [line.strip() for line in str((step.get("with") or {}).get("sparse-checkout") or "").splitlines() if line.strip()]


def _leaves_out_the_films(step) -> bool:
    """True for the two forms in use: everything but the films, or a list of named folders outside social/."""
    w = step.get("with") or {}
    patterns = _patterns(step)
    if not patterns or w.get("sparse-checkout-cone-mode") is not False:
        return False
    if patterns == EVERYTHING_BUT_THE_FILMS:
        return True
    return all(re.fullmatch(r"/[A-Za-z0-9_.-]+/", p) and p != "/social/" for p in patterns)


def test_there_are_checkout_steps_to_check():
    assert WORKFLOWS and len(CHECKOUTS) >= 10


@pytest.mark.parametrize("key", sorted(CHECKOUTS))
def test_every_checkout_leaves_out_the_films_or_has_an_exemption_with_a_reason(key):
    step = CHECKOUTS[key]
    if key in EXEMPT:
        assert not _leaves_out_the_films(step), f"{key} leaves out the films now; remove it from EXEMPT"
        return
    assert _leaves_out_the_films(step), (
        f"{key}: the checkout needs sparse-checkout-cone-mode: false and the sparse-checkout patterns "
        f"{EVERYTHING_BUT_THE_FILMS} (or only named folders outside social/), or a line in EXEMPT with a reason")
    # a filter replaces the action's own blob:none; only one that still leaves out blobs keeps the films away
    assert re.fullmatch(r"blob:(none|limit=\d+[km]?)", str((step.get("with") or {}).get("filter", "blob:none"))), key
    assert not (step.get("with") or {}).get("lfs"), key


@pytest.mark.parametrize("key", sorted(CHECKOUTS))
def test_every_checkout_step_has_its_own_timeout(key):
    step = CHECKOUTS[key]
    full_history = (step.get("with") or {}).get("fetch-depth") == 0
    minutes = step.get("timeout-minutes")
    assert isinstance(minutes, int) and not isinstance(minutes, bool), f"{key}: the checkout step needs a timeout-minutes"
    assert 1 <= minutes <= STEP_LIMIT[full_history], f"{key}: {minutes} minutes is above {STEP_LIMIT[full_history]}"


def test_a_checkout_of_the_full_history_keeps_the_text_files_of_the_history():
    """sitemap_dates.py (deploy.yml) reads old versions of DOCS.md with git log -L; with those left out of the fetch it
    would fetch them one at a time, and its step has two minutes. So the limit stays well above the file's size."""
    deep = {k: s for k, s in CHECKOUTS.items() if (s.get("with") or {}).get("fetch-depth") == 0}
    assert "deploy.yml:deploy" in deep
    docs = (ROOT / "fabric_backend" / "page_templates" / "DOCS.md").stat().st_size
    for key, step in deep.items():
        m = re.fullmatch(r"blob:limit=(\d+)m", str(step["with"].get("filter")))
        assert m, f"{key}: a checkout with fetch-depth: 0 needs filter: blob:limit=<n>m, not the action's blob:none"
        assert int(m.group(1)) * 1024 * 1024 >= 2 * docs, f"{key}: DOCS.md is {docs} bytes; raise the filter's limit"


def test_the_deploy_gate_checks_out_what_auto_deploy_imports():
    assert _patterns(CHECKOUTS["deploy.yml:gate"]) == ["/deploy/"]
    source = (ROOT / "deploy" / "auto_deploy.py").read_text(encoding="utf-8")
    local = [m for m in re.findall(r"^(?:import|from)\s+([A-Za-z_][\w.]*)", source, flags=re.M)
             if (ROOT / "deploy" / f"{m.split('.')[0]}.py").exists()]
    assert local == ["azure_containerapp"]          # its one local import, found through deploy/ on sys.path
    for m in re.findall(r"^(?:import|from)\s+([A-Za-z_][\w.]*)", source, flags=re.M):
        top = m.split(".")[0]
        assert not (ROOT / top).is_dir() and not (ROOT / f"{top}.py").exists(), f"auto_deploy.py imports {m} from outside deploy/"


def test_what_tests_and_notices_read_under_social_is_still_checked_out():
    """The sparse patterns leave out .mp4 only: the subtitle files tests/test_lang2_vision_films.py compares and the
    icons NOTICE and THIRD_PARTY_NOTICES.md name are other file types."""
    assert not any(p.endswith((".vtt", ".svg", ".png")) or p == "!/social/" for p in EVERYTHING_BUT_THE_FILMS)
    named = set(re.findall(r"social/[\w./-]+", (ROOT / "NOTICE").read_text(encoding="utf-8")
                           + (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")))
    assert named and not [p for p in named if p.endswith(".mp4")]


def test_exemptions_name_real_checkouts_and_give_a_reason():
    for key, reason in EXEMPT.items():
        assert key in CHECKOUTS, f"EXEMPT names {key}, which is not a checkout step in .github/workflows"
        assert isinstance(reason, str) and len(reason.strip()) >= 20, f"EXEMPT[{key!r}] needs a reason in words"
