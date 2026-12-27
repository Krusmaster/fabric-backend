"""2026-12-27, round TESTGAP1: error kinds in fabric_backend/errors.py that no test reached before.

Test only; no production code changes. Every case builds the exception or the HTTP body by hand (invented shapes, no
network) and checks the stable `kind`, that the hint is the one for that kind, and that nothing secret leaves.
"""
from __future__ import annotations

import json

import pytest
import requests

from fabric_backend import errors
from fabric_backend.budget import TimeUp
from fabric_backend.entra import TokenError
from fabric_backend.keyvault import KeyVaultError
from fabric_backend.review import ReviewFileError

WHERE = "workspace 'ws1', source 'lh1'"
JWT = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.c2lnbmF0dXJlLXZhbHVl"


class OperationalError(Exception):
    """Stands in for pyodbc.OperationalError: _sql() reads the class name and the message, not the driver."""


# ------------------------------------------------------------------ SQL endpoint kinds -------------------------------

@pytest.mark.parametrize("message, kind", [
    ("[42S22] [Microsoft][ODBC Driver 18 for SQL Server][SQL Server]Invalid column name 'cust_id'.", "column_not_found"),
    ("[42000] [Microsoft][ODBC Driver 18 for SQL Server][SQL Server]Cannot open database \"shop\" requested by the login.",
     "not_found"),
    ("[08001] [Microsoft][ODBC Driver 18 for SQL Server]TCP Provider: Unable to connect.", "unreachable"),
    ("[HY000] [Microsoft][ODBC Driver 18 for SQL Server][SQL Server]Something else went wrong.", "sql_error"),
    ("[28000] [Microsoft][ODBC Driver 18 for SQL Server][SQL Server]Login failed for user '<token-identified principal>'.",
     "sql_sign_in"),
])
def test_sql_endpoint_messages_get_their_own_kind(message, kind):
    out = errors.explain(OperationalError(message), WHERE)
    assert out["kind"] == kind
    assert out["hint"].startswith(errors.HINTS[kind])
    assert WHERE in out["error"]


def test_a_sql_sign_in_answer_does_not_quote_the_driver_text():
    out = errors.explain(OperationalError("[28000] [SQL Server]Login failed for user 'someone@example.com'."), WHERE)
    assert out["kind"] == "sql_sign_in"
    assert "example.com" not in json.dumps(out)


def test_a_plain_exception_without_sql_markers_is_not_a_sql_error():
    out = errors.explain(Exception("invalid column name x"), WHERE)
    assert out["kind"] == "unexpected"


# ------------------------------------------------------------------ sign-in and configuration ------------------------

def test_the_call_time_budget_is_time_limit_with_its_own_hint():
    out = errors.explain(TimeUp(30, "reading orders"), WHERE)
    assert out["kind"] == "time_limit"
    assert "30 s" in out["error"] and "reading orders" in out["error"]
    assert "resume_from" in out["hint"]


def test_a_bad_review_file_is_bad_input_with_the_review_hint():
    out = errors.explain(ReviewFileError("not a review file"), WHERE)
    assert out["kind"] == "bad_input"
    assert "review_plan" in out["hint"]


def test_key_vault_is_server_config_and_scrubs_secrets():
    out = errors.explain(KeyVaultError(f"403 from vault; Authorization: Bearer {JWT}"), WHERE)
    assert out["kind"] == "server_config"
    assert JWT not in json.dumps(out)


def test_an_on_behalf_of_failure_without_an_entra_code_is_sign_in():
    out = errors.explain(TokenError("on-behalf-of exchange returned 400"), WHERE)
    assert out["kind"] == "sign_in"
    assert "could not be exchanged" in out["error"]
    assert "first-time-errors" in out["hint"]


def test_a_token_error_without_detail_is_sign_in():
    out = errors.explain(TokenError("bad audience"), WHERE)
    assert out["kind"] == "sign_in"
    assert out["error"] == "The sign-in on this request is not valid any more."


@pytest.mark.parametrize("code", ["7000215", "700016"])
def test_the_connectors_own_registration_rejected_is_server_config(code):
    out = errors.explain(TokenError(f"AADSTS{code}: Invalid client secret provided."), WHERE)
    assert out["kind"] == "server_config"


@pytest.mark.parametrize("text, kind", [
    ("no bearer token on this request", "server_config"),
    ("FABRIC_ODBC_DRIVER is not set", "server_config"),
    ("the item has no SQL endpoint", "source_not_ready"),
    ("something odd", "fabric_error"),
])
def test_runtime_errors_by_message(text, kind):
    assert errors.explain(RuntimeError(text), WHERE)["kind"] == kind


