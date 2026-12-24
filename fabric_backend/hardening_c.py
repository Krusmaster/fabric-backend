"""Round SEC4c (24 December 2026): four operator switches for hardening that can change an answer or a request, all
off by default. Off, every answer, notebook and request is byte for byte as before.

- KRUSGRAPH_PAGE_HOST=1: a paged Fabric list follows its next page (`continuationUri`) only when that address is https
  and on the same host as the page just read (or a path on it). Another address is not requested, so the sign-in's
  token is only sent where the first page went; the list ends there, as if it were the last page, and a warning is
  logged without the address. Off, every next page is followed as before.
- KRUSGRAPH_ALERT_GUARD=1: the drift monitor's e-mail (ALERT1, monitor.py).
  1. The notebook escapes the summary lines it hands the pipeline as the e-mail's body (html.escape), so a table or
     column name that holds markup reaches the mail as text. The subject stays as it was.
  2. The dry run lists the recipients whose domain is not the signed-in user's own, nor one the operator names in
     KRUSGRAPH_ALERT_DOMAINS (comma separated), under `alert.outside_organisation`; and create_drift_monitor with
     dry_run=false refuses such an address (kind `outside_organisation`, nothing sent to Fabric). Without a signed-in
     address and without KRUSGRAPH_ALERT_DOMAINS there is nothing to compare with: the dry run says so and nothing is
     refused.
- KRUSGRAPH_BIN2_OWN=1 (with KRUSGRAPH_BIN2=1): the semantic model gives Data category Image URL only to the image
  columns the gold notebook's own spec added (gold views, `images`), not to any text column whose name is
  `<binary column>_image`. A model on the source tables, or on a column the source brought, marks none; the summary
  lists those under `image_columns_not_marked`.
- KRUSGRAPH_CREATE_FRESH=1 (with KRUSGRAPH_PERF1=1): a Create's build step reads the plan's counts and metadata afresh
  before it writes, instead of reusing what a review read up to MEMO_SECONDS before; it keeps what it read, as a review
  does. A dry run still reuses them. Off (or with PERF1 off), as before.
"""
from __future__ import annotations

import logging
import os
from urllib.parse import urlsplit

PAGE_HOST = "KRUSGRAPH_PAGE_HOST"
ALERT_GUARD = "KRUSGRAPH_ALERT_GUARD"
ALERT_DOMAINS = "KRUSGRAPH_ALERT_DOMAINS"
BIN2_OWN = "KRUSGRAPH_BIN2_OWN"
CREATE_FRESH = "KRUSGRAPH_CREATE_FRESH"
_ON = {"1", "true", "yes", "on"}
_log = logging.getLogger(__name__)


def _on(name: str, environ=None) -> bool:
    return (os.environ if environ is None else environ).get(name, "").strip().lower() in _ON


def page_host(environ=None) -> bool:
    return _on(PAGE_HOST, environ)


def alert_guard(environ=None) -> bool:
    return _on(ALERT_GUARD, environ)


def bin2_own(environ=None) -> bool:
    return _on(BIN2_OWN, environ)


def create_fresh(environ=None) -> bool:
    return _on(CREATE_FRESH, environ)


# ------------------------------------------------------------------ KRUSGRAPH_PAGE_HOST -------------------------------

def same_host(nxt: str, current: str) -> bool:
    """True when `nxt` is a path (no scheme, no host) or an https address on the host of `current`."""
    try:
        n, c = urlsplit(nxt), urlsplit(current or "")
    except ValueError:
        return False
    if not n.scheme and not n.netloc:
        return nxt.startswith("/")
    return n.scheme == "https" and bool(n.hostname) and n.hostname == c.hostname and n.port == c.port


def next_page(body, current: str | None):
    """The next page's address from a Fabric list answer, as `body.get("continuationUri")` gives it; with the switch on,
    None (the last page) when it is not on the host of `current`."""
    nxt = body.get("continuationUri") if isinstance(body, dict) else None
    if not nxt or not page_host():
        return nxt
    if isinstance(nxt, str) and same_host(nxt, current or ""):
        return nxt
    _log.warning("a paged Fabric list named a next page on another host; it was not requested")
    return None


# ------------------------------------------------------------------ KRUSGRAPH_ALERT_GUARD -----------------------------

def domain(address: str) -> str:
    return address.rsplit("@", 1)[-1].strip().lower() if "@" in (address or "") else ""


def own_domains(signed_in: str, environ=None) -> set[str]:
    env = os.environ if environ is None else environ
    extra = {d.strip().lower().lstrip("@") for d in env.get(ALERT_DOMAINS, "").split(",") if d.strip()}
    return ({domain(signed_in)} if domain(signed_in) else set()) | extra


def outside(to: str, signed_in: str, environ=None) -> tuple[list[str], bool]:
    """(the recipients in `to` outside the own domains, whether there was anything to compare with)."""
    own = own_domains(signed_in, environ)
    if not own:
        return [], False
    return [a for a in (to or "").split(";") if a and domain(a) not in own], True


def alert_block(to: str, where: str, signed_in: str, environ=None) -> dict:
    """What the dry run's alert block gets with the switch on; {} with it off or when the mail goes to the sign-in."""
    if not alert_guard(environ) or where != "given" or not to:
        return {}
    found, compared = outside(to, signed_in, environ)
    if not compared:
        return {"organisation": "not compared: the sign-in has no address and KRUSGRAPH_ALERT_DOMAINS is not set"}
    if not found:
        return {}
    return {"outside_organisation": found,
            "said": (f"{len(found)} recipient(s) are outside your organisation's domain. The nightly mail would carry "
                     "the schema's table and column names to them. create_drift_monitor with dry_run=false refuses them; "
                     "the operator can name more domains in KRUSGRAPH_ALERT_DOMAINS.")}


def refusal(to: str, where: str, signed_in: str, environ=None) -> dict | None:
    """The answer of create_drift_monitor(dry_run=false) for a recipient outside the own domains; None when allowed."""
    block = alert_block(to, where, signed_in, environ)
    if not block.get("outside_organisation"):
        return None
    return {"error": "alert_email names an address outside your organisation; nothing was sent to Fabric.",
            "kind": "outside_organisation",
            "hint": ("Use an address in your own domain, leave alert_email out (the mail goes to you), or ask the operator "
                     "to add the domain to KRUSGRAPH_ALERT_DOMAINS."),
            "outside_organisation": block["outside_organisation"]}


def body_expression() -> str:
    """The notebook's body line with the switch on: each summary line escaped (the same 30 lines as before)."""
    return "'body': '\\n'.join('- ' + html.escape(line) for line in lines[:30])"


# ------------------------------------------------------------------ KRUSGRAPH_BIN2_OWN --------------------------------

def own_images(found: dict[str, dict[str, str]], on_gold: dict | None) -> tuple[dict, list[dict]]:
    """(the image columns to mark, the ones left unmarked): only those the gold spec added, from on_gold["images"]."""
    mine = (on_gold or {}).get("images") or {}
    keep, left = {}, []
    for t, cols in found.items():
        for img, binary in cols.items():
            if mine.get(t, {}).get(img) == binary:
                keep.setdefault(t, {})[img] = binary
            else:
                left.append({"table": t, "column": img, "why": "not a column the gold notebook added"})
    return keep, left
