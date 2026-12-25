"""2026-12-25, round TOKEN2: what the 90 days of Microsoft's refresh token at /mcp/connect are, in the texts and in the code.

TOKEN1 (tests/test_token1_storage_claims.py) wrote "kept encrypted for at most 90 days from the first sign-in". The code
holds less than that sentence says about storage and, before this round, slightly less about use:

  use       registration.FAMILY_TTL from the first sign-in. The store hands out no expired record, and Layer._refresh
            refuses a renewal after the line's `until` (added in this round: a rotation in the last minute writes the
            record with a 60-second floor, and the record's expiry alone let such rotations follow one another).
  deletion  not on the day. TableStore: only the sweep (`_purge`), started by a `put` of a new record, at most every
            PURGE_EVERY seconds per replica, PURGE_BATCH records of a kind, no timer, silent on failure; a refused
            renewal does not delete the expired row. MemoryStore: at the next lookup of the record, or at a write once
            the store holds more than MEMORY_SWEEP_AT records.

Here: no text states the days as a storage time; the days and the sweep's figures in the texts are the code's; and the
behaviour above, against the mocked Entra and store of tests/test_client_registration.py (no network).
"""
from __future__ import annotations

import re
import time
from pathlib import Path

import pytest

pytest.importorskip("jwt")

from fabric_backend import registration as reg, registration_flow as flow, registration_store  # noqa: E402
from tests.test_client_registration import client, env, keys  # noqa: E402,F401
from tests.test_refresh_rotation import _Clock, _line, _lines, _refresh, _signed_in  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DAYS = reg.FAMILY_TTL // 86400

TEXTS = ["SECURITY.md", "docs/SECURITY.md", "docs/TRUST.md", "docs/TRUST-PACK.md", "README.md",
         "fabric_backend/page_templates/PRIVACY.md", "fabric_backend/page_templates/TRUST.md",
         "fabric_backend/page_templates/DOCS.md", "fabric_backend/page_templates/it.html"]
# the files TOKEN1 (#584) wrote the sentence in
WRITTEN_BY_TOKEN1 = ["SECURITY.md", "docs/SECURITY.md", "fabric_backend/page_templates/PRIVACY.md"]

# the absolute form: the days as how long the token is kept, stored or held
ABSOLUTE = re.compile(r"(?:kept|stored|held|encrypted)(?: encrypted)?(?: in [^.|;,]{0,60})? for (?:at most|up to) \d+ days", re.I)
USED = re.compile(r"used for at most (\d+) days from the first sign-in and (?:is )?deleted by a sweep after that")


def flat(path: str) -> str:
    return re.sub(r"\s+", " ", (ROOT / path).read_text(encoding="utf-8"))


@pytest.mark.parametrize("path", TEXTS)
def test_no_text_gives_the_days_as_a_storage_time(path):
    text = flat(path)
    assert "encrypted for at most 90 days" not in text and "encrypted for up to 90 days" not in text, path
    assert not ABSOLUTE.findall(text), (path, ABSOLUTE.findall(text))


@pytest.mark.parametrize("path", TEXTS)
def test_the_days_in_the_text_are_the_constant_and_are_about_use(path):
    found = USED.findall(flat(path))
    if path == "fabric_backend/page_templates/it.html":                      # one sentence in two halves there
        found = re.findall(r"is used for as long as the client keeps renewing, at most (\d+) days from the first sign-in; "
                           r"it is deleted by a sweep after that", flat(path))
    assert found and set(found) == {str(DAYS)}, (path, found)
    assert reg.FAMILY_TTL == DAYS * 86400


@pytest.mark.parametrize("path", WRITTEN_BY_TOKEN1)
def test_the_texts_say_a_later_renewal_is_refused_and_that_the_sweep_has_no_timer(path):
    text = flat(path)
    assert re.search(r"a renewal after them is refused", text, re.I), path
    assert "timer" in text and "encrypted and unused" in text, path


def test_the_sweeps_figures_in_the_texts_are_the_constants():
    minutes, batch = registration_store.PURGE_EVERY // 60, registration_store.PURGE_BATCH
    assert registration_store.PURGE_EVERY == minutes * 60
    for path in ("SECURITY.md", "docs/SECURITY.md", "docs/TRUST.md"):
        text = flat(path)
        assert f"at most once every {minutes} minutes per replica" in text, path
        assert f"{batch} records of each kind" in text, path
    assert f"more than {registration_store.MEMORY_SWEEP_AT:,}".replace(",", " ") + " records" in flat("docs/SECURITY.md")


