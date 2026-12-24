"""SW5: sweep_apply, switching a schedule off after a dry run and a yes per item, with a receipt, and switch_on from the
receipt to put the previous schedule back. Never a delete.

Fabric's Job Scheduler and Power BI's refresh schedule are one fake service (FakeService) holding synthetic schedules
of the shop names in seed.py with invented ids; it answers GET and PATCH as the REST references describe them (an
update of a Job Scheduler schedule takes enabled and configuration and makes the caller its owner; disabling a refresh
schedule keeps its days and times). Covered: the dry run (nothing sent, the exact request, a code per item), a yes per
item (only the confirmed item changes, with its receipt), refused items (not in the dry run, changed since, a bad id, an
item type Krusgraph does not switch, a changed receipt), undo restoring the exact previous schedule (pipeline, notebook
and model), "not enabled", the missing permission (from the token and from the service), the server tool, the
registration behind its own switch, cost_sweep's ids, and the public page. Nothing reaches the network."""
from __future__ import annotations

import copy
import json
import os
import pathlib
import subprocess
import sys

import pytest

from fabric_backend import server, sweep_apply as sa, sweep_readers as sw, switches, tool_listing, tool_status
from test_sw3_cost_sweep import NOW, lonely_notebook

ROOT = pathlib.Path(__file__).resolve().parents[1]
WS = "0f0f0f0f-0000-0000-0000-000000000001"
LH = {"id": "aaaaaaaa-0000-0000-0000-000000000001", "type": "Lakehouse", "displayName": "shop_lh"}
NB = {"id": "bbbbbbbb-0000-0000-0000-000000000001", "type": "Notebook", "displayName": "load_orders"}
PL = {"id": "bbbbbbbb-0000-0000-0000-000000000002", "type": "DataPipeline", "displayName": "nightly_copy"}
SM = {"id": "cccccccc-0000-0000-0000-000000000001", "type": "SemanticModel", "displayName": "sales_model"}
ITEMS = [LH, NB, PL, SM]
S_NB = "dddddddd-0000-0000-0000-000000000001"
S_PL = "dddddddd-0000-0000-0000-000000000002"
DAILY = {"type": "Daily", "times": ["02:00"], "startDateTime": "2026-11-01T00:00:00",
         "endDateTime": "2036-11-01T23:59:00", "localTimeZoneId": "W. Europe Standard Time"}
HOURLY = {"type": "Cron", "interval": 60, "startDateTime": "2026-11-01T06:00:00",
          "endDateTime": "2036-11-01T23:59:00", "localTimeZoneId": "UTC"}
REFRESH = {"enabled": True, "days": ["Monday", "Wednesday", "Friday"], "times": ["05:00", "17:30"],
           "localTimeZoneId": "W. Europe Standard Time", "notifyOption": "MailOnFailure"}
ALL = {"Fabric": {"Item.Read.All", "Item.ReadWrite.All", "DataPipeline.ReadWrite.All", "DataPipeline.Execute.All",
                  "Item.Execute.All"},
       "Power BI": {"Dataset.Read.All", "Dataset.ReadWrite.All"}}
PERSON = "Alpha Tester"


def url_pl(sid=S_PL):
    return f"{sa.FABRIC}/v1/workspaces/{WS}/dataPipelines/{PL['id']}/jobs/execute/schedules/{sid}"


def url_nb(sid=S_NB):
    return f"{sa.FABRIC}/v1/workspaces/{WS}/items/{NB['id']}/jobs/RunNotebook/schedules/{sid}"


URL_SM = f"{sa.POWERBI}/groups/{WS}/datasets/{SM['id']}/refreshSchedule"


class Resp:
    def __init__(self, status, body=None):
        self.status_code, self._body = status, body

    def json(self):
        return copy.deepcopy(self._body)


