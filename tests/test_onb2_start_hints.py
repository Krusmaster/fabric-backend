"""ONB2: Conditional Access gets its own hint (kind stays mfa), hints link the first-time errors page itself, and step 1
of the start tool says something of its own when no workspace is visible or none has a capacity."""
from fabric_backend import entra, errors, start_flow as sf


def test_conditional_access_keeps_kind_mfa_with_its_own_hint():
    for code in errors.CA_CODES:
        a = errors.explain(entra.TokenError(f"on-behalf-of failed: AADSTS{code}: blocked by Conditional Access policies."))
        assert a["kind"] == "mfa", code
        assert a["hint"].startswith(errors.CA_HINT) and "Conditional Access" in a["error"], code
        assert "multi-factor" not in a["hint"] and "MCP client" in a["hint"], code
        assert a["hint"].endswith("/docs/get-started/first-time-errors"), code      # K5
    bare = errors.explain(entra.TokenError("interaction_required: access has been blocked by Conditional Access policies"))
    assert bare["kind"] == "mfa" and bare["hint"].startswith(errors.CA_HINT)


def test_multifactor_codes_keep_the_mfa_hint():
    for code in errors.MFA_CODES:
        a = errors.explain(entra.TokenError(f"on-behalf-of failed: interaction_required — AADSTS{code}: Due to a "
                                            "configuration change made by your administrator such as a Conditional "
                                            "Access policy, you must use multi-factor authentication"))
        assert a["kind"] == "mfa" and a["hint"].startswith(errors.HINTS["mfa"]), code
    assert "530032" not in errors.MFA_CODES and "53003" not in errors.MFA_CODES


def test_docs_url_links_the_page_and_keeps_other_anchors(monkeypatch):
    monkeypatch.delenv("MCP_PUBLIC_URL", raising=False)        # the page itself and /support: tests/test_site.py
    assert errors.docs_url("first-time-errors") == "https://krusgraph.com/docs/get-started/first-time-errors"
    assert errors.docs_url("tool-reference") == "https://krusgraph.com/docs#tool-reference"
    assert errors.docs_url() == "https://krusgraph.com/docs"


def test_step_1_with_no_workspaces_says_why_and_offers_the_sample_first():
    a = sf.guide(options={"step": "workspace", "items": []})
    assert a["stage"] == "workspace"
    assert a["say"].startswith("Hi! Your account sees no Fabric workspaces yet.")
    assert "role" in a["say"] and "capacity" in a["say"] and "sample" in a["say"]
    assert a["actions"][0]["arguments"] == {"sample": True} and not a["actions"][0].get("more")
    assert any(x.get("tool") == "list_workspaces" for x in a["actions"])
    assert a["learn"].startswith("https://learn.microsoft.com/")


def test_step_1_with_no_capacity_anywhere_says_so_and_puts_the_sample_first():
    nocap = "no capacity: nothing can run here"
    a = sf.guide(options={"step": "workspace", "items": [{"name": "a", "hint": nocap}, {"name": "b", "hint": nocap}]})
    assert a["say"].startswith("Hi! None of your workspaces is on a Fabric capacity")
    assert errors.WORKSPACE_TYPE_PATH in a["say"] and a["learn"] == errors.LEARN_REASSIGN
    assert a["actions"][0]["arguments"] == {"sample": True} and not a["actions"][0].get("more")
    assert [x["label"] for x in a["actions"] if x["kind"] == "choose"] == ["a", "b"]
    assert a["next_waits"]["why"]


def test_unchanged_cases_stay_as_they_were():
    plain = sf.guide()
    assert plain["say"] == "Hi! Which workspace shall we start in?" and "learn" not in plain
    assert [x.get("tool") for x in plain["actions"]] == ["list_workspaces", "start"]
    mixed = sf.guide(options={"step": "workspace", "items": [{"name": "x", "hint": ""}, {"name": "y", "hint": ""},
                                                             {"name": "z", "hint": "no capacity: nothing can run here"}]})
    assert mixed["say"] == "Hi! Which workspace shall we start in?" and "learn" not in mixed
    assert mixed["actions"][-1]["arguments"] == {"sample": True} and mixed["actions"][-1]["more"] is True