def test_llms_txt_says_the_same(monkeypatch):
    from fabric_backend import discovery
    monkeypatch.setenv("MCP_PUBLIC_URL", "https://mcp.example.com/mcp")
    monkeypatch.setenv("KRUSGRAPH_CLIENT_REGISTRATION", "1")
    reg.set_installed(None)
    on = discovery.llms_txt()
    assert USED.findall(on) == [str(DAYS)] and not ABSOLUTE.search(on)


# ------------------------------------------------------------------ use: refused after the days ------------------

def _clocks(env_, monkeypatch):
    """One clock for the layer and the store, moved by the test."""
    clock = _Clock(float(int(time.time())))
    monkeypatch.setattr(flow, "time", clock)
    env_["store"].clock = clock.time
    return clock


def test_a_line_past_its_days_is_refused_on_use(env, monkeypatch):
    clock = _clocks(env, monkeypatch)
    start = clock.now
    with client(env=env) as c:
        rt = _signed_in(c, env)
        calls = len(env["entra"].token_requests)
        clock.now = start + reg.FAMILY_TTL + 1
        r = _refresh(c, rt)
        assert r.status_code == 400 and r.json()["error"] == "invalid_grant"
        assert "unknown, expired or revoked" in r.json()["error_description"] and "access_token" not in r.json()
        assert len(env["entra"].token_requests) == calls                    # Microsoft's refresh token was not sent


def test_a_line_one_second_before_its_end_still_renews(env, monkeypatch):
    clock = _clocks(env, monkeypatch)
    start = clock.now
    with client(env=env) as c:
        rt = _signed_in(c, env)
        clock.now = start + reg.FAMILY_TTL - 2
        assert _refresh(c, rt).status_code == 200


def test_renewals_in_the_last_minute_do_not_carry_the_line_past_its_end(env, monkeypatch):
    """A rotation two seconds before the end writes the record with the 60-second floor, so the store still holds a
    live record after the end. The renewal that follows is refused all the same, without a call to Entra, and the
    record is deleted; nor is the stored answer of the last rotation replayed after the end."""
    clock = _clocks(env, monkeypatch)
    start = clock.now
    with client(env=env) as c:
        rt1 = _signed_in(c, env)
        until = _line(env, rt1)[0]["until"]
        assert until == int(start) + reg.FAMILY_TTL
        clock.now = until - 2
        rt2 = _refresh(c, rt1).json()["refresh_token"]
        assert _line(env, rt2)[0]["until"] == until                         # a renewal does not move the end
        clock.now = until + 10
        assert _lines(env) == 1                                              # the floor: the record is still there
        calls = len(env["entra"].token_requests)
        replay = _refresh(c, rt1)                                            # inside the 60-second answer window
        assert replay.status_code == 400 and "access_token" not in replay.json()
        assert _lines(env) == 0 and len(env["entra"].token_requests) == calls
        assert _refresh(c, rt2).status_code == 400


def test_the_check_reads_the_lines_own_end_and_adds_no_lifetime():
    src = (ROOT / "fabric_backend" / "registration_flow.py").read_text(encoding="utf-8")
    assert 'if int(rec.get("until") or 0) and time.time() >= int(rec["until"]):' in src
    assert src.index('time.time() >= int(rec["until"])') < src.index('self._replay(family, rec, secret, client_id, "retry")')
    assert src.count("FAMILY_TTL") == 3


# ------------------------------------------------------------------ deletion: by a sweep, not on the day ---------

class _Resp:
    def __init__(self, status, body=None, headers=None):
        self.status_code, self._body, self.headers = status, body, headers or {}

    def json(self):
        return self._body


class _Table:
    """One Azure table as the few calls TableStore makes, in a dict; invented response shapes, no network."""

    def __init__(self):
        self.rows, self.calls, self.fail_listing = {}, [], False

    def __call__(self, method, url, headers=None, data=None, params=None):
        import json
        self.calls.append((method, url, params))
        if url.endswith("()"):
            if self.fail_listing:
                return _Resp(403, {"odata.error": {"code": "AuthorizationPermissionMismatch"}})
            kind, before = re.search(r"PartitionKey eq '(\w+)' and exp gt 0L and exp lt (\d+)L", params["$filter"]).groups()
            hits = [{"PartitionKey": k, "RowKey": key, "odata.etag": "v1"} for (k, key), row in sorted(self.rows.items())
                    if k == kind and 0 < int(row["exp"]) < int(before)]
            return _Resp(200, {"value": hits[:int(params["$top"])]})
        if method == "POST":
            row = json.loads(data)
            if (row["PartitionKey"], row["RowKey"]) in self.rows:
                return _Resp(409)
            self.rows[(row["PartitionKey"], row["RowKey"])] = row
            return _Resp(204)
        kind, key = re.search(r"\(PartitionKey='(\w+)',RowKey='([^']+)'\)$", url).groups()
        if method == "PUT":
            self.rows[(kind, key)] = json.loads(data)
            return _Resp(204)
        if method == "GET":
            row = self.rows.get((kind, key))
            return _Resp(200, row, {"ETag": "v1"}) if row else _Resp(404)
        if method == "DELETE":
            return _Resp(204 if self.rows.pop((kind, key), None) else 404)
        raise AssertionError(method)


