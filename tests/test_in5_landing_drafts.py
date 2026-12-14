"""IN5 (13 December 2026): the landing drafts, adapter 1 (SAP Datasphere checklist and commands) and adapter 2 (table list).

Written 13 December 2026 by round IN5. Synthetic data only: the source plan of the order-to-cash list on
examples/sap_demo36 (tests/test_in2_source_plan.py loads it), and the open mirroring landing zone files TB2's loader
writes from the synthetic SAP demo (fabric_backend/sap_landing.py). The golden tests/golden/in5_landing_drafts.json is
the drafts for that plan, byte for byte; regenerate it deliberately with KRUSGRAPH_UPDATE_GOLDEN=1.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from fabric_backend import sap_demo, sap_landing, sap_mirror, seed, source_landing as sl, source_plan
from fabric_backend.infer import plan
from fabric_backend.schema import Schema
from tests.test_in2_source_plan import O2C, _tool, on_sample

GOLDEN = Path(__file__).parent / "golden"
UPDATE = os.environ.get("KRUSGRAPH_UPDATE_GOLDEN") == "1"


@pytest.fixture(scope="module")
def sample_plan():
    s, p, _ = on_sample()
    return source_plan.build(O2C, s, p)


@pytest.fixture(scope="module")
def unread():
    return source_plan.build(O2C)


def _by(items: list[dict]) -> dict:
    return {x["object"]: x for x in items}


def _text(d: dict) -> str:
    return json.dumps(d, sort_keys=True)


def test_the_drafts_do_not_change_the_source_plan(sample_plan):
    before = source_plan.dumps(sample_plan)
    sl.drafts(sample_plan, only=sl.NOT_LANDED)
    assert source_plan.dumps(sample_plan) == before


# ------------------------------------------------------------------------------ adapter 1: SAP Datasphere, no flow JSON


def test_adapter_1_has_only_the_documented_commands_and_no_definition_file(unread):
    d = sl.datasphere(unread)
    cmds = [c["command"] for c in d["commands"]]
    assert cmds[0] == "npm install -g @sap/datasphere-cli" and cmds[1] == "datasphere login"
    documented = ("datasphere objects replication-flows read ", "datasphere objects replication-flows create ",
                  "datasphere tasks replication-flows run ", "datasphere tasks replication-flows status ")
    assert [c for c in cmds[2:] if not c.startswith(documented)] == []
    create = next(c for c in cmds if " create " in c)
    assert all(f in create for f in ("--space <space>", "--technical-name <flow_technical_name>",
                                     "--file-path <definition_file>", "--no-deploy"))
    assert not any("schedule" in c or "dry" in c for c in cmds)
    said = {x["what"] for x in d["not_documented"]}
    assert {"the replication flow definition file", "a dry run", "creating a schedule from the command line"} <= said
    assert not any(k in d for k in ("definition", "flow_json", "file"))
    for c in cmds:                                                       # every placeholder is explained
        for ph in [w for w in c.replace("=", " ").split() if w.startswith("<")]:
            assert ph.split(">")[0] + ">" in d["placeholders"] or ph.startswith("<existing_flow>"), ph


def test_no_draft_has_a_field_for_a_secret(unread):
    text = _text(sl.drafts(unread)).lower()
    for word in ("password", "client_secret", "secret\":", "token\":", "accountkey", "sas"):
        assert word not in text, word
    assert "never sees a credential" in text


# ------------------------------------------------------------------------------ adapter 2: the table list


def test_a_plan_that_is_not_sap_gets_no_landing_draft():
    sp = source_plan.build("- Number of orders per customer", None, plan(seed.schema("shop")))
    d = sl.drafts(sp)
    assert d["applies"] is False and "SAP source plans" in d["why"]
    assert sl.drafts(source_plan.build("- Show our best customers"))["applies"] is False


# ------------------------------------------------------------------------------ the tool option, no new tool
