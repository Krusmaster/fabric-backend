"""Rounds n61, n62 and n78: the comparison benchmark in examples/benchmark/ is reproducible and says what it measured."""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / "examples" / "benchmark"


def _load():
    spec = importlib.util.spec_from_file_location("n61_benchmark", HERE / "benchmark.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_baseline_is_never_called_power_bi_itself():
    text = (HERE / "README.md").read_text() + (HERE / "benchmark.py").read_text()
    assert "approximation of documented autodetect rules" in text.lower()
    assert "learn.microsoft.com/en-us/power-bi/transform-model/desktop-create-and-manage-relationships" in text


def test_the_run_reproduces_the_committed_results_for_every_set_but_sap():
    """SAPX1: the SAP-shaped set's figures need the SAP pack, which is not in this repository; its full check (results
    and README table) runs with the pack. Every other set's results are reproduced here as committed."""
    res = json.loads(json.dumps(_load().run(), sort_keys=True))
    committed = json.loads((HERE / "results.json").read_text())
    assert set(res) == set(committed) and "sap" in res
    for name in sorted(set(res) - {"sap"}):
        assert res[name] == committed[name], name
