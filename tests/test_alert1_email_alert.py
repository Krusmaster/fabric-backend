"""ALERT1: the drift monitor's default alert is an e-mail the customer's own Fabric sends (an Office 365 Outlook
activity in the pipeline), with no Key Vault and no webhook. Checks: the activity's shape matches Learn's DataPipeline
definition (Office365Email, IfCondition, Expression, externalReferences, state/onInactiveMarkAs, policy); the recipient
is the signed-in user's own address and is shown in the dry run; the address is never logged; alert_email="off" gives
exactly the pipeline of before; the webhook and the Key Vault paths still work; nothing is sent at build time."""
import json
import logging

import pytest

from fabric_backend import health, monitor
from fabric_backend.infer import PlanInputError

from test_drift_monitor import SRC, WS, Resp, lakehouse, requests, server  # noqa: F401 - the fixture and the mocks

ADDRESS = "alex.doe@alpha.example"
CONN = "0f0f0f0f-1111-2222-3333-444444444444"

# Learn, "DataPipeline definition - Microsoft Fabric REST APIs": the fields each type documents
ACTIVITY_FIELDS = {"name", "type", "state", "onInactiveMarkAs", "dependsOn", "typeProperties", "policy", "externalReferences"}
OFFICE365_FIELDS = {"body", "to", "subject", "from", "cc", "bcc", "sensitivity", "importance", "replyTo", "operationType"}
IF_FIELDS = {"expression", "ifTrueActivities", "ifFalseActivities"}
POLICY_FIELDS = {"timeout", "retry", "retryIntervalInSeconds", "secureInput", "secureOutput"}
CONDITIONS = {"Succeeded", "Failed", "Skipped", "Completed"}


def _check_activity(act: dict) -> None:
    assert set(act) <= ACTIVITY_FIELDS and {"name", "type", "typeProperties"} <= set(act)
    assert act.get("state", "Active") in ("Active", "Inactive") and act.get("onInactiveMarkAs", "Succeeded") in ("Succeeded", "Failed", "Skipped")
    for dep in act.get("dependsOn", []):
        assert set(dep) == {"activity", "dependencyConditions"} and set(dep["dependencyConditions"]) <= CONDITIONS
    assert set(act.get("policy", {})) <= POLICY_FIELDS


def test_the_email_activity_has_learns_documented_shape():
    cond = monitor.email_condition()
    _check_activity(cond)
    assert cond["type"] == "IfCondition" and set(cond["typeProperties"]) <= IF_FIELDS
    assert cond["dependsOn"] == [{"activity": "Check drift", "dependencyConditions": ["Succeeded"]}]
    expr = cond["typeProperties"]["expression"]
    assert set(expr) == {"type", "value"} and expr["type"] == "Expression" and expr["value"].startswith("@")
    assert "pipeline().parameters.alert_email" in expr["value"] and "activity('Check drift').output.result.exitValue" in expr["value"]
    (mail,) = cond["typeProperties"]["ifTrueActivities"]
    _check_activity(mail)
    assert mail["type"] == "Office365Email" and set(mail["typeProperties"]) <= OFFICE365_FIELDS
    assert mail["typeProperties"]["to"] == "@pipeline().parameters.alert_email"
    assert mail["typeProperties"]["subject"].startswith("@json(") and mail["typeProperties"]["body"].startswith("@json(")
    # no connection given: created Inactive and marked Succeeded, so a run is not affected until the owner chooses one
    assert mail["state"] == "Inactive" and mail["onInactiveMarkAs"] == "Succeeded" and "externalReferences" not in mail
    assert mail["policy"]["secureInput"] is True and mail["policy"]["retry"] == 0
    with_conn = monitor.email_activity(CONN)
    assert with_conn["externalReferences"] == {"connection": CONN} and "state" not in with_conn


