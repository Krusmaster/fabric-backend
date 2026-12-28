"""Round APPOL2: three wording fixes /app shows (verify_build's summary count, the verify card's next steps in plain
words, one colon in a decided link)."""
from fabric_backend import after_create, guided_build, start_flow, verify_build


def _line(state):
    return {"item": "x", "kind": "semantic_model", "state": state, "said": "x: " + state}


def test_verify_summary_says_item_or_items():
    one = verify_build.result([_line(verify_build.VERIFIED)])
    assert one["summary"].startswith("1 item: 1 matches the dry run, 0 differ, 0 not checked.")
    six = verify_build.result([_line(verify_build.VERIFIED)] * 6)
    assert six["summary"].startswith("6 items: 6 match the dry run")
    assert "item(s)" not in one["summary"] + six["summary"]


def test_app_verify_card_says_steps_in_plain_words():
    # the tool and the workload editor keep their own wording
    assert "create_pipeline with run_once=true" in verify_build.RUN_FIX["how"]
    assert after_create.WHY["app"].startswith("Honest:")
    run = {"step": "run_pipeline", "label": "Run the pipeline once", "why": verify_build.RUN_FIX["how"]}
    app = {"step": "app", "label": after_create.LABEL["app"], "why": after_create.WHY["app"]}
    other = {"step": "report", "label": "Create a report on it", "why": after_create.WHY["report"]}
    assert guided_build.step_words(run) == "In Fabric, open the pipeline and choose Run."
    assert guided_build.step_words(app) == "An empty App item and a package with one command; the App opens inside Fabric only."
    assert guided_build.step_words(other) == after_create.WHY["report"]
    for s in (run, app):
        words = guided_build.step_words(s)
        assert "run_once" not in words and "create_" not in words and "Honest" not in words


def test_a_decided_link_has_one_colon():
    said = start_flow._decided_line({"item": "rel:sap_vbap.VBELN>sap_vbak", "review": "accepted"})
    assert said == "sap_vbap.VBELN → sap_vbak: accepted; the next steps use this link."
    assert said.count(":") == 1
    for review in ("rejected", "skipped"):
        assert start_flow._decided_line({"item": "rel:a.b>c", "review": review}).count(":") == 1
    assert start_flow._decided_line({"item": "rel:a.b>c", "review": "skipped"}, sample=False) == \
        "a.b → c: skipped for now; kept open, decide it before you build."
    match = start_flow._decided_line({"item": start_flow.MATCH + "s1.customer>s2.customer", "review": "accepted"})
    assert match.count(":") == 1 and match.endswith("accepted; the next steps combine the sources on it.")