def test_a_missing_key_in_fabrics_answer_is_fabric_error():
    # ERRFIX1: KeyError is a LookupError, so explain() checks it first; a missing field is not a missing item
    out = errors.explain(KeyError("value"), WHERE)
    assert out["kind"] == "fabric_error"
    assert "was missing" in out["error"]


def test_other_lookup_errors_still_answer_not_found():
    for exc in (LookupError("no such item"), IndexError("no such item")):
        assert errors.explain(exc, WHERE)["kind"] == "not_found", exc
    assert errors.explain(errors.SchemaEmpty("no tables"), WHERE)["kind"] == "schema_not_found"


def test_a_request_exception_that_is_neither_http_nor_connection_is_unreachable():
    out = errors.explain(requests.exceptions.TooManyRedirects("loop"), WHERE)
    assert out["kind"] == "unreachable"
    assert "TooManyRedirects" in out["error"]


def test_an_http_error_reads_status_and_body_from_the_response():
    resp = requests.Response()
    resp.status_code = 404
    resp._content = json.dumps({"error": {"errorCode": "ItemNotFound", "message": "The item was not found"}}).encode()
    out = errors.explain(requests.exceptions.HTTPError(response=resp), WHERE)
    assert out["kind"] == "not_found"
    assert "The item was not found" in out["error"]


# ------------------------------------------------------------------ HTTP bodies and capacity cases -----------------

def test_a_json_body_that_is_not_an_object_is_quoted_scrubbed():
    out = errors.classify_http(418, json.dumps(["teapot", f"Bearer {JWT}"]), WHERE)
    assert out["kind"] == "fabric_error"
    assert JWT not in out["error"] and "[token removed]" in out["error"]


def test_a_capacity_message_without_a_code_still_finds_the_case():
    assert errors.capacity_case("", "The workspace is not assigned to a capacity") == "no_capacity"
    assert errors.capacity_case("", "Capacity is paused") == "not_active"
    assert errors.capacity_case("", "Something about capacity") == "unknown"


def test_an_unknown_capacity_case_keeps_the_general_hint():
    out = errors.capacity_answer("", "Capacity unavailable", WHERE)
    assert out["capacity_case"] == "unknown"
    assert out["hint"].startswith(errors.HINTS["capacity"])
    assert out["fixes"][0]["fix"].startswith("Resume")


# ------------------------------------------------------------------ the helpers around safe() -------------------------

def test_where_from_falls_back_to_kwargs_when_the_arguments_do_not_bind():
    def tool(workspace: str):
        return workspace
    assert errors.where_from(tool, ("a", "b"), {"workspace": "ws9", "schema": "dbo"}) == "workspace 'ws9', schema 'dbo'"
    assert errors.where_from(tool, (), {}) == "the request"


def test_with_schema_used_leaves_text_that_is_not_one_json_object():
    token = errors.SCHEMA_USED.set({"asked": "Shop", "used": "shop", "note": "n"})
    try:
        assert errors.with_schema_used("{not json") == "{not json"
        assert errors.with_schema_used("plain text") == "plain text"
        already = json.dumps({"schema_used": "x", "a": 1})
        assert errors.with_schema_used(already) == already
        assert json.loads(errors.with_schema_used(json.dumps({"a": 1})))["schema_used"]["used"] == "shop"
    finally:
        errors.SCHEMA_USED.reset(token)


def test_bounded_call_is_false_only_for_a_write():
    def create(workspace: str, dry_run: bool = True):
        return ""

    def no_default(workspace: str, dry_run: bool):
        return ""
    sig = errors.inspect.signature(create)
    assert errors._bounded_call(create, sig, ("ws",), {}) is True
    assert errors._bounded_call(create, sig, ("ws",), {"dry_run": False}) is False
    assert errors._bounded_call(create, sig, ("ws", True, "extra"), {}) is True        # does not bind: the default
    assert errors._bounded_call(no_default, errors.inspect.signature(no_default), ("ws",), {}) is True
    assert errors._bounded_call(create, None, (), {}) is True


def test_safe_adds_the_exception_class_only_with_the_debug_switch(monkeypatch):
    @errors.safe
    def list_tables(workspace: str = "") -> str:
        raise LookupError("no such table")

    monkeypatch.delenv("KRUSGRAPH_DEBUG_ERRORS", raising=False)
    off = json.loads(list_tables(workspace="ws1"))
    assert off["kind"] == "not_found" and "debug" not in off
    monkeypatch.setenv("KRUSGRAPH_DEBUG_ERRORS", "1")
    on = json.loads(list_tables(workspace="ws1"))
    assert on["debug"] == "builtins.LookupError"
    assert {k: v for k, v in on.items() if k != "debug"} == off


def test_safe_wraps_a_callable_without_a_signature():
    wrapped = errors.safe(max)                      # a builtin with no inspectable signature still gets the wrapper
    assert wrapped(2, 3) == 3