class FakeService:
    """Schedules by address; GET and PATCH as Fabric's Job Scheduler and Power BI answer them; every call recorded."""

    def __init__(self, refuse: dict | None = None):
        self.store = {
            url_pl(): {"id": S_PL, "enabled": True, "configuration": dict(HOURLY), "owner": {"id": "o-1", "type": "User"}},
            url_nb(): {"id": S_NB, "enabled": True, "configuration": dict(DAILY), "owner": {"id": "o-1", "type": "User"}},
            URL_SM: copy.deepcopy(REFRESH),
        }
        self.calls, self.refuse = [], refuse or {}

    def __call__(self, method, url, json=None):
        self.calls.append((method, url, copy.deepcopy(json)))
        if method == "patch" and url in self.refuse:
            return Resp(*self.refuse[url])
        if url not in self.store:
            return Resp(404, {"errorCode": "EntityNotFound"})
        if method == "get":
            return Resp(200, self.store[url])
        assert method == "patch", method                      # never a delete, a post or anything else
        if url == URL_SM:
            value = json["value"]
            if value.get("enabled") is False:
                assert value == {"enabled": False}             # Power BI: disabling carries no other change
            self.store[url].update(value)
        else:
            assert set(json) == {"enabled", "configuration"}
            self.store[url].update(enabled=json["enabled"], configuration=copy.deepcopy(json["configuration"]),
                                   owner={"id": "o-2", "type": "User"})
        return Resp(200, self.store[url])

    def patches(self):
        return [c for c in self.calls if c[0] == "patch"]


def go(svc, dry_run=True, scopes=ALL, **kw):
    return sa.run(svc, svc, WS, ITEMS, dry_run=dry_run, by=PERSON, scopes=scopes, at="2026-12-01T10:00:00Z", **kw)


def codes(out):
    return {x["target"]: x["confirm"] for x in out["to_confirm"]["items"]}


# ------------------------------------------------------------------ the dry run ------------------------------------------

def test_the_dry_run_reads_and_sends_nothing_and_gives_one_code_per_item():
    svc = FakeService()
    ids = [f"{PL['id']}/{S_PL}", f"{NB['id']}/{S_NB}", f"{SM['id']}/refresh"]
    out = go(svc, switch_off=ids)
    assert out["dry_run"] is True and svc.patches() == [] and out["writes"].startswith("Nothing was written")
    assert [x["status"] for x in out["items"]] == ["ready"] * 3 and "receipts" not in out
    pl, nb, sm = out["items"]
    assert pl["now"] == {"enabled": True, "configuration": HOURLY} and pl["owner_now"] == {"id": "o-1", "type": "User"}
    assert pl["request"] == {"method": "PATCH", "url": url_pl(), "body": {"enabled": False, "configuration": HOURLY}}
    assert nb["request"]["url"] == url_nb() and nb["request"]["body"] == {"enabled": False, "configuration": DAILY}
    assert sm["request"] == {"method": "PATCH", "url": URL_SM, "body": {"value": {"enabled": False}}}
    assert sm["now"] == REFRESH and sm["item"] == {"id": SM["id"], "name": "sales_model", "type": "SemanticModel"}
    assert pl["needs"] == "(DataPipeline.Execute.All or Item.Execute.All) and (DataPipeline.ReadWrite.All or Item.ReadWrite.All)"
    assert nb["needs"] == "Item.Execute.All and Item.ReadWrite.All" and sm["needs"] == "Dataset.ReadWrite.All"
    assert len(set(codes(out).values())) == 3 and all(c.startswith("off-") for c in codes(out).values())
    assert "each item on its own" in out["to_confirm"]["says"] and "deletes" in out["never"]
    assert "consent" not in out and "kind" not in out
    assert go(FakeService(), switch_off=ids) == out                               # the same reads, the same answer


def test_nothing_named_and_too_many_are_said():
    out = go(FakeService())
    assert out["kind"] == "nothing_named" and "cost_sweep" in out["hint"]
    out = go(FakeService(), switch_off=[f"{PL['id']}/{S_PL}"] * (sa.MAX_ITEMS + 1))
    assert out["kind"] == "too_many"


# ------------------------------------------------------------------ a yes per item --------------------------------------

