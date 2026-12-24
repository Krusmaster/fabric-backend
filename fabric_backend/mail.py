"""SU2 (14 December 2026): Krusgraph's transactional e-mail, through Azure Communication Services Email.

Off unless KRUSGRAPH_MAIL=1. With the switch off nothing is sent and nothing is written: each e-mail that would have
gone out is logged once per replica as one console line, {"krusgraph": "mail", "event": "mail_not_sent", "reason":
"switch_off", "step", "tenant", "to"}, with the address masked ("a…@alpha.example"). The founder's decision of 14
December 2026 allows fixed-text e-mails only: welcome, onboarding reminders and trial reminders (mail_texts.py holds
every word). Nothing here sends anything else.

The sender. The REST API of Azure Communication Services Email, POST {endpoint}/emails:send?api-version=2023-03-31
(Microsoft Learn, "Email - Send", read 14 December 2026), with plain `requests`: the Python SDK
azure-communication-email would be a new pin in deploy/constraints.txt, which this round does not change. Two ways to
authorise, never a secret in the repository:

  KRUSGRAPH_MAIL_CONNECTION_STRING   a container-app secret: the Communication Services resource's connection string
                                     ("endpoint=https://<name>.<geo>.communication.azure.com/;accesskey=<key>"); each
                                     request is signed with HMAC-SHA256 as the REST API's authentication page describes
  KRUSGRAPH_MAIL_ENDPOINT            the resource's endpoint, with the container app's managed identity (a bearer token
                                     for https://communication.azure.com); the identity needs a role on the resource
                                     that allows sending e-mail (the pull request names it)

  KRUSGRAPH_MAIL_SENDER              the sender address, default hello@krusgraph.com (a MailFrom address of the
                                     connected domain); replies go to CONTACT_EMAIL
  KRUSGRAPH_MAIL_RATE                the most e-mails a replica sends, default "30/hour,200/day"
  KRUSGRAPH_MAIL_RATE_TENANT         per organisation, default "10/day"

The outbox. One row per e-mail in the table SU1 writes to (marketplace.store()): PartitionKey "outbox", RowKey
"<signup row key>.<step>", that is "<tenant id>.<16 hex of the address's hash>.<step>". The row is inserted (never
replaced) before anything is sent, so one person never gets the same step twice, whichever replica tries; a second try
finds the row and stops. The row holds the tenant, the step, the signup row's key (the address itself stays only in the
signup row), the status and its times; never the e-mail's text.

  status      sending, accepted (Communication Services took it), sent (its operation Succeeded), retry, failed
  attempts    tries so far; a 429, a 5xx or a network error is tried again at once up to 3 times with a growing
              pause, then the row waits (next_try_at: 15 minutes, 1 hour, 6 hours, 24 hours) for the sweep; after
              MAX_ATTEMPTS it is failed
  failed      a 4xx answer other than 429 (an address Communication Services refuses, a wrong setting), an operation
              that ended Failed, or MAX_ATTEMPTS: the row says why (an HTTP status or the error's type, never the
              address) and the founder event `mail_failed` goes out (billing's channel: console line and the optional
              webhook card), with the address masked

Bounces that Communication Services learns of after it has sent an e-mail arrive as delivery reports through Azure
Event Grid, which this round does not subscribe to; the operation's own status (polled by the sweep) is what is read.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import re
import sys
import threading
import time
import uuid
from email.utils import formatdate
from urllib.parse import urlsplit

FLAG = "KRUSGRAPH_MAIL"
PARTITION = "outbox"
API_VERSION = "2023-03-31"
SCOPE_RESOURCE = "https://communication.azure.com"
DEFAULT_SENDER = "hello@krusgraph.com"
DEFAULT_RATE = "30/hour,200/day"
DEFAULT_RATE_TENANT = "10/day"
TRIES_NOW = 3                                   # tries within one send, for 429, 5xx and network errors
MAX_ATTEMPTS = 5                                # sends (each with its tries) before a row is failed
BACKOFF = (15 * 60, 3600, 6 * 3600, 24 * 3600)  # the wait before the sweep tries a row again, by attempts so far
STALE_SENDING = 3600                            # a row left in "sending" this long (a replica stopped) is tried again
_ON = {"1", "true", "yes", "on"}
_ADDRESS = re.compile(r"^[^@\s]{1,64}@[a-z0-9.-]{1,253}$")

log = logging.getLogger("krusgraph.mail")


def enabled(environ=None) -> bool:
    return (os.environ if environ is None else environ).get(FLAG, "0").strip().lower() in _ON


def sender() -> str:
    return os.environ.get("KRUSGRAPH_MAIL_SENDER", "").strip() or DEFAULT_SENDER


def reply_to() -> str:
    from .pages import _vars
    return _vars()["CONTACT"]


def masked(address: str) -> str:
    """The only form an address is logged in (the same as signup.masked)."""
    from .signup import masked as _m
    return _m(address)


def _iso(t: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def _parse(iso: str) -> float:
    import calendar
    return float(calendar.timegm(time.strptime(iso, "%Y-%m-%dT%H:%M:%SZ")))


def line(event: dict) -> None:
    """One console line on the mail channel; callers pass the address masked."""
    sys.stdout.write(json.dumps({"krusgraph": "mail", **event}, ensure_ascii=False, separators=(",", ":")) + "\n")
    sys.stdout.flush()


def _founder(event: dict) -> None:
    from . import billing
    billing._default_emit(event)


# ------------------------------------------------------------------ the sender -----------------------------------------

class SendError(Exception):
    """An answer that is not 202. `retry` says whether trying again may help (429, 5xx, a network error)."""

    def __init__(self, reason: str, retry: bool, status: int = 0, wait: float = 0.0) -> None:
        super().__init__(reason)
        self.reason, self.retry, self.status, self.wait = reason, retry, status, wait


def parse_connection_string(value: str) -> tuple[str, bytes]:
    """(endpoint, key) of "endpoint=https://x.communication.azure.com/;accesskey=<base64>". Raises ValueError."""
    parts = dict(p.split("=", 1) for p in (value or "").strip().split(";") if "=" in p)
    parts = {k.strip().lower(): v.strip() for k, v in parts.items()}
    endpoint, key = parts.get("endpoint", "").rstrip("/"), parts.get("accesskey", "")
    if not endpoint.startswith("https://") or not key:
        raise ValueError("KRUSGRAPH_MAIL_CONNECTION_STRING must look like endpoint=https://...;accesskey=...")
    return endpoint, base64.b64decode(key)


def hmac_headers(method: str, url: str, body: bytes, key: bytes, now: float | None = None) -> dict:
    """The HMAC-SHA256 signature of Communication Services' REST authentication: x-ms-date, x-ms-content-sha256 and
    Authorization over "<VERB>\\n<path and query>\\n<date>;<host>;<content hash>"."""
    parts = urlsplit(url)
    date = formatdate(now if now is not None else time.time(), usegmt=True)
    content = base64.b64encode(hashlib.sha256(body).digest()).decode()
    path = parts.path + (f"?{parts.query}" if parts.query else "")
    to_sign = f"{method}\n{path}\n{date};{parts.netloc};{content}"
    sig = base64.b64encode(hmac.new(key, to_sign.encode("utf-8"), hashlib.sha256).digest()).decode()
    return {"x-ms-date": date, "x-ms-content-sha256": content,
            "Authorization": f"HMAC-SHA256 SignedHeaders=x-ms-date;host;x-ms-content-sha256&Signature={sig}"}


def _http(method: str, url: str, **kw):
    import requests
    return requests.request(method, url, timeout=kw.pop("timeout", 15), allow_redirects=False, **kw)


class AcsSender:
    """Azure Communication Services Email over REST. `http` and `token` are replaced in tests; nothing here is called
    by a test with a real address or a real resource."""

    def __init__(self, endpoint: str, key: bytes | None = None, http=None, token=None, sleep=time.sleep) -> None:
        self.endpoint, self.key = endpoint.rstrip("/"), key
        self.http, self._token, self.sleep = http or _http, token, sleep

    @classmethod
    def from_env(cls) -> "AcsSender":
        cs = os.environ.get("KRUSGRAPH_MAIL_CONNECTION_STRING", "").strip()
        if cs:
            endpoint, key = parse_connection_string(cs)
            return cls(endpoint, key)
        endpoint = os.environ.get("KRUSGRAPH_MAIL_ENDPOINT", "").strip()
        if not endpoint.startswith("https://"):
            raise LookupError("no mail sender: set KRUSGRAPH_MAIL_CONNECTION_STRING (secret) or KRUSGRAPH_MAIL_ENDPOINT")
        return cls(endpoint)

    def _bearer(self) -> str:
        if self._token is not None:
            return self._token()
        endpoint, header = os.environ.get("IDENTITY_ENDPOINT"), os.environ.get("IDENTITY_HEADER")
        if not endpoint or not header:
            raise LookupError("no managed identity on this container (IDENTITY_ENDPOINT is not set)")
        params = {"resource": SCOPE_RESOURCE, "api-version": "2019-08-01"}
        if os.environ.get("AZURE_CLIENT_ID"):
            params["client_id"] = os.environ["AZURE_CLIENT_ID"]
        r = self.http("GET", endpoint, headers={"X-IDENTITY-HEADER": header}, params=params, timeout=10)
        if getattr(r, "status_code", 0) != 200 or not (r.json() or {}).get("access_token"):
            raise LookupError(f"the managed identity endpoint answered HTTP {getattr(r, 'status_code', '?')}")
        return r.json()["access_token"]

    def _headers(self, method: str, url: str, body: bytes) -> dict:
        if self.key is not None:
            return hmac_headers(method, url, body, self.key)
        return {"Authorization": f"Bearer {self._bearer()}"}

    def _once(self, method: str, url: str, body: bytes = b"", extra: dict | None = None):
        headers = {"Content-Type": "application/json", **(extra or {}), **self._headers(method, url, body)}
        try:
            return self.http(method, url, headers=headers, data=body if body else None, timeout=15)
        except Exception as e:  # noqa: BLE001 — a network error is tried again; logged by type only
            raise SendError(type(e).__name__, True) from None

    def send(self, to: str, subject: str, text: str, html: str, operation_id: str, headers: dict | None = None) -> str:
        """Hands one e-mail to Communication Services; returns its operation id. Raises SendError."""
        url = f"{self.endpoint}/emails:send?api-version={API_VERSION}"
        payload = {"senderAddress": sender(), "recipients": {"to": [{"address": to}]},
                   "content": {"subject": subject, "plainText": text, "html": html},
                   "replyTo": [{"address": reply_to()}], "userEngagementTrackingDisabled": True}
        if headers:
            payload["headers"] = headers
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        last: SendError | None = None
        for i in range(TRIES_NOW):
            try:
                r = self._once("POST", url, body, {"Operation-Id": operation_id})
                status = getattr(r, "status_code", 0)
                if status == 202:
                    try:
                        return str((r.json() or {}).get("id") or operation_id)
                    except ValueError:
                        return operation_id
                if status == 409:            # this operation id was taken before: the e-mail was handed over already
                    return operation_id
                wait = 0.0
                try:
                    wait = float(r.headers.get("Retry-After") or 0)
                except (TypeError, ValueError, AttributeError):
                    wait = 0.0
                raise SendError(f"HTTP {status}", status == 429 or status >= 500, status, wait)
            except SendError as e:
                last = e
                if not e.retry or i == TRIES_NOW - 1:
                    raise
                self.sleep(min(30.0, max(e.wait, 2.0 ** i)))
        raise last or SendError("unknown", True)

    def status(self, operation_id: str) -> str:
        """The operation's status: NotStarted, Running, Succeeded, Failed or Canceled ("" when it cannot be read)."""
        url = f"{self.endpoint}/emails/operations/{operation_id}?api-version={API_VERSION}"
        try:
            r = self._once("GET", url)
        except SendError:
            return ""
        if getattr(r, "status_code", 0) != 200:
            return ""
        try:
            return str((r.json() or {}).get("status") or "")
        except ValueError:
            return ""


