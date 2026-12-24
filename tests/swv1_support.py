"""SWV1: the Clean up view's doubles. A synthetic workspace (the shop names of seed.py, invented ids) read by the real
sweep_readers.workspace_sweep through SW4's fake reader, and one fake Fabric and Power BI service holding the two
schedules the sweep finds (a notebook's schedule for nothing downstream, R3; a model's scheduled refresh nobody uses,
R2), answering GET and PATCH as the REST references describe them and recording every call. Nothing reaches the network."""
from __future__ import annotations

import copy

from fabric_backend import sweep_apply as sa, sweep_readers as sw
from test_sw3_cost_sweep import NB, NOW, nb_def, nightly, refreshes  # noqa: F401
from test_sw4_cost_sweep import SALES, shop

WS = "0f0f0f0f-0000-0000-0000-000000000001"
WS_NAME = "shop_ws"
S_NB = "dddddddd-0000-0000-0000-000000000001"           # the notebook's schedule (a GUID, as Fabric gives it)
NB_CONFIG = {"type": "Daily", "times": ["02:00"], "localTimeZoneId": "UTC"}
URL_NB = f"{sa.FABRIC}/v1/workspaces/{WS}/items/{NB['id']}/jobs/RunNotebook/schedules/{S_NB}"
URL_SM = f"{sa.POWERBI}/groups/{WS}/datasets/{SALES['id']}/refreshSchedule"
T_NB = f"{NB['id']}/{S_NB}"
T_SM = f"{SALES['id']}/refresh"
ALL = {"Fabric": {"Item.Read.All", "Item.ReadWrite.All", "Item.Execute.All"},
       "Power BI": {"Dataset.Read.All", "Dataset.ReadWrite.All"}}
HOSTED = {"Fabric": {"Item.Read.All", "Item.ReadWrite.All"}, "Power BI": {"Dataset.Read.All"}}   # the app as it is


class Resp:
    def __init__(self, status, body=None):
        self.status_code, self._body = status, body

    def json(self):
        return copy.deepcopy(self._body)


class Service:
    """The notebook's schedule and the model's refresh schedule by address; every call recorded."""

    def __init__(self):
        self.store = {URL_NB: {"id": S_NB, "enabled": True, "configuration": dict(NB_CONFIG),
                               "owner": {"id": "o-1", "type": "User"}},
                      URL_SM: {"enabled": True, "days": ["Monday", "Friday"], "times": ["05:00"],
                               "localTimeZoneId": "UTC", "notifyOption": "MailOnFailure"}}
        self.calls: list[tuple] = []

    def __call__(self, method, url, json=None):
        self.calls.append((method, url, copy.deepcopy(json)))
        if url not in self.store:
            return Resp(404, {"errorCode": "EntityNotFound"})
        if method == "get":
            return Resp(200, self.store[url])
        assert method == "patch", method                      # never a delete, a post or anything else
        if url == URL_SM:
            self.store[url].update(json["value"])
        else:
            self.store[url].update(enabled=json["enabled"], configuration=copy.deepcopy(json["configuration"]),
                                   owner={"id": "o-2", "type": "User"})
        return Resp(200, self.store[url])

    def patches(self):
        return [c for c in self.calls if c[0] == "patch"]

    def writes(self):
        return [c for c in self.calls if c[0] != "get"]


def reader():
    """SW4's synthetic workspace, its notebook's schedule with a GUID id (as Fabric gives one)."""
    return shop(schedules={NB["id"]: [{"id": S_NB, "enabled": True, "configuration": dict(NB_CONFIG)}]})


class Backend:
    """guided_cleanup.FabricBackend's five methods, on the doubles above."""

    def __init__(self, scopes=None, service=None):
        self.scopes = ALL if scopes is None else scopes
        self.service = service or Service()
        self.reads = 0

    def workspaces(self):
        return [{"id": WS, "name": WS_NAME}, {"id": "0f0f0f0f-0000-0000-0000-000000000002", "name": "sales_archive"}]

    def sweep(self, workspace_id, name, days):
        self.reads += 1
        return sw.workspace_sweep(reader(), name, days, now=NOW)

    def items(self, workspace_id):
        return list(reader()._items)

    def calls(self):
        return self.service, self.service, self.scopes

    def admin(self):
        return {"app_id": None, "consent_url": None}