def test_only_the_item_the_person_said_yes_to_is_switched_off_with_its_receipt():
    svc = FakeService()
    ids = [f"{PL['id']}/{S_PL}", f"{SM['id']}/refresh"]
    dry = go(svc, switch_off=ids)
    yes = [codes(dry)[ids[0]]]                                                    # yes to the pipeline only
    out = go(svc, dry_run=False, switch_off=ids, confirmed=yes)
    pl, sm = out["items"]
    assert pl["status"] == "switched_off" and sm["status"] == "refused" and sm["kind"] == "not_confirmed"
    assert svc.patches() == [("patch", url_pl(), {"enabled": False, "configuration": HOURLY})]
    assert svc.store[url_pl()]["enabled"] is False and svc.store[url_pl()]["configuration"] == HOURLY
    assert svc.store[URL_SM]["enabled"] is True                                   # untouched
    r = pl["receipt"]
    assert r == out["receipts"][0] and r["verified"] is True
    assert (r["action"], r["at"], r["by"], r["target"]) == ("switch_off", "2026-12-01T10:00:00Z", PERSON, ids[0])
    assert r["item"] == {"id": PL["id"], "name": "nightly_copy", "type": "DataPipeline", "schedule_id": S_PL}
    assert r["previous"] == {"enabled": True, "configuration": HOURLY}
    assert r["after"] == {"enabled": False, "configuration": HOURLY}
    assert r["request"]["body"] == {"enabled": False, "configuration": HOURLY}
    assert r["receipt"] == sa.receipt_id(r) and r["undo"]["tool"] == "sweep_apply"
    assert r["undo"]["switch_on"] == [{k: r[k] for k in ("receipt",) + sa.RECEIPT_FIELDS}]
    assert out["receipt_markdown"].startswith(sa.MARKDOWN_HEAD) and PERSON in out["receipt_markdown"]
    assert "Keep the receipts" in out["keep"] and out["writes"].startswith("1 schedule(s) changed")


def test_without_a_name_in_the_token_the_receipt_says_so():
    svc = FakeService()
    ids = [f"{NB['id']}/{S_NB}"]
    out = sa.run(svc, svc, WS, ITEMS, switch_off=ids, dry_run=False, confirmed=list(codes(go(svc, switch_off=ids)).values()),
                 scopes=ALL)
    assert out["receipts"][0]["by"] == "the signed-in user (name not in the token)" and out["receipts"][0]["at"].endswith("Z")


# ------------------------------------------------------------------ refused items ---------------------------------------

def test_an_item_not_in_the_dry_run_is_refused_and_nothing_is_sent():
    svc = FakeService()
    dry = go(svc, switch_off=[f"{PL['id']}/{S_PL}"])
    out = go(svc, dry_run=False, switch_off=[f"{NB['id']}/{S_NB}"], confirmed=list(codes(dry).values()))
    [nb] = out["items"]
    assert nb["status"] == "refused" and nb["kind"] == "not_confirmed" and "confirm" not in nb
    assert svc.patches() == [] and out["writes"] == "Nothing was written." and "receipts" not in out
    out = go(svc, dry_run=False, switch_off=[f"{PL['id']}/{S_PL}"])                 # no confirmed at all
    assert out["items"][0]["kind"] == "not_confirmed" and svc.patches() == []


def test_a_schedule_changed_since_the_dry_run_needs_a_new_yes():
    svc = FakeService()
    ids = [f"{PL['id']}/{S_PL}"]
    dry = go(svc, switch_off=ids)
    svc.store[url_pl()]["configuration"] = {**HOURLY, "interval": 120}             # someone changed it in Fabric
    out = go(svc, dry_run=False, switch_off=ids, confirmed=list(codes(dry).values()))
    assert out["items"][0]["kind"] == "not_confirmed" and svc.patches() == []


def test_bad_ids_unknown_items_and_other_item_types_are_refused():
    svc = FakeService()
    out = go(svc, switch_off=["nightly_copy", f"{PL['id']}/refresh", f"{LH['id']}/{S_PL}",
                              f"eeeeeeee-0000-0000-0000-000000000001/{S_PL}", f"{PL['id']}/dddddddd-0000-0000-0000-00000000000f",
                              f"{PL['id']}/{S_PL}", f"{PL['id']}/{S_PL}"])
    kinds = [x.get("kind") or x["status"] for x in out["items"]]
    assert kinds == ["bad_id", "unsupported", "unsupported", "not_found", "not_found", "ready", "duplicate"]
    assert out["items"][4]["http"] == 404 and svc.patches() == []
    assert [x["target"] for x in out["to_confirm"]["items"]] == [f"{PL['id']}/{S_PL}"]