def test_pipeline_with_the_email_and_without_it():
    before = monitor.pipeline_content("nb-1", WS, "shop_lh.shop")
    off = monitor.pipeline_content("nb-1", WS, "shop_lh.shop", "", "")
    assert off == before and len(before["properties"]["activities"]) == 1 and "alert_email" not in before["properties"]["parameters"]
    on = monitor.pipeline_content("nb-1", WS, "shop_lh.shop", ADDRESS)
    acts = on["properties"]["activities"]
    assert acts[0] == before["properties"]["activities"][0]                      # the notebook activity is unchanged
    assert acts[1] == monitor.email_condition() and on["properties"]["parameters"]["alert_email"] == {"type": "string", "defaultValue": ADDRESS}
    assert on["properties"]["parameters"]["webhook_url"] == {"type": "string", "defaultValue": ""}   # the webhook stays an option
    assert ADDRESS not in json.dumps(acts)                                        # the address is only the parameter's default
    for act in acts:
        _check_activity(act)


def test_the_notebook_hands_alert_title_and_body_to_the_pipeline_and_holds_no_address():
    cells = monitor.notebook_cells(SRC)
    text = "\n".join(c for _, c in cells)
    assert "alert = bool(changes['changed'] or notify == 'always')" in text and "if webhook_url and alert:" in text
    import re
    assert "'alert': alert, 'body':" in text and "alert_email" in text
    assert not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text.replace("fabric-backend @ git+https://github.com/Krusmaster/fabric-backend@", ""))
    ns = {}
    exec("lines = ['a', 'b']\nbody = '\\n'.join('- ' + line for line in lines[:30])", ns)   # the body expression the notebook uses
    assert ns["body"] == monitor.email_body(["a", "b"]) == "- a\n- b"


def test_recipients_signed_in_given_off_and_bad():
    assert monitor.signed_in_address({"preferred_username": ADDRESS}) == ADDRESS
    assert monitor.signed_in_address({"preferred_username": "not an address", "upn": ADDRESS}) == ADDRESS
    assert monitor.signed_in_address({"upn": "alex_alpha.example#EXT#@beta.example"}) == ""
    assert monitor.signed_in_address({}) == "" and monitor.signed_in_address(None) == ""
    assert monitor.alert_recipients(None, ADDRESS) == (ADDRESS, "signed_in")
    assert monitor.alert_recipients("", "") == ("", "none")
    assert monitor.alert_recipients("OFF", ADDRESS) == ("", "off")
    assert monitor.alert_recipients("a@alpha.example, b@alpha.example", ADDRESS) == ("a@alpha.example;b@alpha.example", "given")
    for bad in ("nobody", "a@alpha.example;" * 6, "x@y"):
        with pytest.raises(PlanInputError):
            monitor.alert_recipients(bad, ADDRESS)
    with pytest.raises(PlanInputError):
        monitor.check_connection("not-a-guid")
    assert monitor.check_connection(None) == "" and monitor.check_connection(CONN) == CONN


@pytest.fixture
def signed_in(monkeypatch):
    class V:
        def validate(self, tok):
            assert tok == "user-token"
            return {"preferred_username": ADDRESS, "name": "Alex"}
    monkeypatch.setattr(server.auth, "entra", object())
    monkeypatch.setattr(server.auth, "_validator", V())
    monkeypatch.setattr(server.Auth, "_bearer", staticmethod(lambda ctx: "user-token"))


def test_dry_run_shows_the_signed_in_recipient_and_the_exact_activity_and_logs_no_address(lakehouse, signed_in, monkeypatch, caplog):
    monkeypatch.setattr(requests, "post", lambda *a, **k: pytest.fail("a dry run never posts"))
    with caplog.at_level(logging.DEBUG):
        out = json.loads(server.create_drift_monitor("Sales", "shop_lh", name="m", schema="shop"))
        draft = json.loads(server.drift_monitor_draft("Sales", "shop_lh", schema="shop"))
    for answer in (out, draft):
        alert = answer["alert"]
        assert alert["kind"] == "email" and alert["to"] == ADDRESS and alert["to_from"].startswith("your sign-in")
        assert alert["activity"] == monitor.email_condition() and "Krusgraph never sends e-mail" in alert["sent_by"]
        assert answer["pipeline"]["content"]["properties"]["parameters"]["alert_email"]["defaultValue"] == ADDRESS
        assert ADDRESS in answer["summary"] and "Outlook connection" in answer["set_up_in_fabric"][0]
        assert answer["set_up_in_fabric"][1].startswith("Optional:") and ADDRESS not in answer["notebook"]["content"]
    assert ADDRESS not in caplog.text


