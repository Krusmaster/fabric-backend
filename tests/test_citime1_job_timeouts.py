"""Round CITIME1 (26 December 2026): every job in .github/workflows has a timeout-minutes, so a runner that hangs
(actions/checkout stood still for 63 and for 224 minutes in runs 51755773176 and 51853146577) is stopped by the job's
own limit and not by GitHub's default of 360 minutes. A job can be left without one only through EXEMPT, with a reason."""
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.y*ml"))
GITHUB_DEFAULT = 360   # minutes; a job without timeout-minutes runs this long before GitHub cancels it

# "<workflow file>:<job id>" -> why the job has no timeout-minutes.
EXEMPT: dict[str, str] = {
    # tests/test_wp1_workload_package_ci.py::test_this_round_does_not_change_deploy fails a branch that changes both
    # workload-package.yml and deploy.yml, and CITIME1 changes the former. This is the job that stood still for 224 minutes.
    "deploy.yml:gate": "deploy.yml could not change in the same pull request as workload-package.yml; it needs its own",
}


def _jobs():
    for path in WORKFLOWS:
        for job_id, job in (yaml.safe_load(path.read_text(encoding="utf-8")).get("jobs") or {}).items():
            yield f"{path.name}:{job_id}", job


JOBS = dict(_jobs())


def test_there_are_workflows_and_jobs_to_check():
    assert WORKFLOWS and JOBS


@pytest.mark.parametrize("key", sorted(JOBS))
def test_every_job_has_a_timeout_or_an_exemption_with_a_reason(key):
    job = JOBS[key]
    if "uses" in job:   # a reusable workflow is called: timeout-minutes is not allowed there, its own jobs carry them
        assert key in EXEMPT, f"{key} calls a reusable workflow; list it in EXEMPT with a reason"
        return
    if key in EXEMPT:
        assert "timeout-minutes" not in job, f"{key} has a timeout-minutes now; remove it from EXEMPT"
        return
    minutes = job.get("timeout-minutes")
    assert minutes is not None, f"{key} has no timeout-minutes; add one (about three times its longest run) or list it in EXEMPT"
    assert isinstance(minutes, int) and not isinstance(minutes, bool), f"{key}: timeout-minutes must be a whole number, not {minutes!r}"
    assert 1 <= minutes < GITHUB_DEFAULT, f"{key}: timeout-minutes {minutes} is not below GitHub's default of {GITHUB_DEFAULT}"


def test_exemptions_name_real_jobs_and_give_a_reason():
    for key, reason in EXEMPT.items():
        assert key in JOBS, f"EXEMPT names {key}, which is not a job in .github/workflows"
        assert isinstance(reason, str) and len(reason.strip()) >= 20, f"EXEMPT[{key!r}] needs a reason in words"


def test_step_timeouts_are_whole_minutes_within_the_job_limit():
    for key, job in JOBS.items():
        for step in job.get("steps") or []:
            if "timeout-minutes" in step:
                minutes = step["timeout-minutes"]
                assert isinstance(minutes, int) and not isinstance(minutes, bool) and minutes >= 1, (key, step)
                assert minutes <= job.get("timeout-minutes", GITHUB_DEFAULT), (key, step)
