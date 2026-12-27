"""SVC1 (27 December 2026; docs/SERVICE-DESKS.md): Zendesk and ServiceNow as sources, behind the operator switch
KRUSGRAPH_SERVICE_DESKS (off by default: off, every plan, card list, pack list, demo and answer is byte for byte as
before).

**The gate.** ServiceNow's documentation (servicenow.com, docs.servicenow.com, developer.servicenow.com) could not be
opened from the session that wrote this round, and the table fields (sys_id, caller_id, company, account) were found
only in search-engine summaries of forum and third-party pages. So ServiceNow gets a source card only
(sources/service/servicenow.json: the path into Fabric from Learn, Copy job and pipeline, the table fields marked "not
read"), and no pack, no customer master and no facts. Zendesk gets the card, a pack and a customer master; its field
names come from search-engine summaries of Zendesk's API reference and are marked unverified (O) wherever they are said.

**What the switch turns on.**

1. The two source cards in ingest_plan (`cards`), so an ingest plan can name Zendesk (Dataflow Gen2, rule I6) and
   ServiceNow (Copy job, rule I5).
2. The Zendesk pack (gated_packs/zendesk/zendesk.json) in sap_pack's list: keys `id` of tickets, organizations and
   users; tickets.organization_id -> organizations.id, tickets.requester_id -> users.id, users.organization_id ->
   organizations.id. Its tables are ordinary words, so the pack counts only where a table has a name of Zendesk's own
   (organization_memberships) or the schema itself is named for Zendesk (`zendesk`, rule SCHEMA_RULE); a `tickets`
   table elsewhere is never read as Zendesk's.
3. Zendesk `organizations` as a customer master in cross_match (MASTER). `organizations.external_id` is a declared key
   (`declared`): cross_match.candidates names it rule M0 against every other system's customer number, and the counts
   decide, as for every M0 (95 % of the filled values found, at least one pair). An organization nobody filled the id in
   for is linked by no key; its name is rule M5, which goes to a person and is never offered for Accept.
4. With KRUSGRAPH_CROSS_PRODUCTS (XDP1) also on, Zendesk `tickets` (through `organization_id`) are facts of that master,
   so an accepted customer link re-keys them to `customer_key` and Customer 360 counts them as cases, by XDP1's own
   code (cross_products.extend_masters and meaning). Zendesk's status values were read only from search summaries, so
   open tickets are not counted, as XDP1 does for Salesforce. A ticket without an organization has no customer_key and
   is in no customer's row.
5. Personal data: users.name and users.email are flagged by privacy.py's own rules (P1 in a table of people, P2); the
   pack names them too, under the same rules, so they are masked wherever privacy.py masks.

Nothing here calls Zendesk, ServiceNow or Fabric. Unit-tested on the demo's `zendesk` schema
(multi_system_demo.tables(schemas=SERVICE)); not run in Fabric.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

SWITCH = "KRUSGRAPH_SERVICE_DESKS"
_ON = {"1", "true", "yes", "on"}
CARDS = Path(__file__).with_name("sources") / "service"
PACKS = Path(__file__).with_name("gated_packs")
PACK = "zendesk"
SYSTEM = "Zendesk"
SCHEMA_RULE = "Zendesk schema name"
SCHEMA_WORDS = ("zendesk",)

# The customer master (cross_match.MASTERS' form). `id` is Zendesk's own row id, which no other system holds
# (number_is_row_id, as HubSpot's hs_object_id); `declared` is the key the customer fills in for another system's record.
MASTER = {"system": SYSTEM, "name": SYSTEM, "words": ("zendesk",), "table": "organizations", "key": ("id",),
          "number": "id", "name_column": "name", "domain": (), "facts": (), "lines": (), "require": ("id", "name", "external_id"),
          "number_is_row_id": True, "declared": ("external_id",)}

# XDP1's facts and their meaning for Zendesk; read by cross_products only with both switches on.
EXTRA_FACTS = {SYSTEM: (("tickets", ("organization_id",)),)}
FACTS = {
    (SYSTEM, "tickets"): {
        "concept": "case", "date": ("created_at",),
        "where": ("the Zendesk pack (tickets; organization_id is the requester's organization, empty for a ticket without "
                  "one); its status values were read only from search summaries, so open tickets are not counted for "
                  "Zendesk")},
}


def on(environ=None) -> bool:
    """KRUSGRAPH_SERVICE_DESKS: Zendesk and ServiceNow as sources. Read at each call."""
    return (environ if environ is not None else os.environ).get(SWITCH, "").strip().lower() in _ON


def cards(environ=None) -> dict[str, dict]:
    """{card id: card} of the service-desk cards; empty with the switch off."""
    if not on(environ):
        return {}
    out = {}
    for p in sorted(CARDS.glob("*.json")):
        data = json.loads(p.read_text(encoding="utf-8"))
        out[data["card"]] = data
    return out


def packs(environ=None) -> dict[str, Path]:
    """{pack: directory} of the gated packs; empty with the switch off."""
    return {PACK: PACKS / PACK} if on(environ) else {}


def extend_masters(masters: tuple, environ=None) -> tuple:
    """cross_match's masters with Zendesk's organizations added; as they are with the switch off."""
    return masters + (MASTER,) if on(environ) else masters


def extra_facts(environ=None) -> dict:
    """XDP1's EXTRA_FACTS for Zendesk; empty with the switch off."""
    return EXTRA_FACTS if on(environ) else {}


def meaning(system: str, table: str) -> dict | None:
    """cross_products.FACTS for a Zendesk fact table (dotted or bare name), else None."""
    return FACTS.get((system, table.split(".", 1)[-1].lower()))


def schema_evidence(schema, m) -> dict | None:
    """Rule SCHEMA_RULE: a match of the Zendesk pack whose tables are all ordinary words (tickets, organizations, users)
    counts when the schema the tables are in is named for Zendesk (a schema of a combined plan, or the plan's own). The
    tables' names alone never make a schema Zendesk's. None with the switch off, for another pack, or another name."""
    if not on() or m.pack != PACK:
        return None
    from .combine import _words
    name = str(getattr(schema, "schema", "") or "")
    if not set(_words(name)) & set(SCHEMA_WORDS):
        return None
    return {"rule": SCHEMA_RULE, "signal": "schema name", "schema": name, "tables": sorted(m.tables), "of": len(m.tables),
            "words": f"{PACK} pack: {len(m.tables)} tables, in the schema {name}, which is named for Zendesk",
            "why": ("Their names are ordinary words (tickets, organizations, users) that do not make them Zendesk's alone; "
                    "the schema they were landed in is named for Zendesk.")}