def _table_store(now):
    table = _Table()
    store = registration_store.TableStore("https://acct.table.core.windows.net/krusgraphoauth", http=table,
                                          token=lambda: "t", clock=lambda: now[0])
    return table, store


def _run_sweep(store, monkeypatch):
    """Run the sweep the next put starts in the calling thread, so the test sees its result."""
    started = []

    class _Thread:
        def __init__(self, target, args, **_):
            self.target, self.args = target, args

        def start(self):
            started.append(1)
            self.target(*self.args)

    monkeypatch.setattr(registration_store.threading, "Thread", _Thread)
    store.put("txn", "a-new-sign-in", {"req": {}}, ttl=reg.TXN_TTL)
    return bool(started)


def test_in_table_storage_an_expired_line_is_not_handed_out_but_stays_until_a_sweep(monkeypatch):
    now = [1_000_000.0]
    table, store = _table_store(now)
    store.replace("family", "line-1", {"rt": "sealed"}, "*", ttl=reg.FAMILY_TTL)   # written without starting a sweep
    now[0] += reg.FAMILY_TTL + 1
    assert store.get("family", "line-1") is None                           # never handed out
    assert ("family", "line-1") in table.rows                              # but a refused read deletes nothing
    now[0] += 30 * 86400                                                   # a month with no sign-in: no sweep, still there
    assert store.get("family", "line-1") is None and ("family", "line-1") in table.rows
    assert not any(url.endswith("()") for _, url, _ in table.calls)
    assert _run_sweep(store, monkeypatch)                                  # the next sign-in's first record starts one
    assert ("family", "line-1") not in table.rows


def test_the_sweep_is_started_by_a_put_only_and_at_most_every_ten_minutes(monkeypatch):
    now = [1_000_000.0]
    table, store = _table_store(now)
    store.replace("family", "line-1", {"rt": "sealed"}, "*", ttl=60)
    now[0] += registration_store.PURGE_EVERY - 1                           # the first sweep waits a full interval too
    assert not _run_sweep(store, monkeypatch) and ("family", "line-1") in table.rows
    store.add("used", "x", {}, ttl=60), store.get("family", "line-1"), store.delete("used", "x")
    now[0] += 2
    store.add("used", "y", {}, ttl=60), store.get("family", "line-1")      # no other operation starts it
    assert ("family", "line-1") in table.rows
    assert _run_sweep(store, monkeypatch) and ("family", "line-1") not in table.rows
    assert not _run_sweep(store, monkeypatch)                              # and not again inside the interval


def test_a_sweep_takes_a_batch_and_a_failed_sweep_leaves_the_records(monkeypatch):
    now = [1_000_000.0]
    table, store = _table_store(now)
    for i in range(registration_store.PURGE_BATCH + 5):
        store.replace("family", f"line-{i:04d}", {"rt": "sealed"}, "*", ttl=60)
    now[0] += registration_store.PURGE_EVERY + 61
    table.fail_listing = True
    assert _run_sweep(store, monkeypatch)                                  # it ran, was refused, and said nothing
    assert sum(1 for k in table.rows if k[0] == "family") == registration_store.PURGE_BATCH + 5
    table.fail_listing = False
    now[0] += registration_store.PURGE_EVERY
    assert _run_sweep(store, monkeypatch)
    assert sum(1 for k in table.rows if k[0] == "family") == 5             # one batch per sweep and kind


def test_in_memory_an_expired_line_goes_at_its_next_lookup_or_at_a_write_once_the_store_is_large():
    now = [1_000_000.0]
    store = registration_store.MemoryStore(clock=lambda: now[0])
    store.put("family", "line-1", {"rt": "sealed"}, ttl=reg.FAMILY_TTL)
    now[0] += reg.FAMILY_TTL + 1
    store.put("txn", "t", {}, ttl=600)                                     # a small store: a write sweeps nothing
    assert ("family", "line-1") in store._rows
    assert store.get("family", "line-1") is None and ("family", "line-1") not in store._rows
    store.put("family", "line-2", {"rt": "sealed"}, ttl=60)
    for i in range(registration_store.MEMORY_SWEEP_AT):
        store.put("op", f"o{i}", {})
    now[0] += 61
    store.put("txn", "t2", {}, ttl=600)
    assert ("family", "line-2") not in store._rows