_sender = None
_sender_lock = threading.Lock()


def get_sender():
    global _sender
    with _sender_lock:
        if _sender is None:
            _sender = AcsSender.from_env()
        return _sender


def set_sender(s) -> None:
    global _sender
    with _sender_lock:
        _sender = s


# ------------------------------------------------------------------ the limit ------------------------------------------

_limiter = None
_limiter_lock = threading.Lock()


def limiter():
    """In memory per replica: everything this replica sends, and per organisation (limits.Limiter's two scopes)."""
    global _limiter
    with _limiter_lock:
        if _limiter is None:
            from .limits import Limiter, parse
            _limiter = Limiter(parse(os.environ.get("KRUSGRAPH_MAIL_RATE") or DEFAULT_RATE),
                               parse(os.environ.get("KRUSGRAPH_MAIL_RATE_TENANT") or DEFAULT_RATE_TENANT))
        return _limiter


def set_limiter(lim) -> None:
    global _limiter
    with _limiter_lock:
        _limiter = lim


# ------------------------------------------------------------------ the outbox -----------------------------------------

def row_key(signup_key: str, step: str) -> str:
    return f"{signup_key}.{step}"


def operation_id(key: str) -> str:
    """The same Operation-Id for every try of one outbox row, so Communication Services takes it once."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"krusgraph-outbox:{key}"))


_logged_off: set[str] = set()
_logged_lock = threading.Lock()


def _log_off(key: str, step: str, tenant: str, to: str) -> None:
    with _logged_lock:
        if key in _logged_off:
            return
        if len(_logged_off) > 50000:
            _logged_off.clear()
        _logged_off.add(key)
    line({"event": "mail_not_sent", "reason": "switch_off", "step": step, "tenant": tenant, "to": masked(to)})


def forget_logged() -> None:
    """Tests: start with nothing logged."""
    with _logged_lock:
        _logged_off.clear()


def deliver(store, *, tenant: str, signup_key: str, step: str, to: str, build, clock=time.time,
            enabled_now: bool | None = None) -> str:
    """One e-mail of one step to one person, at most once. `build()` returns (mail_texts.Message, headers, token
    hashes) and is called only when the e-mail is really sent, so no token is made for an e-mail that is not.

    Returns "off" (the switch is off: logged, nothing written), "duplicate" (this step went to this person before, or
    another replica is sending it), "limited" (the rate limit: the row waits for the sweep), "accepted", "retry" or
    "failed"."""
    key = row_key(signup_key, step)
    to = (to or "").strip().lower()
    if not (enabled() if enabled_now is None else enabled_now):
        _log_off(key, step, tenant, to)
        return "off"
    now = clock()
    row = {"PartitionKey": PARTITION, "RowKey": key, "tenant": tenant, "step": step, "signup": signup_key,
           "status": "sending", "attempts": "0", "created_at": _iso(now), "updated_at": _iso(now)}
    if not store.put(row, ""):
        return "duplicate"
    return _attempt(store, key, row, to, build, now)


def _attempt(store, key: str, row: dict, to: str, build, now: float) -> str:
    """Sends the row's e-mail once (with its tries) and writes the outcome back with the row's etag."""
    if not _ADDRESS.match(to):
        return _finish(store, key, "failed", now, reason="no valid address", to=to, row=row)
    hit = limiter().check("all", row.get("tenant") or "unknown")
    if hit:
        return _finish(store, key, "retry", now, reason="rate limited", next_try=now + max(60, hit["retry_after"]),
                       count=False, row=row)
    attempts = int(row.get("attempts") or 0) + 1
    try:
        message, headers, tokens = build()
    except Exception as e:  # noqa: BLE001 — the e-mail could not be put together (a store error making a token)
        return _finish(store, key, "retry", now, reason=type(e).__name__, attempts=attempts, row=row, to=to)
    try:
        op = get_sender().send(to, message.subject, message.text, message.html, operation_id(key), headers)
    except SendError as e:
        status = "retry" if e.retry else "failed"
        return _finish(store, key, status, now, reason=e.reason, attempts=attempts, row=row, to=to, tokens=tokens)
    except Exception as e:  # noqa: BLE001 — a missing setting or identity: kept for the sweep, logged by type
        return _finish(store, key, "retry", now, reason=type(e).__name__, attempts=attempts, row=row, to=to, tokens=tokens)
    line({"event": "mail_accepted", "step": row.get("step"), "tenant": row.get("tenant"), "to": masked(to)})
    return _finish(store, key, "accepted", now, attempts=attempts, operation=op, row=row, tokens=tokens)


def _finish(store, key: str, status: str, now: float, *, row: dict, reason: str = "", attempts: int | None = None,
            next_try: float | None = None, operation: str = "", to: str = "", count: bool = True, tokens=()) -> str:
    """Writes the outcome. A retry past MAX_ATTEMPTS is failed. A failure tells the founder (address masked)."""
    attempts = int(row.get("attempts") or 0) if attempts is None else attempts
    if status == "retry" and count and attempts >= MAX_ATTEMPTS:
        status = "failed"
    if status == "retry" and next_try is None:
        next_try = now + BACKOFF[min(max(attempts - 1, 0), len(BACKOFF) - 1)]
    for _ in range(5):
        cur, etag = store.get(PARTITION, key)
        if cur is None:                       # deleted meanwhile (a deletion request): nothing to write
            return status
        new = {k: v for k, v in cur.items() if not k.startswith("_")}
        new.update(status=status, attempts=str(attempts), updated_at=_iso(now), reason=reason[:120])
        new["next_try_at"] = _iso(next_try) if status == "retry" and next_try else ""
        if operation:
            new["operation"] = operation
        if status == "accepted":
            new["sent_at"] = _iso(now)
        if tokens:
            new["tokens"] = ",".join(tokens)
        if store.put(new, etag):
            break
    if status == "failed":
        _founder({"event": "mail_failed", "tenant": row.get("tenant", ""), "step": row.get("step", ""),
                  "reason": reason[:120], "to": masked(to) if to else ""})
    elif status == "retry":
        line({"event": "mail_retry", "step": row.get("step"), "tenant": row.get("tenant"), "reason": reason[:120],
              "attempts": attempts})
    return status


def due_again(row: dict, now: float) -> bool:
    """A row the sweep tries again: retry whose time has come, or sending that a stopped replica left behind."""
    status = row.get("status")
    if status == "retry":
        nxt = row.get("next_try_at") or ""
        return not nxt or _parse(nxt) <= now
    if status == "sending":
        return _parse(row.get("updated_at") or row.get("created_at") or _iso(0)) <= now - STALE_SENDING
    return False


def retry(store, row: dict, to: str, build, clock=time.time) -> str:
    """The sweep's second (or later) try of one row: claimed with the row's etag, so one replica sends it."""
    if not enabled():
        return "off"
    key = row["RowKey"]
    now = clock()
    cur, etag = store.get(PARTITION, key)
    if cur is None or not due_again(cur, now):
        return "duplicate"
    claimed = {k: v for k, v in cur.items() if not k.startswith("_")}
    claimed.update(status="sending", updated_at=_iso(now))
    if not store.put(claimed, etag):
        return "duplicate"
    return _attempt(store, key, claimed, to, build, now)


def poll(store, row: dict, clock=time.time) -> str:
    """An accepted row: reads its operation; Succeeded -> sent; Failed or Canceled -> failed (and the founder hears)."""
    op = row.get("operation") or ""
    if not op or not enabled():
        return row.get("status", "")
    state = get_sender().status(op)
    if state == "Succeeded":
        return _finish(store, row["RowKey"], "sent", clock(), row=row)
    if state in ("Failed", "Canceled"):
        return _finish(store, row["RowKey"], "failed", clock(), row=row, reason=f"operation {state}")
    return row.get("status", "")
