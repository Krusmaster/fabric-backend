"""Round DEPLOYGATE1 (26 December 2026): the `gate` job of .github/workflows/deploy.yml has a timeout-minutes. It stood
still for 224 minutes in actions/checkout (run 51853146577); its other runs end in under two minutes. A job without a
limit runs until GitHub's default of 360 minutes, and deploy.yml lets one deployment run at a time, so a gate that
hangs holds every later deployment back."""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
GATE = yaml.safe_load((ROOT / ".github" / "workflows" / "deploy.yml").read_text(encoding="utf-8"))["jobs"]["gate"]


def test_the_gate_job_has_a_timeout_between_5_and_30_minutes():
    minutes = GATE.get("timeout-minutes")
    assert minutes is not None, "deploy.yml: the gate job has no timeout-minutes"
    assert isinstance(minutes, int) and not isinstance(minutes, bool), f"timeout-minutes must be a whole number, not {minutes!r}"
    assert 5 <= minutes <= 30, f"timeout-minutes {minutes} is outside 5 to 30"
