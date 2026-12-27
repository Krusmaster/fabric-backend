"""SYSDOC1 (27 December 2026): source cards that are read only when the operator turns on their switch.

A card in fabric_backend/sources/ may name a `switch`. Such a card is left out of ingest_plan.cards() (and so out of
ingest_plan_draft, card_masters and concept_masters) unless that switch is on, so a new card changes no answer until
the operator chooses it. A card without `switch` is read as before. Only the switches listed here are honoured: a card
that names any other switch is never read, so a card cannot make Krusgraph read an arbitrary setting.

    KRUSGRAPH_CAS_GENESISWORLD   the CAS genesisWorld card (sources/cas_genesisworld.json), off by default
"""
from __future__ import annotations

import os

SWITCHES = ("KRUSGRAPH_CAS_GENESISWORLD",)
_ON = {"1", "true", "yes", "on"}


def on(switch: str, environ=None) -> bool:
    """Whether a card switch is on. Read at each call; an unknown switch is never on."""
    if switch not in SWITCHES:
        return False
    return (environ if environ is not None else os.environ).get(switch, "").strip().lower() in _ON


def readable(card: dict, environ=None) -> bool:
    """True for a card with no switch, or one whose switch is on."""
    s = card.get("switch")
    return s is None or on(s, environ)