def test_a_refusal_for_the_role_is_no_access_not_consent():
    svc = FakeService(refuse={url_pl(): (403, {"errorCode": "InsufficientPrivileges"})})
    ids = [f"{PL['id']}/{S_PL}"]
    out = go(svc, dry_run=False, switch_off=ids, confirmed=list(codes(go(svc, switch_off=ids)).values()))
    assert out["items"][0]["kind"] == "no_access" and "kind" not in out
    svc = FakeService(refuse={url_pl(): (401, {"errorCode": "TokenExpired"})})
    out = go(svc, dry_run=False, switch_off=ids, confirmed=list(codes(go(svc, switch_off=ids)).values()))
    assert out["items"][0]["kind"] == "sign_in" and "kind" not in out
    svc = FakeService(refuse={url_pl(): (500, {})})
    out = go(svc, dry_run=False, switch_off=ids, confirmed=list(codes(go(svc, switch_off=ids)).values()))
    assert out["items"][0]["status"] == "failed" and out["items"][0]["http"] == 500 and "receipts" not in out


# ------------------------------------------------------------------ not enabled -----------------------------------------

def test_a_schedule_that_is_off_already_answers_not_enabled():
    svc = FakeService()
    svc.store[url_nb()]["enabled"] = False
    svc.store[URL_SM]["enabled"] = False
    ids = [f"{NB['id']}/{S_NB}", f"{SM['id']}/refresh"]
    for dry_run in (True, False):
        out = go(svc, dry_run=dry_run, switch_off=ids, confirmed=["off-0000000000"])
        assert [x["status"] for x in out["items"]] == ["not_enabled", "not_enabled"]
        assert all("nothing to switch off" in x["says"] for x in out["items"]) and "confirm" not in out["items"][0]
    assert svc.patches() == []


# ------------------------------------------------------------------ undo ------------------------------------------------

@pytest.mark.parametrize("target,url", [(f"{PL['id']}/{S_PL}", url_pl()), (f"{NB['id']}/{S_NB}", url_nb()),
                                        (f"{SM['id']}/refresh", URL_SM)])
def test_switch_on_restores_the_exact_previous_schedule(target, url):
    svc = FakeService()
    before = copy.deepcopy(svc.store[url])
    off = go(svc, dry_run=False, switch_off=[target], confirmed=list(codes(go(svc, switch_off=[target])).values()))
    assert svc.store[url]["enabled"] is False
    receipt = off["receipts"][0]
    back = receipt["undo"]["switch_on"]
    dry = go(svc, switch_on=back)
    [row] = dry["items"]
    assert row["status"] == "ready" and row["action"] == "switch_on" and row["confirm"].startswith("on-")
    assert row["previous"] == receipt["previous"] and len(svc.patches()) == 1
    on = go(svc, dry_run=False, switch_on=back, confirmed=[row["confirm"]])
    [done] = on["items"]
    assert done["status"] == "switched_on" and done["receipt"]["verified"] is True and "undo" not in done["receipt"]
    restored = {k: v for k, v in svc.store[url].items() if k != "owner"}
    assert restored == {k: v for k, v in before.items() if k != "owner"}           # exactly as before, owner apart
    assert "owner" in row["keeps"]
    if url == URL_SM:
        assert svc.patches()[-1][2] == {"value": {**{k: REFRESH[k] for k in sa.REFRESH_KEYS}, "enabled": True}}
    assert go(svc, switch_on=back)["items"][0]["status"] == "already_on"