def test_alert_email_is_editable_and_off_keeps_the_pipeline_of_before(lakehouse, signed_in):
    given = json.loads(server.create_drift_monitor("Sales", "shop_lh", name="m", schema="shop", alert_email="team@alpha.example",
                                                   alert_connection=CONN))
    assert given["alert"]["to"] == "team@alpha.example" and given["alert"]["to_from"] == "alert_email"
    mail = given["alert"]["activity"]["typeProperties"]["ifTrueActivities"][0]
    assert mail["externalReferences"] == {"connection": CONN} and given["alert"]["set_up_in_fabric"] == []
    off = json.loads(server.create_drift_monitor("Sales", "shop_lh", name="m", schema="shop", alert_email="off"))
    assert off["alert"]["kind"] == "off" and off["pipeline"]["content"] == monitor.pipeline_content(
        "<the notebook's id, filled in when it is created>", WS, "shop_lh.shop")
    assert "webhook_url" in off["set_up_in_fabric"][0]
    bad = json.loads(server.create_drift_monitor("Sales", "shop_lh", name="m", schema="shop", alert_email="nobody"))
    assert bad["kind"] == "bad_input" and "alert_email" in bad["error"]


def test_without_a_sign_in_address_there_is_no_email_and_the_webhook_path_is_as_before(lakehouse):
    out = json.loads(server.drift_monitor_draft("Sales", "shop_lh", schema="shop"))
    assert out["alert"]["kind"] == "off" and "alert_email" not in out["pipeline"]["content"]["properties"]["parameters"]
    assert "webhook_url" in out["set_up_in_fabric"][0]


def test_create_sends_nothing_and_writes_the_email_into_the_pipeline(lakehouse, signed_in, monkeypatch):
    import base64
    calls = []

    def post(url, **k):
        calls.append((url, k.get("json")))
        if url.endswith("/notebooks"):
            return Resp(201, {"id": "nb-1"})
        if url.endswith("/dataPipelines"):
            return Resp(201, {"id": "pl-1"})
        return Resp(200, None)
    monkeypatch.setattr(requests, "get", lambda url, **k: Resp(200, {"value": []}))
    monkeypatch.setattr(requests, "post", post)
    out = json.loads(server.create_drift_monitor("Sales", "shop_lh", name="m", schema="shop", dry_run=False))
    assert out["result"]["status"] == "Succeeded"
    assert all("fabric.microsoft.com" in u for u, _ in calls) and len(calls) == 2      # the two items; no mail, no webhook
    body = next(b for u, b in calls if u.endswith("/dataPipelines"))
    content = json.loads(base64.b64decode(body["definition"]["parts"][0]["payload"]))
    acts = content["properties"]["activities"]
    assert acts[0]["typeProperties"]["notebookId"] == "nb-1" and acts[1]["type"] == "IfCondition"
    assert content["properties"]["parameters"]["alert_email"]["defaultValue"] == ADDRESS


def test_the_key_vault_alert_path_still_works():
    ns = health.namespace()
    ctx = {"run_id": "r1", "checked_at": "2026-12-22T02:00:00Z", "plan_id": "plan-1", "schema_fingerprint": "f"}
    rows = [ns["health_row"](ctx, "keys", "orders", "K2", "fail", 3, 0)]
    posted = []
    msg = ns["alert"]("t", rows, "https://vault.vault.azure.net/", "hook", "fail", lambda v, n: "https://hook.example/x",
                      post=lambda url, card: posted.append(url) or 202)
    assert posted == ["https://hook.example/x"] and "202" in msg and "hook.example" not in msg
    assert ns["alert"]("t", rows, "", "", "fail", lambda v, n: pytest.fail("no vault, no read")).startswith("No alert sent")