def test_switch_on_refuses_a_changed_schedule_or_a_changed_receipt():
    svc = FakeService()
    target = f"{PL['id']}/{S_PL}"
    off = go(svc, dry_run=False, switch_off=[target], confirmed=list(codes(go(svc, switch_off=[target])).values()))
    back = off["receipts"][0]["undo"]["switch_on"]
    svc.store[url_pl()]["configuration"] = {**HOURLY, "interval": 15}
    out = go(svc, switch_on=back)
    assert out["items"][0]["kind"] == "changed_since" and "to_confirm" not in out
    svc.store[url_pl()]["configuration"] = dict(HOURLY)
    tampered = [{**back[0], "previous": {"enabled": True, "configuration": {**HOURLY, "interval": 1}}}]
    assert go(svc, switch_on=tampered)["items"][0]["kind"] == "receipt_changed"
    other_ws = [{**back[0], "workspace": "0f0f0f0f-0000-0000-0000-000000000009"}]
    other_ws[0]["receipt"] = sa.receipt_id(other_ws[0])
    assert go(svc, switch_on=other_ws)["items"][0]["kind"] == "receipt_mismatch"
    assert len(svc.patches()) == 1


# ------------------------------------------------------------------ consent ---------------------------------------------

def test_without_the_permission_in_the_token_the_answer_is_consent_naming_it():
    svc = FakeService()
    hosted_today = {"Fabric": {"Item.Read.All", "Item.ReadWrite.All", "DataPipeline.ReadWrite.All"},
                    "Power BI": {"Dataset.Read.All"}}
    ids = [f"{PL['id']}/{S_PL}", f"{NB['id']}/{S_NB}", f"{SM['id']}/refresh"]
    dry = go(svc, switch_off=ids, scopes=hosted_today)
    assert [x["consent"]["scope"] for x in dry["items"]] == ["DataPipeline.Execute.All", "Item.Execute.All",
                                                              "Dataset.ReadWrite.All"]
    assert dry["kind"] == "consent" and dry["scope"] == "DataPipeline.Execute.All" and "error" not in dry
    assert "Schedule pane" in dry["items"][0]["consent"]["hint"] and len(dry["items"][0]["consent"]["admin"]["steps"]) == 4
    out = go(svc, dry_run=False, switch_off=ids, confirmed=list(codes(dry).values()), scopes=hosted_today)
    assert [x["status"] for x in out["items"]] == ["consent"] * 3 and svc.patches() == []
    assert out["kind"] == "consent" and "DataPipeline.Execute.All" in out["error"] and "receipts" not in out
    assert out["items"][2]["scope"] == "Dataset.ReadWrite.All" and "Scheduled refresh" in out["items"][2]["hint"]


def test_a_refusal_from_the_service_for_the_scope_is_consent_too():
    svc = FakeService(refuse={URL_SM: (403, {"error": {"code": "PowerBINotAuthorizedException"}})})
    ids = [f"{SM['id']}/refresh"]
    unknown = {"Fabric": None, "Power BI": None}                                   # the token could not be read
    dry = go(svc, switch_off=ids, scopes=unknown)
    assert "consent" not in dry["items"][0] and "kind" not in dry
    out = go(svc, dry_run=False, switch_off=ids, confirmed=list(codes(dry).values()), scopes=unknown)
    assert out["items"][0]["status"] == "consent" and out["scope"] == "Dataset.ReadWrite.All"
    assert svc.store[URL_SM]["enabled"] is True


# ------------------------------------------------------------------ the tool --------------------------------------------

def test_the_tool_uses_the_signed_in_name_and_the_workspace_items(monkeypatch):
    svc = FakeService()
    monkeypatch.setattr(server, "_headers", lambda ctx: {"Authorization": "Bearer x"})
    monkeypatch.setattr(server, "_workspace_id", lambda workspace, headers: WS)
    monkeypatch.setattr(server, "_workspace_items", lambda ws, headers: [dict(i) for i in ITEMS])
    monkeypatch.setattr(server, "_sweep_calls", lambda ctx: (svc, svc, ALL))
    monkeypatch.setattr(server, "_signed_in_name", lambda ctx: PERSON)
    ids = [f"{PL['id']}/{S_PL}"]
    dry = json.loads(server.sweep_apply("shop_ws", switch_off=ids))
    assert dry["workspace"] == "shop_ws" and dry["dry_run"] is True and svc.patches() == []
    out = json.loads(server.sweep_apply("shop_ws", switch_off=ids, dry_run=False, confirmed=list(codes(dry).values())))
    assert out["receipts"][0]["by"] == PERSON and out["receipts"][0]["workspace"] == WS and len(svc.patches()) == 1


def test_the_name_comes_from_the_validated_token(monkeypatch):
    class Validator:
        def validate(self, tok):
            return {"oid": "o", "tid": "t", "name": PERSON, "preferred_username": "alpha@example.com"}
    class Signed:
        entra, validator = object(), Validator()
    monkeypatch.setattr(server, "auth", Signed())
    monkeypatch.setattr(server.Auth, "_bearer", staticmethod(lambda ctx: "tok"))
    assert server._signed_in_name(None) == PERSON
    Signed.entra = None
    assert server._signed_in_name(None) == ""


def _listed(env: dict) -> dict:
    """tools/list in a fresh interpreter (registration is decided at import): name -> (read_only, properties)."""
    code = ("import asyncio, json; from fabric_backend import server; print(json.dumps({t.name: [t.annotations.read_only_hint, "
            "sorted(t.input_schema['properties'])] for t in asyncio.run(server.mcp.list_tools())}))")
    drop = (sw.FLAG, sa.FLAG, tool_listing.ADVANCED, switches.READ_ONLY)
    full = {k: v for k, v in os.environ.items() if k not in drop} | env
    out = subprocess.run([sys.executable, "-c", code], env=full, capture_output=True, text=True, check=True)
    return json.loads(out.stdout.strip().splitlines()[-1])


def test_registered_only_with_its_own_switch_and_never_in_the_default_listing():
    assert "sweep_apply" not in tool_listing.DEFAULT and len(tool_listing.DEFAULT) == 16
    assert "sweep_apply" not in _listed({tool_listing.ADVANCED: "1", sw.FLAG: "1"})    # cost_sweep's switch is not enough
    assert "sweep_apply" not in _listed({sa.FLAG: "1"})                                 # on: still not in the default listing
    on = _listed({sa.FLAG: "1", tool_listing.ADVANCED: "1"})
    assert on["sweep_apply"] == [False, ["confirmed", "dry_run", "switch_off", "switch_on", "workspace"]]
    assert "sweep_apply" not in _listed({sa.FLAG: "1", tool_listing.ADVANCED: "1", switches.READ_ONLY: "1"})
    assert "sweep_apply" not in tool_status.STATUS and tool_status.experimental("sweep_apply")
    assert sa.on({sa.FLAG: "yes"}) and not sa.on({}) and not sa.on({sw.FLAG: "1"})


# ------------------------------------------------------------------ cost_sweep's ids and the page -----------------------

def test_cost_sweep_findings_carry_the_ids_sweep_apply_takes():
    [f] = sw.workspace_sweep(lonely_notebook(), "shop_ws", 30, now=NOW)["findings"]
    assert f["rule"] == "R3" and f["switch_off"] == ["bbbbbbbb-0000-0000-0000-000000000001/sched-1"]
    assert "changes nothing" in f["next_step"] and "sweep_apply" in f["next_step"]
    assert sa.target_of("BBBBBBBB-0000-0000-0000-000000000001", None) == "bbbbbbbb-0000-0000-0000-000000000001/refresh"


def test_the_public_page_says_the_action_and_the_undo():
    page = (ROOT / "docs" / "COST-SWEEP.md").read_text(encoding="utf-8")
    for word in ("sweep_apply", "KRUSGRAPH_SWEEP_APPLY=1", "switch_on", "confirmed", "receipt", "Dataset.ReadWrite.All",
                 "DataPipeline.Execute.All", "Item.Execute.All", "never deletes"):
        assert word in page, word
    code = (ROOT / "fabric_backend" / "sweep_apply.py").read_text(encoding="utf-8")
    for text in (page, code):
        assert "kill" not in text.lower() and "Krusgraph Sweep" not in text
    assert "delete" not in [c[0] for c in FakeService().calls] and '"delete"' not in code
