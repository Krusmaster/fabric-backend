"""Krusgraph bought through Microsoft Marketplace (a transactable SaaS offer). Off unless KRUSGRAPH_MARKETPLACE=1: with
the flag off no route below exists and nothing else changes (server.build_app adds the routes only when it is on).

Three parts, each built only from what Microsoft documents (docs/MARKETPLACE-SETUP.md has the sources [M1]-[M9] with the
date read):

  /marketplace/landing?token=...   the landing page [M3]. The buyer signs in with Microsoft Entra, authorization code
                                   flow with PKCE. n204: with KRUSGRAPH_MARKETPLACE_SIGNIN_CLIENT_ID set, through /common
                                   with that separate app (work or school accounts in any organisation and personal
                                   Microsoft accounts, scopes openid profile email), as Marketplace requires [M11][M12];
                                   unset, through /organizations with the site's own app (openid profile), as before,
                                   the server resolves the purchase token with the SaaS fulfilment API [M1], shows offer,
                                   plan, quantity, status and the beneficiary tenant, and activates on the buyer's click
                                   [M1] (nothing to activate when the plan uses auto activation: the resolve already
                                   answers Subscribed and a Subscribe webhook follows [M1][M2]).
  /marketplace/webhook             the connection webhook [M2]. Each call carries an Entra bearer token: issuer our own
                                   tenant, audience the fulfilment app's id, appid or azp the Marketplace SaaS API
                                   resource 20e940b3-4c77-4b0b-9a53-9e16a1b010a7 [M2][M5]. The operation is then confirmed
                                   with Get operation [M2][M4], recorded once per operation id, and ChangePlan,
                                   ChangeQuantity and Reinstate are acknowledged with Patch operation, Success [M2][M4].
  the store                        one row per beneficiary tenant id in the Azure Table the entitlement check already
                                   reads (KRUSGRAPH_ENTITLEMENTS_TABLE, PartitionKey "marketplace", RowKey the tenant id):
                                   the best subscription's id, offer, plan, status, updated_at, and every subscription of
                                   that tenant in `subscriptions` (JSON), so a tenant with several resolves to the best
                                   active one. No user ids, names or e-mail addresses, nothing from the customer's data.
                                   OB1: the getting-started guide's progress in the same row, flags and dates only
                                   (consented, consented_at, way_chosen, way_chosen_at). RT1: with
                                   KRUSGRAPH_ACTIVITY_DATES=1, four days of use in the same row (activity.py).
                                   AR1: the current term's end day and unit per subscription (term_end, term_unit,
                                   from the subscription's `term` that the resolve, Get subscription and the webhook
                                   already carry [M1][M2]), and the best subscription's term_end in the row, for the
                                   operator's list of terms that end within 60 days (activity.py). No new call.
  /marketplace/welcome             OB1: the getting-started guide, a stable address the buyer can bookmark: three steps
                                   (approve the app, choose a way in, check your own tables) with the tenant's progress.
                                   The landing page shows the same list after activation (or at once when the
                                   subscription is already Subscribed). Opened later, the person signs in and the tenant
                                   comes from the ID token; /marketplace/guide (POST) marks a step done for that tenant.
                                   The admin consent link carries a signed `state`, so /consent/done (pages.py) marks
                                   step 1 done when Microsoft brings the administrator back with admin_consent=True.
  /welcome                         OT1: the same three steps for anyone who signs in with a work account, without a
                                   purchase (a trial, or reading and checks only): the same sign-in, cookie and
                                   /marketplace/guide. A tenant with an active subscription is sent to
                                   /marketplace/welcome. A tenant without a marketplace row keeps its progress in a row of
                                   its own (PartitionKey "guide", RowKey the tenant id): the same flags and dates, nothing
                                   else, and nothing at all until a step is marked. A quiet "Buy through Microsoft
                                   Marketplace" link (pages.marketplace_url()); no prices.

The fulfilment API is called as a separate single-tenant Entra app of the publisher (Microsoft's recommendation [M3][M5]),
with the client credentials flow and the scope 20e940b3-4c77-4b0b-9a53-9e16a1b010a7/.default [M5]:

  KRUSGRAPH_MARKETPLACE                       1 switches all of this on (default off)
  KRUSGRAPH_MARKETPLACE_TENANT_ID             the publisher's Entra tenant id (Partner Center: Microsoft Entra tenant ID)
  KRUSGRAPH_MARKETPLACE_CLIENT_ID             the fulfilment app's id (Partner Center: Microsoft Entra application ID)
  KRUSGRAPH_MARKETPLACE_CLIENT_SECRET         its client secret, as a container-app secret reference, or
  KRUSGRAPH_MARKETPLACE_CLIENT_SECRET_KEYVAULT_URI  https://<vault>.vault.azure.net/secrets/<name>, read with the managed
                                              identity (keyvault.py); then the variable above is not used
  KRUSGRAPH_MARKETPLACE_OFFER_URL             the offer's Marketplace page; the upgrade answer links to it
  KRUSGRAPH_MARKETPLACE_TABLE                 the table, default KRUSGRAPH_ENTITLEMENTS_TABLE; the identity needs
                                              "Storage Table Data Contributor" on it (it writes)
  KRUSGRAPH_MARKETPLACE_STORE                 "memory" keeps the rows in memory only (a local test, never production)
  KRUSGRAPH_MARKETPLACE_SIGNIN_CLIENT_ID      n204: the landing page's own sign-in app ("Krusgraph Marketplace sign-in",
                                              AzureADandPersonalMicrosoftAccount); unset keeps the site's app
  KRUSGRAPH_MARKETPLACE_SIGNIN_CLIENT_SECRET  its client secret, as a container-app secret reference, or
  KRUSGRAPH_MARKETPLACE_SIGNIN_CLIENT_SECRET_KEYVAULT_URI  a Key Vault reference read with the managed identity

The site's main Entra app (ENTRA_CLIENT_ID) keeps its audience, AzureADMultipleOrgs: the Fabric flows depend on it and
deploy/azure_containerapp.py checks it. Personal accounts reach only the landing page, through the separate app.

Tokens, the purchase token and the client secret are never logged and never shown. The log lines name the action, the
subscription id and the outcome only.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import html
import json
import logging
import os
import re
import secrets
import threading
import time
import uuid
from urllib.parse import quote, urlencode

AUTHORITY = "https://login.microsoftonline.com"
SAAS_RESOURCE = "20e940b3-4c77-4b0b-9a53-9e16a1b010a7"          # the Marketplace SaaS API [M5]; also appid/azp on webhooks [M2]
SAAS_SCOPE = f"{SAAS_RESOURCE}/.default"
API = "https://marketplaceapi.microsoft.com/api/saas"
API_VERSION = "2018-08-31"
MSA_TENANT = "9188040d-6c67-4c5b-b112-36a304b66dad"             # personal Microsoft accounts [M3][M14]
SIGNIN_SCOPE_COMMON = "openid profile email"                     # n204: the separate sign-in app; no Graph call, so not
SIGNIN_SCOPE_SITE = "openid profile"                             # even User.Read (policy 1000.3 allows User.Read at most)

LANDING_PATH, CALLBACK_PATH, ACTIVATE_PATH, WEBHOOK_PATH = (
    "/marketplace/landing", "/marketplace/callback", "/marketplace/activate", "/marketplace/webhook")
WELCOME_PATH, GUIDE_PATH = "/marketplace/welcome", "/marketplace/guide"     # OB1: the getting-started guide
TRIAL_WELCOME_PATH = "/welcome"          # OT1: the same guide for a work account without a purchase
ADMIN_STEPS_PATH = "/marketplace/admin-steps"   # EN3: each administrator's steps (admin_steps.py), after a purchase
TRIAL_ADMIN_STEPS_PATH = "/welcome/admin-steps"  # EN3: the same steps without purchase context
CONSENT_RETURN_PATH = "/consent/done"    # pages.CONSENT_PATH: the admin consent's registered return address (n68)
FLOW_COOKIE = "__Host-kg_mp_flow"        # the sign-in in progress: state, PKCE verifier, nonce, the purchase token
SESSION_COOKIE = "__Host-kg_mp_sub"      # after sign-in: the subscription the buyer may activate, and a CSRF value
GUIDE_COOKIE = "__Host-kg_mp_guide"      # OB1: the tenant whose guide this browser may see and tick, and a CSRF value
FLOW_TTL = 600
GUIDE_TTL = 3600
GUIDE_FLAGS = ("consented", "way_chosen")                       # OB1: the guide's progress, per tenant
GUIDE_KEYS = tuple(k for f in GUIDE_FLAGS for k in (f, f + "_at"))
ACTIVITY_KEYS = ("first_check_at", "first_create_at", "last_activity_at", "last_create_at")   # RT1: activity.py, days only
PUBLISH_KEYS = ("fabric_published_at",)  # AU1: the day the operator marked the tenant as added to Fabric's publish list
KEPT_KEYS = GUIDE_KEYS + ACTIVITY_KEYS + PUBLISH_KEYS   # what a rewrite of the tenant's row carries over
TERM_KEYS = ("term_end", "term_unit")   # AR1: per subscription, kept by record()'s merge; the row's term_end is the best's
_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TERM_UNIT = re.compile(r"^P\d{1,2}[MY]$")
CONSENT_STATE_PREFIX = "mp."

ACTIONS = ("Subscribe", "ChangePlan", "ChangeQuantity", "Renew", "Suspend", "Reinstate", "Unsubscribe")
ACKNOWLEDGED = {"ChangePlan", "ChangeQuantity", "Reinstate"}       # answered with Patch operation [M4]
STATUS_AFTER = {"Subscribe": "Subscribed", "Renew": "Subscribed", "Reinstate": "Subscribed", "Suspend": "Suspended",
                "Unsubscribe": "Unsubscribed"}                     # ChangePlan and ChangeQuantity keep the status
RANK = {"Subscribed": 3, "Suspended": 2, "PendingFulfillmentStart": 1, "Unsubscribed": 0}
ACTIVE = {"Subscribed"}
PARTITION, OP_PARTITION = "marketplace", "marketplace-op"
GUIDE_PARTITION = "guide"                # OT1: the guide's progress of a tenant without a marketplace row
GUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
SUBSCRIPTION_TTL = 60                    # how long a tenant's row is cached for the licence check

log = logging.getLogger("krusgraph.marketplace")


def enabled() -> bool:
    return os.environ.get("KRUSGRAPH_MARKETPLACE", "0").strip().lower() in {"1", "true", "yes", "on"}


def offer_url() -> str:
    """Where the upgrade answer sends a tenant without a subscription: the offer, else the entitlement check's page."""
    explicit = os.environ.get("KRUSGRAPH_MARKETPLACE_OFFER_URL", "").strip()
    if explicit.startswith("https://"):
        return explicit
    from .entitlements import upgrade_url
    return upgrade_url()


def _now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _http(method: str, url: str, **kw):
    import requests
    return requests.request(method, url, timeout=kw.pop("timeout", 8), **kw)


class MarketplaceError(Exception):
    """A call to Entra, the fulfilment API or the store did not give the answer needed. The text never holds a token."""

    def __init__(self, text: str, status: int = 0) -> None:
        super().__init__(text)
        self.status = status


# ------------------------------------------------------------------ configuration ----------------------------------

class Config:
    def __init__(self, tenant_id: str, client_id: str, secret: str = "", secret_reader=None) -> None:
        self.tenant_id, self.client_id = tenant_id.lower(), client_id.lower()
        self._secret, self._reader = secret, secret_reader

    def __repr__(self) -> str:                                     # the secret never appears in a repr
        return f"marketplace.Config(tenant_id={self.tenant_id!r}, client_id={self.client_id!r})"

    def secret(self, refresh: bool = False) -> str:
        return self._reader.get(refresh) if self._reader is not None else self._secret

    @classmethod
    def from_env(cls) -> "Config":
        tid = os.environ.get("KRUSGRAPH_MARKETPLACE_TENANT_ID", "").strip()
        cid = os.environ.get("KRUSGRAPH_MARKETPLACE_CLIENT_ID", "").strip()
        uri = os.environ.get("KRUSGRAPH_MARKETPLACE_CLIENT_SECRET_KEYVAULT_URI", "").strip()
        sec = os.environ.get("KRUSGRAPH_MARKETPLACE_CLIENT_SECRET", "").strip()
        missing = [n for n, v in (("KRUSGRAPH_MARKETPLACE_TENANT_ID", tid), ("KRUSGRAPH_MARKETPLACE_CLIENT_ID", cid)) if not v]
        if not (uri or sec):
            missing.append("KRUSGRAPH_MARKETPLACE_CLIENT_SECRET or KRUSGRAPH_MARKETPLACE_CLIENT_SECRET_KEYVAULT_URI")
        if missing:
            raise ValueError("KRUSGRAPH_MARKETPLACE=1 needs " + ", ".join(missing))
        if not (GUID.match(tid) and GUID.match(cid)):
            raise ValueError("KRUSGRAPH_MARKETPLACE_TENANT_ID and KRUSGRAPH_MARKETPLACE_CLIENT_ID must be GUIDs")
        reader = None
        if uri:
            from . import keyvault
            try:
                reader = keyvault.SecretReader(uri)
            except ValueError:
                raise ValueError("KRUSGRAPH_MARKETPLACE_CLIENT_SECRET_KEYVAULT_URI must look like "
                                 "https://<vault>.vault.azure.net/secrets/<name>") from None
        return cls(tid, cid, "" if reader else sec, reader)


class SignInConfig:
    """n204: the landing page's own sign-in app (KRUSGRAPH_MARKETPLACE_SIGNIN_CLIENT_ID): work or school accounts in any
    organisation and personal Microsoft accounts (signInAudience AzureADandPersonalMicrosoftAccount [M13]), used through
    /common [M12] and only for this sign-in. Its secret is a container-app secret reference or a Key Vault reference,
    never in code; it never appears in a repr."""

    def __init__(self, client_id: str, secret: str = "", secret_reader=None) -> None:
        self.client_id = client_id.lower()
        self._secret, self._reader = secret, secret_reader

    def __repr__(self) -> str:
        return f"marketplace.SignInConfig(client_id={self.client_id!r})"

    def secret(self, refresh: bool = False) -> str:
        return self._reader.get(refresh) if self._reader is not None else self._secret

    @classmethod
    def from_env(cls) -> "SignInConfig | None":
        """None when KRUSGRAPH_MARKETPLACE_SIGNIN_CLIENT_ID is unset (the landing page keeps the site's app). Set, a
        missing secret, an id that is not a GUID, or the site's own app id stop startup."""
        cid = os.environ.get("KRUSGRAPH_MARKETPLACE_SIGNIN_CLIENT_ID", "").strip()
        uri = os.environ.get("KRUSGRAPH_MARKETPLACE_SIGNIN_CLIENT_SECRET_KEYVAULT_URI", "").strip()
        sec = os.environ.get("KRUSGRAPH_MARKETPLACE_SIGNIN_CLIENT_SECRET", "").strip()
        if not cid:
            return None
        if not GUID.match(cid):
            raise ValueError("KRUSGRAPH_MARKETPLACE_SIGNIN_CLIENT_ID must be a GUID")
        if cid.lower() == os.environ.get("ENTRA_CLIENT_ID", "").strip().lower():
            raise ValueError("KRUSGRAPH_MARKETPLACE_SIGNIN_CLIENT_ID must be the separate sign-in app, not ENTRA_CLIENT_ID "
                             "(the site's app stays work and school accounts only)")
        if not (uri or sec):
            raise ValueError("KRUSGRAPH_MARKETPLACE_SIGNIN_CLIENT_ID needs KRUSGRAPH_MARKETPLACE_SIGNIN_CLIENT_SECRET or "
                             "KRUSGRAPH_MARKETPLACE_SIGNIN_CLIENT_SECRET_KEYVAULT_URI")
        reader = None
        if uri:
            from . import keyvault
            try:
                reader = keyvault.SecretReader(uri)
            except ValueError:
                raise ValueError("KRUSGRAPH_MARKETPLACE_SIGNIN_CLIENT_SECRET_KEYVAULT_URI must look like "
                                 "https://<vault>.vault.azure.net/secrets/<name>") from None
        return cls(cid, "" if reader else sec, reader)


# ------------------------------------------------------------------ the fulfilment API -----------------------------

class Fulfilment:
    """SaaS fulfilment APIs v2 [M1][M4] as the publisher's app (client credentials [M5]). `http(method, url, **kw)`
    is requests.request in production and a fake in tests."""

    def __init__(self, cfg: Config, http=None, clock=time.time) -> None:
        self.cfg, self.http, self.clock = cfg, http or _http, clock
        self._token: tuple[str, float] | None = None
        self._lock = threading.Lock()

    def token(self) -> str:
        with self._lock:
            if self._token and self.clock() < self._token[1]:
                return self._token[0]
        for attempt in (0, 1):
            r = self.http("POST", f"{AUTHORITY}/{self.cfg.tenant_id}/oauth2/v2.0/token", timeout=8, data={
                "grant_type": "client_credentials", "client_id": self.cfg.client_id,
                "client_secret": self.cfg.secret(refresh=attempt == 1), "scope": SAAS_SCOPE})
            body = _json(r)
            if r.status_code == 200 and body.get("access_token"):
                ttl = int(body.get("expires_in") or 3600)
                with self._lock:
                    self._token = (body["access_token"], self.clock() + max(60, ttl - 300))
                return body["access_token"]
            code = str(body.get("error") or "")
            if attempt == 0 and code in {"invalid_client", "unauthorized_client"} and getattr(self.cfg, "_reader", None):
                continue                                       # a secret rotated in Key Vault: read it again once
            raise MarketplaceError(f"Microsoft Entra refused the fulfilment app's token request ({code or r.status_code})",
                                   r.status_code)
        raise MarketplaceError("Microsoft Entra refused the fulfilment app's token request")

    def _call(self, method: str, path: str, timeout: float = 8, **kw):
        headers = {"Authorization": f"Bearer {self.token()}", "Content-Type": "application/json",
                   "x-ms-requestid": str(uuid.uuid4()), "x-ms-correlationid": str(uuid.uuid4()), **kw.pop("headers", {})}
        sep = "&" if "?" in path else "?"
        return self.http(method, f"{API}{path}{sep}api-version={API_VERSION}", headers=headers, timeout=timeout, **kw)

    def resolve(self, marketplace_token: str) -> dict:
        """POST subscriptions/resolve with x-ms-marketplace-token [M1]. 400 means the token is missing, malformed or
        expired (valid 24 hours)."""
        r = self._call("POST", "/subscriptions/resolve", headers={"x-ms-marketplace-token": marketplace_token})
        if r.status_code == 200:
            return _json(r)
        raise MarketplaceError({400: "expired"}.get(r.status_code, f"the fulfilment API answered HTTP {r.status_code}"),
                               r.status_code)

    def activate(self, subscription_id: str) -> None:
        """POST subscriptions/{id}/activate [M1]; 200 has no body."""
        r = self._call("POST", f"/subscriptions/{quote(subscription_id, safe='')}/activate")
        if r.status_code != 200:
            raise MarketplaceError(f"the fulfilment API answered HTTP {r.status_code} to activate", r.status_code)

    def subscription(self, subscription_id: str) -> dict:
        r = self._call("GET", f"/subscriptions/{quote(subscription_id, safe='')}")
        if r.status_code != 200:
            raise MarketplaceError(f"the fulfilment API answered HTTP {r.status_code} to get the subscription", r.status_code)
        return _json(r)

    def operation(self, subscription_id: str, operation_id: str, timeout: float = 4) -> dict:
        """GET subscriptions/{id}/operations/{operationId} [M4]: how a webhook call is confirmed [M2]."""
        r = self._call("GET", f"/subscriptions/{quote(subscription_id, safe='')}/operations/{quote(operation_id, safe='')}",
                       timeout=timeout)
        if r.status_code != 200:
            raise MarketplaceError(f"the fulfilment API answered HTTP {r.status_code} to get the operation", r.status_code)
        return _json(r)

    def acknowledge(self, subscription_id: str, operation_id: str, success: bool = True) -> int:
        """PATCH subscriptions/{id}/operations/{operationId} {"status": "Success"} [M4]."""
        r = self._call("PATCH", f"/subscriptions/{quote(subscription_id, safe='')}/operations/{quote(operation_id, safe='')}",
                       timeout=6, data=json.dumps({"status": "Success" if success else "Failure"}))
        return r.status_code


def _json(r) -> dict:
    try:
        body = r.json()
    except Exception:  # noqa: BLE001
        return {}
    return body if isinstance(body, dict) else {}


# ------------------------------------------------------------------ the webhook's token ----------------------------

class WebhookTokenError(Exception):
    pass


class WebhookValidator:
    """The bearer token on a webhook call [M2]: signed by Entra (keys of the publisher's tenant [M6]), issuer that tenant
    (v2.0 or v1.0 form [M6]), `tid` that tenant, `aud` the fulfilment app's id, `appid` or `azp` the Marketplace SaaS API
    resource, not expired."""

    def __init__(self, cfg: Config, jwks_client=None) -> None:
        self.cfg = cfg
        if jwks_client is None:
            import jwt
            jwks_client = jwt.PyJWKClient(f"{AUTHORITY}/{cfg.tenant_id}/discovery/v2.0/keys", cache_keys=True, lifespan=3600)
        self.jwks = jwks_client

    def validate(self, token: str) -> dict:
        import jwt
        try:
            key = self.jwks.get_signing_key_from_jwt(token).key
            claims = jwt.decode(token, key, algorithms=["RS256"], audience=self.cfg.client_id,
                                options={"require": ["exp", "iss", "aud", "tid"]}, leeway=60)
        except jwt.InvalidAudienceError:
            raise WebhookTokenError("wrong audience") from None
        except jwt.ExpiredSignatureError:
            raise WebhookTokenError("expired") from None
        except Exception as e:  # noqa: BLE001 — every other failure: not a token we accept
            raise WebhookTokenError(f"invalid token ({type(e).__name__})") from None
        tid = str(claims.get("tid", "")).lower()
        if tid != self.cfg.tenant_id:
            raise WebhookTokenError("wrong tenant")
        if str(claims.get("iss", "")).lower() not in {f"{AUTHORITY}/{tid}/v2.0", f"https://sts.windows.net/{tid}/"}:
            raise WebhookTokenError("wrong issuer")
        caller = str(claims.get("appid") or claims.get("azp") or "").lower()
        if caller != SAAS_RESOURCE:
            raise WebhookTokenError("wrong appid")
        return claims


# ------------------------------------------------------------------ the store --------------------------------------

def _best(subs: dict) -> tuple[str, dict] | None:
    """The subscription that decides for the tenant: the highest status (Subscribed first), then the latest change."""
    if not subs:
        return None
    return max(subs.items(), key=lambda kv: (RANK.get(kv[1].get("status"), -1), kv[1].get("updated_at", ""), kv[0]))


def tenant_row(tid: str, subs: dict, guide: dict | None = None) -> dict:
    """The row for one beneficiary tenant: the best subscription's fields, and all of them as JSON. OB1: `guide` carries
    the getting-started guide's flags and dates (GUIDE_KEYS) over from the row before; RT1: and the four activity days
    (ACTIVITY_KEYS, activity.py); nothing else is kept."""
    best = _best(subs)
    sid, b = best if best else ("", {})
    kept = {k: (bool(v) if k in GUIDE_FLAGS else str(v)[:40]) for k, v in (guide or {}).items() if k in KEPT_KEYS}
    term = {"term_end": str(b["term_end"])[:10]} if b.get("term_end") else {}   # AR1: only when Microsoft gave one
    return {"PartitionKey": PARTITION, "RowKey": tid.lower(), "subscription_id": sid, "offer": b.get("offer", ""),
            "plan": b.get("plan", ""), "status": b.get("status", ""), "active": b.get("status") in ACTIVE,
            "updated_at": _now_iso(), "subscriptions": json.dumps(subs, sort_keys=True), **term, **kept}


def _subs_of(row: dict | None) -> dict:
    try:
        subs = json.loads((row or {}).get("subscriptions") or "{}")
    except ValueError:
        return {}
    return subs if isinstance(subs, dict) else {}


class MemoryStore:
    """The same rows in memory: tests and a local try-out (KRUSGRAPH_MARKETPLACE_STORE=memory), never production."""

    def __init__(self) -> None:
        self.rows: dict[tuple[str, str], dict] = {}
        self._lock = threading.Lock()

    def get(self, pk: str, rk: str) -> tuple[dict | None, str]:
        with self._lock:
            row = self.rows.get((pk, rk))
            return (dict(row), str(row.get("_etag"))) if row else (None, "")

    def put(self, row: dict, etag: str = "") -> bool:
        """Insert (etag "") or replace when the etag still matches; False when another write came first."""
        with self._lock:
            key = (row["PartitionKey"], row["RowKey"])
            old = self.rows.get(key)
            if (old is None) != (etag == "") or (old is not None and str(old.get("_etag")) != etag):
                return False
            self.rows[key] = {**row, "_etag": secrets.token_hex(4)}
            return True

    def query(self, pk: str, limit: int = 5000) -> list[dict]:
        """n213: every row of one partition (the trial sweep), at most `limit`."""
        with self._lock:
            return [dict(r) for (p, _), r in sorted(self.rows.items()) if p == pk][:limit]

    def delete(self, pk: str, rk: str) -> bool:
        """SU2: removes one row (a deletion request); False when there was none."""
        with self._lock:
            return self.rows.pop((pk, rk), None) is not None


class TableStore:
    """Azure Table Storage with the managed identity (Entra authorization, x-ms-version 2019-02-02), the same
    mechanism entitlements.TableSource reads with. Insert with POST, replace with PUT and If-Match (optimistic
    concurrency), so two webhook calls for one tenant never lose each other's subscription."""

    def __init__(self, table_url: str, http=None, token=None) -> None:
        from .entitlements import TableSource
        self._source = TableSource(table_url)          # parses the URL and fetches the identity token the same way
        self.base, self.http, self._token = self._source.base, http or _http, token

    def _headers(self) -> dict:
        bearer = self._token() if self._token is not None else self._source._bearer()
        return {"Authorization": f"Bearer {bearer}", "x-ms-version": "2019-02-02",
                "Accept": "application/json;odata=nometadata", "Content-Type": "application/json"}

    def _url(self, pk: str, rk: str) -> str:
        esc = lambda s: quote(s.replace("'", "''"), safe="")  # noqa: E731
        return f"{self.base}(PartitionKey='{esc(pk)}',RowKey='{esc(rk)}')"

    def get(self, pk: str, rk: str) -> tuple[dict | None, str]:
        r = self.http("GET", self._url(pk, rk), headers=self._headers(), timeout=4)
        if r.status_code == 404:
            return None, ""
        if r.status_code != 200:
            raise MarketplaceError(f"the table answered HTTP {r.status_code}", r.status_code)
        return _json(r), r.headers.get("ETag", "")

    def put(self, row: dict, etag: str = "") -> bool:
        body = json.dumps({k: v for k, v in row.items() if not k.startswith("_")})
        if etag:
            r = self.http("PUT", self._url(row["PartitionKey"], row["RowKey"]), headers={**self._headers(), "If-Match": etag},
                          data=body, timeout=4)
        else:
            r = self.http("POST", self.base, headers={**self._headers(), "Prefer": "return-no-content"}, data=body, timeout=4)
        if r.status_code in (409, 412):
            return False
        if r.status_code not in (200, 201, 204):
            raise MarketplaceError(f"the table answered HTTP {r.status_code}", r.status_code)
        return True

    def query(self, pk: str, limit: int = 5000) -> list[dict]:
        """n213: every row of one partition (the trial sweep), following the table's continuation headers, at most
        `limit` rows. Query Entities with $filter on PartitionKey (Entra authorization, as get and put)."""
        out: list[dict] = []
        params = {"$filter": f"PartitionKey eq '{pk.replace(chr(39), chr(39) * 2)}'"}
        while len(out) < limit:
            r = self.http("GET", f"{self.base}()", headers=self._headers(), params=params, timeout=8)
            if r.status_code != 200:
                raise MarketplaceError(f"the table answered HTTP {r.status_code}", r.status_code)
            out.extend((_json(r).get("value") or [])[: limit - len(out)])
            npk, nrk = r.headers.get("x-ms-continuation-NextPartitionKey"), r.headers.get("x-ms-continuation-NextRowKey")
            if not npk:
                break
            params = {**params, "NextPartitionKey": npk, "NextRowKey": nrk or ""}
        return out

    def delete(self, pk: str, rk: str) -> bool:
        """SU2: Delete Entity with If-Match * (whatever its version); False when there was no such row."""
        r = self.http("DELETE", self._url(pk, rk), headers={**self._headers(), "If-Match": "*"}, timeout=4)
        if r.status_code == 404:
            return False
        if r.status_code not in (200, 202, 204):
            raise MarketplaceError(f"the table answered HTTP {r.status_code}", r.status_code)
        return True


class Subscriptions:
    """The rows: per tenant (best active subscription first) and per webhook operation (idempotency)."""

    def __init__(self, store, clock=time.time) -> None:
        self.store, self.clock = store, clock
        self._cache: dict[str, tuple[dict | None, float]] = {}
        self._lock = threading.Lock()

    def tenant(self, tid: str, cached: bool = True) -> dict | None:
        tid = tid.lower()
        with self._lock:
            hit = self._cache.get(tid)
            if cached and hit and self.clock() - hit[1] < SUBSCRIPTION_TTL:
                return hit[0]
        row, _ = self.store.get(PARTITION, tid)
        with self._lock:
            self._cache[tid] = (row, self.clock())
        return row

    def active(self, tid: str) -> bool:
        row = self.tenant(tid)
        return bool(row and row.get("status") in ACTIVE)

    def forget(self, tid: str) -> None:
        """APBUY1: the next read of this tenant's row goes to the store."""
        with self._lock:
            self._cache.pop(tid.lower(), None)

    def record(self, tid: str, subscription_id: str, fields: dict, at: str = "") -> dict:
        """Merge one subscription's fields into its tenant's row. `at` (the operation's timeStamp) keeps an older
        operation that arrives late from overwriting a newer one."""
        tid, subscription_id = tid.lower(), subscription_id.lower()
        for _ in range(5):
            row, etag = self.store.get(PARTITION, tid)
            subs = _subs_of(row)
            old = subs.get(subscription_id) or {}
            if at and old.get("op_at") and old["op_at"] > at:
                return row or {}
            new = {**old, **{k: v for k, v in fields.items() if v not in (None, "")}, "updated_at": _now_iso()}
            if not old:
                new["since"] = new["updated_at"][:10]      # AU1: the day the subscription was first recorded
            if at:
                new["op_at"] = at
            subs[subscription_id] = new
            out = tenant_row(tid, subs, row)
            if self.store.put(out, etag):
                with self._lock:
                    self._cache.pop(tid, None)
                return out
        raise MarketplaceError("the tenant's row kept changing while it was written")

    def mark_step(self, tid: str, flag: str) -> dict | None:
        """OB1: one step of the getting-started guide done for a tenant that has a row: the flag and when, nothing
        about who. A tenant without a row (no subscription) gets none; a step already done keeps its first date."""
        if flag not in GUIDE_FLAGS:
            raise ValueError(f"unknown step {flag!r}")
        tid = tid.lower()
        for _ in range(5):
            row, etag = self.store.get(PARTITION, tid)
            if row is None:
                return None
            if row.get(flag):
                return row
            out = tenant_row(tid, _subs_of(row), {**{k: row[k] for k in KEPT_KEYS if k in row},
                                                  flag: True, flag + "_at": _now_iso()})
            if self.store.put(out, etag):
                with self._lock:
                    self._cache.pop(tid, None)
                return out
        raise MarketplaceError("the tenant's row kept changing while it was written")

    def guide_row(self, tid: str) -> dict | None:
        """OT1: the guide's progress of a tenant without a marketplace row (PartitionKey "guide"), or None."""
        row, _ = self.store.get(GUIDE_PARTITION, tid.lower())
        return row

    def progress(self, tid: str) -> tuple[dict | None, bool]:
        """OT1: where a tenant's guide progress is read from, and whether its subscription is active: the marketplace
        row when the tenant has one (OB1), else the row of its own (or None before any step is marked)."""
        row = self.tenant(tid, cached=False)
        if row is not None:
            return row, row.get("status") in ACTIVE
        return self.guide_row(tid), False

    def mark_guide(self, tid: str, flag: str) -> dict:
        """OT1: one step done for a tenant without a purchase: its own row in GUIDE_PARTITION, created on the first
        step, holding the tenant id as the key and the flags and dates (GUIDE_KEYS) only, nothing about who. A step
        already done keeps its first date."""
        if flag not in GUIDE_FLAGS:
            raise ValueError(f"unknown step {flag!r}")
        tid = tid.lower()
        if not GUID.match(tid):
            raise ValueError("not a tenant id")
        for _ in range(5):
            row, etag = self.store.get(GUIDE_PARTITION, tid)
            if row is not None and row.get(flag):
                return row
            kept = {k: (bool(v) if k in GUIDE_FLAGS else str(v)[:40]) for k, v in (row or {}).items() if k in GUIDE_KEYS}
            out = {"PartitionKey": GUIDE_PARTITION, "RowKey": tid, **kept, flag: True, flag + "_at": _now_iso()}
            if self.store.put(out, etag if row is not None else ""):
                return out
        raise MarketplaceError("the tenant's guide row kept changing while it was written")

    def mark_progress(self, tid: str, flag: str) -> bool:
        """OT1: mark a step where progress() reads it: the marketplace row when there is one (OB1's mark_step), else
        the tenant's guide row. True when the tenant has an active subscription (the list it belongs to is
        /marketplace/welcome), False otherwise (/welcome)."""
        row = self.mark_step(tid, flag)
        if row is not None:
            return row.get("status") in ACTIVE
        self.mark_guide(tid, flag)
        return False

    def seen(self, operation_id: str) -> bool:
        row, _ = self.store.get(OP_PARTITION, operation_id.lower())
        return row is not None

    def mark(self, operation_id: str, action: str, subscription_id: str) -> None:
        self.store.put({"PartitionKey": OP_PARTITION, "RowKey": operation_id.lower(), "action": action,
                        "subscription_id": subscription_id.lower(), "at": _now_iso()})


_subs: Subscriptions | None = None
_subs_lock = threading.Lock()


def store() -> Subscriptions:
    """The process's store, from the environment (tests replace it with set_store)."""
    global _subs
    with _subs_lock:
        if _subs is None:
            if os.environ.get("KRUSGRAPH_MARKETPLACE_STORE", "").strip().lower() == "memory":
                _subs = Subscriptions(MemoryStore())
            else:
                url = (os.environ.get("KRUSGRAPH_MARKETPLACE_TABLE", "").strip()
                       or os.environ.get("KRUSGRAPH_ENTITLEMENTS_TABLE", "").strip())
                if not url:
                    raise MarketplaceError("no store: set KRUSGRAPH_ENTITLEMENTS_TABLE (or KRUSGRAPH_MARKETPLACE_TABLE)")
                _subs = Subscriptions(TableStore(url))
        return _subs


def set_store(subs: Subscriptions | None) -> None:
    global _subs
    with _subs_lock:
        _subs = subs


def features(tid: str | None) -> set[str]:
    """For the entitlement check: every paid feature while the tenant has an active subscription. A store that cannot
    be read raises, and the check then refuses the paid feature for that call (never the free ones)."""
    if not tid:
        return set()
    subs = store()
    if subs.active(tid):
        return {"*"}
    row = subs.tenant(tid, cached=False)          # APBUY1: a "no" is read again, so a fresh purchase counts at once
    return {"*"} if row and row.get("status") in ACTIVE else set()


def forget(tid: str | None) -> None:
    """APBUY1: drop the process's cached row of one tenant, if a store has been built (never builds one)."""
    if tid and _subs is not None:
        _subs.forget(tid)


def term_fields(sub: dict) -> dict:
    """AR1: the current term of a subscription as the fulfilment API gives it (`term`: startDate, endDate, termUnit
    [M1][M2]): the end as a day (YYYY-MM-DD) and the unit (P1M, P1Y, ...). Empty strings when absent or malformed, so
    record() keeps what the row already had."""
    term = sub.get("term") if isinstance(sub.get("term"), dict) else {}
    end, unit = str(term.get("endDate") or "").strip()[:10], str(term.get("termUnit") or "").strip()
    try:
        end = end if _DAY.match(end) and time.strptime(end, "%Y-%m-%d") else ""
    except ValueError:
        end = ""
    return {"term_end": end, "term_unit": unit if _TERM_UNIT.match(unit) else ""}


def subscription_fields(sub: dict) -> dict:
    """What is kept of a subscription: ids, offer, plan, quantity, status, trial and test flags, and (AR1) the current
    term's end day and unit. Never the beneficiary's or purchaser's e-mail address, object id or puid."""
    return {"offer": str(sub.get("offerId") or "")[:100], "plan": str(sub.get("planId") or "")[:100],
            "quantity": sub.get("quantity") if isinstance(sub.get("quantity"), int) else None,
            "status": str(sub.get("saasSubscriptionStatus") or "").strip()[:40],
            "free_trial": bool(sub.get("isFreeTrial")), "test": bool(sub.get("isTest")), **term_fields(sub)}


def _tenant_of(sub: dict, who: str = "beneficiary") -> str:
    t = str(((sub.get(who) or {}) if isinstance(sub.get(who), dict) else {}).get("tenantId") or "").lower()
    return t if GUID.match(t) else ""


# ------------------------------------------------------------------ the webhook ------------------------------------

def handle_webhook(body: dict, fulfilment: Fulfilment, subs: Subscriptions, run_later=None) -> tuple[int, dict]:
    """One webhook call whose token is already valid -> (HTTP status, JSON answer). 200 acknowledges [M2]; 503 asks
    Microsoft to call again (its retry policy: 500 retries over eight hours [M2]); 4xx is never answered to a
    ChangePlan or ChangeQuantity, because there it means "rejected" [M2]."""
    if not isinstance(body, dict):
        return 400, {"error": "the body is not a JSON object"}
    op_id, sid, action = (str(body.get(k) or "").strip() for k in ("id", "subscriptionId", "action"))
    if not (GUID.match(op_id) and GUID.match(sid)):
        return 400, {"error": "id and subscriptionId must be GUIDs"}
    if action not in ACTIONS:
        log.info("marketplace webhook: action %s ignored (subscription %s)", action[:40], sid)
        return 200, {"ok": True, "ignored": action[:40]}
    try:
        if subs.seen(op_id):
            return 200, {"ok": True, "duplicate": True}
        op = fulfilment.operation(sid, op_id)
    except MarketplaceError as e:
        log.warning("marketplace webhook: %s on %s not confirmed yet: %s", action, sid, e)
        return 503, {"error": "the operation could not be confirmed yet; call again"}
    if str(op.get("subscriptionId") or "").lower() != sid.lower() or (op.get("action") and op.get("action") != action):
        log.warning("marketplace webhook: %s on %s does not match Get operation", action, sid)
        return (503 if action in {"ChangePlan", "ChangeQuantity"} else 400), {"error": "the operation does not match"}
    sub = body.get("subscription") if isinstance(body.get("subscription"), dict) else {}
    try:
        if not _tenant_of(sub):
            sub = fulfilment.subscription(sid)
        tid = _tenant_of(sub)
        if not tid:
            return 503, {"error": "the subscription names no beneficiary tenant yet"}
        fields = {"offer": str(body.get("offerId") or sub.get("offerId") or "")[:100],
                  "free_trial": bool(sub.get("isFreeTrial")), "test": bool(sub.get("isTest")), **term_fields(sub)}
        if action == "ChangePlan":
            fields["plan"] = str(op.get("planId") or body.get("planId") or "")[:100]
        elif action == "ChangeQuantity":
            q = op.get("quantity", body.get("quantity"))
            fields["quantity"] = q if isinstance(q, int) else None
        else:
            fields["plan"] = str(body.get("planId") or sub.get("planId") or "")[:100]
            fields["status"] = STATUS_AFTER[action]
        if action in {"ChangePlan", "ChangeQuantity"}:      # the status the subscription has; empty keeps the row's
            fields["status"] = str(sub.get("saasSubscriptionStatus") or "").strip()
        subs.record(tid, sid, fields, at=str(body.get("timeStamp") or ""))
        subs.mark(op_id, action, sid)
    except MarketplaceError as e:
        log.warning("marketplace webhook: %s on %s not recorded: %s", action, sid, e)
        return 503, {"error": "not recorded; call again"}
    log.info("marketplace webhook: %s on %s recorded", action, sid)
    if action in ACKNOWLEDGED:
        def ack():
            try:
                status = fulfilment.acknowledge(sid, op_id, True)
                log.info("marketplace webhook: %s on %s acknowledged (HTTP %s)", action, sid, status)
            except Exception as e:  # noqa: BLE001 — unanswered means accepted [M2]; logged without the request
                log.warning("marketplace webhook: acknowledging %s on %s failed: %s", action, sid, type(e).__name__)
        (run_later or _background)(ack)
    return 200, {"ok": True}


def _background(fn) -> None:
    threading.Thread(target=fn, daemon=True, name="marketplace-ack").start()


# ------------------------------------------------------------------ the landing page -------------------------------

def _b64(data: dict) -> str:
    return base64.urlsafe_b64encode(json.dumps(data, separators=(",", ":")).encode()).decode().rstrip("=")


def _unb64(text: str) -> dict:
    try:
        out = json.loads(base64.urlsafe_b64decode(text + "=" * (-len(text) % 4)))
        return out if isinstance(out, dict) else {}
    except Exception:  # noqa: BLE001
        return {}


def _seal(data: dict, key: bytes) -> str:
    """n204: the landing page's cookies carry an HMAC, so a hand-made cookie (another subscription id, another tenant)
    is refused. The key is derived from the fulfilment app's secret, which both replicas share."""
    body = _b64(data)
    mac = base64.urlsafe_b64encode(hmac.new(key, body.encode(), hashlib.sha256).digest()).decode().rstrip("=")
    return f"{body}.{mac}"


def _unseal(text: str, key: bytes) -> dict:
    body, _, mac = (text or "").rpartition(".")
    want = base64.urlsafe_b64encode(hmac.new(key, body.encode(), hashlib.sha256).digest()).decode().rstrip("=")
    return _unb64(body) if body and hmac.compare_digest(mac, want) else {}


def _may_activate(signed_in_tid: str, sub: dict) -> bool:
    """Who may activate on the landing page, besides holding the purchase token (resolve [M1]): an account of the
    beneficiary's or the purchaser's organisation, or (n204) a personal Microsoft account, as Marketplace requires both
    account types [M11][M15]. A personal account's tid is always the consumer tenant [M3][M14], so it cannot be compared
    with the beneficiary's; the purchase token, which Microsoft sends only to the buyer, is what ties it to the purchase.
    A work account of a third organisation sees the details but cannot activate."""
    return signed_in_tid == MSA_TENANT or signed_in_tid in {_tenant_of(sub), _tenant_of(sub, "purchaser")} - {""}


def _s256(verifier: str) -> str:
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")


class SignIn:
    """The buyer's sign-in on the landing page: OpenID Connect authorization code flow with PKCE and a nonce.

    n204, with the separate sign-in app (SignInConfig, `tenant="common"`): /common, scopes `openid profile email`, so a
    work or school account of any organisation and a personal Microsoft account can both sign in [M11][M12][M13].
    Without it (`tenant="organizations"`): the site's multitenant app (ENTRA_CLIENT_ID), /organizations, `openid
    profile`, as before n204. No Microsoft Graph call either way.

    The ID token is validated as Microsoft documents [M6][M7][M14]: signature (the /common key set, which holds the
    consumer tenant's keys too), audience = this app, issuer `https://login.microsoftonline.com/<tid>/v2.0` of the
    token's own tenant (an organisation's, or 9188040d-6c67-4c5b-b112-36a304b66dad for a personal account), the nonce of
    this sign-in. Only `tid` is used, and only to tell a personal account from a work account and to show the warning
    for a third organisation; the beneficiary tenant always comes from resolve [M1], never from the sign-in."""

    def __init__(self, entra_cfg, http=None, jwks_client=None, tenant: str = "organizations", scope: str = SIGNIN_SCOPE_SITE) -> None:
        self.cfg, self.http = entra_cfg, http or _http
        self._jwks = jwks_client
        self.tenant, self.scope = tenant, scope

    @classmethod
    def for_landing(cls, entra_cfg, signin_cfg: "SignInConfig | None" = None, **kw) -> "SignIn | None":
        """The separate app through /common when it is configured, else the site's app through /organizations."""
        if signin_cfg is not None:
            return cls(signin_cfg, tenant="common", scope=SIGNIN_SCOPE_COMMON, **kw)
        return cls(entra_cfg, **kw) if entra_cfg is not None else None

    @property
    def personal_accounts(self) -> bool:
        return self.tenant == "common"

    def redirect_uri(self, origin: str) -> str:
        return f"{origin}{CALLBACK_PATH}"

    def authorize_url(self, origin: str, state: str, verifier: str, nonce: str) -> str:
        return f"{AUTHORITY}/{self.tenant}/oauth2/v2.0/authorize?" + urlencode({
            "client_id": self.cfg.client_id, "response_type": "code", "redirect_uri": self.redirect_uri(origin),
            "response_mode": "query", "scope": self.scope, "state": state, "nonce": nonce,
            "code_challenge": _s256(verifier), "code_challenge_method": "S256", "prompt": "select_account"})

    def redeem(self, origin: str, code: str, verifier: str, nonce: str) -> dict:
        r = self.http("POST", f"{AUTHORITY}/{self.tenant}/oauth2/v2.0/token", timeout=10, data={
            "grant_type": "authorization_code", "client_id": self.cfg.client_id, "client_secret": self.cfg.secret(),
            "code": code, "redirect_uri": self.redirect_uri(origin), "code_verifier": verifier, "scope": self.scope})
        body = _json(r)
        if r.status_code != 200 or not body.get("id_token"):
            raise MarketplaceError(f"Microsoft Entra did not complete the sign-in ({str(body.get('error') or r.status_code)[:60]})")
        return self.validate_id_token(body["id_token"], nonce)

    def validate_id_token(self, token: str, nonce: str) -> dict:
        import jwt
        jwks = self._jwks or jwt.PyJWKClient(f"{AUTHORITY}/common/discovery/v2.0/keys", cache_keys=True, lifespan=3600)
        self._jwks = jwks
        try:
            claims = jwt.decode(token, jwks.get_signing_key_from_jwt(token).key, algorithms=["RS256"],
                                audience=self.cfg.client_id, options={"require": ["exp", "iss", "aud", "tid", "nonce"]})
        except Exception as e:  # noqa: BLE001
            raise MarketplaceError(f"the ID token is not accepted ({type(e).__name__})") from None
        tid = str(claims.get("tid", "")).lower()
        if not GUID.match(tid) or str(claims.get("iss", "")).lower() != f"{AUTHORITY}/{tid}/v2.0":
            raise MarketplaceError("the ID token's issuer does not match its tenant")
        if tid == MSA_TENANT and not self.personal_accounts:     # the site's app is work and school accounts only
            raise MarketplaceError("a personal Microsoft account is not accepted by this sign-in")
        if not hmac.compare_digest(str(claims.get("nonce", "")), nonce):
            raise MarketplaceError("the ID token belongs to another sign-in")
        return claims


def _page(title: str, body: str, status: int = 200, cookies=(), delete=(), script: bool = False):
    """A plain page in the site's look (site.css, the oauth pages' layout), nothing from elsewhere. No scripts, except
    (OB1) the guide's copy buttons: /static/guide.js from this site, never an inline script."""
    from starlette.responses import HTMLResponse
    product = html.escape(os.environ.get("PRODUCT_NAME", "").strip() or "Krusgraph")
    js = '<script src="/static/guide.js" defer></script>' if script else ""
    doc = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow"><title>{html.escape(title)} — {product}</title>
<link rel="stylesheet" href="/static/site.css"><link rel="stylesheet" href="/static/oauth.css">{js}</head>
<body class="oauth"><main class="wrap">{body}</main></body></html>"""
    resp = HTMLResponse(doc, status_code=status, headers={
        "Cache-Control": "no-store", "Pragma": "no-cache", "X-Frame-Options": "DENY", "X-Robots-Tag": "noindex",
        "Content-Security-Policy": ("default-src 'none'; " + ("script-src 'self'; " if script else "")
                                    + "style-src 'self'; font-src 'self'; img-src 'self' data:; "
                                    "form-action 'self'; frame-ancestors 'none'; base-uri 'none'"),
        # same-origin: the activation form's POST must carry the real Origin, which activate() checks
        "Referrer-Policy": "same-origin", "X-Content-Type-Options": "nosniff"})
    for name, value, age in cookies:
        resp.set_cookie(name, value, max_age=age, path="/", secure=True, httponly=True, samesite="lax")
    for name in delete:
        resp.delete_cookie(name, path="/", secure=True, httponly=True, samesite="lax")
    return resp


# ------------------------------------------------------------------ OB1: the getting-started guide ------------------
#
# The founder's request of 9 December 2026: from the purchase to the first real use with as few steps and as little
# thinking as possible. One screen, three steps, one primary button each. The wording comes from the site's own pages:
# the roles that may grant admin consent (docs/SCOPES.md, Grant admin consent; tenant_settings.steps()), "+ New item,
# then Krusgraph" (DOCS.md, Your first Krusgraph item), the connect address and /choose (pages._vars, registration),
# "Start Krusgraph" and the sample phrase (start_guide.py). No time, speed or cost claims; the app sends nothing.

CONSENT_ROLES = ("a Global Administrator, Privileged Role Administrator, Cloud Application Administrator or Application "
                 "Administrator")
FABRIC_TUTORIAL = "/docs/tutorials/first-item"
FABRIC_ADMIN_TUTORIAL = "/docs/tutorials/turn-on-krusgraph"
SAMPLE_CHECK = "/check?example=sample"


def consent_url(client_id: str, tenant: str, state: str = "") -> str:
    """The admin consent link for the site's Entra app in the beneficiary tenant (the same endpoint entra.admin_consent_url
    and /start use), with /consent/done as where Microsoft brings the administrator back and, OB1, a signed `state` so
    that return marks step 1 done for this tenant."""
    from .errors import site_origin
    q = {"client_id": client_id, "redirect_uri": site_origin() + CONSENT_RETURN_PATH}
    if state:
        q["state"] = state
    return f"{AUTHORITY}/{tenant}/adminconsent?" + urlencode(q)


def consent_state(tid: str, key: bytes) -> str:
    return CONSENT_STATE_PREFIX + _seal({"t": tid.lower()}, key)


def _ways() -> dict:
    """Where each way in leads, and the assistant's address: /mcp/connect while client registration is on (Claude,
    VS Code and the other clients that register), else Claude's custom connector at /mcp and /start's step 3."""
    from . import pages
    from .registration import effective
    v = pages._vars()
    if effective():
        out = {"fabric": FABRIC_TUTORIAL, "assistant": "/mcp/connect", "address": v["CONNECT_URL"], "registration": True}
    else:
        out = {"fabric": FABRIC_TUTORIAL, "assistant": "/start#step-3", "address": v["CLAUDE_URL"], "registration": False}
    if app_way_on():                                     # APMKT1: the third way, while KRUSGRAPH_APP_OPEN is on
        from .guided_app import PATH
        out["browser"] = PATH
    return out


def app_way_on() -> bool:
    """APMKT1: whether the guide offers /app as a way in: guided_app.open_to_all() (KRUSGRAPH_APP_OPEN, on unless set
    "off": APOPEN1), the same switch that opens /app's reading to every signed-in work account."""
    from .guided_app import open_to_all
    return open_to_all()


WAYS = ("fabric", "assistant", "browser")               # APMKT1: "browser" is offered only while app_way_on()


def _copy(field_id: str, value: str, label: str, button: str, primary: bool = False) -> str:
    """A read-only field to select, and a copy button that guide.js shows (hidden without scripts). Copying sends nothing."""
    e = html.escape
    kind = "primary" if primary else "secondary"
    return (f'<div class="guide-copy"><label for="{field_id}">{label}</label>'
            f'<div class="guide-copy-row"><input id="{field_id}" type="text" readonly value="{e(value)}">'
            f'<button type="button" class="btn {kind}" data-copy="{field_id}" hidden>{button}</button></div>'
            f'<span class="guide-copied" role="status" aria-live="polite"></span></div>')


def _done(row: dict, flag: str) -> str:
    when = str(row.get(flag + "_at") or "")[:10]
    return (f'<p class="guide-state done"><strong>Done</strong>' + (f" ({html.escape(when)})" if when else "") + ".</p>"
            if row.get(flag) else '<p class="guide-state">To do.</p>')


def guide_html(tid: str, row: dict | None, csrf: str, consent_client_id: str = "", state: str = "",
               welcome: str = WELCOME_PATH) -> str:
    """The three steps for one beneficiary tenant, with its progress from the row. `csrf` goes into the forms that mark
    a step done (POST /marketplace/guide). Nothing here holds a token or a secret; the tenant id is the organisation's.
    OT1: `welcome` is the list's own address, /marketplace/welcome after a purchase, /welcome without one."""
    from .start_guide import CLAUDE_PATH, SAMPLE_PHRASE, START_PHRASE
    e, row = html.escape, row or {}
    w = _ways()
    steps_page = TRIAL_ADMIN_STEPS_PATH if welcome == TRIAL_WELCOME_PATH else ADMIN_STEPS_PATH      # EN3
    hidden = f'<input type="hidden" name="csrf" value="{e(csrf)}">'
    if consent_client_id and row.get("consented"):        # done: no button left, the link stays for a new permission
        consent = (f'<p class="muted tiny">To approve again (after a new permission, for example): '
                   f'<a href="{e(consent_url(consent_client_id, tid, state))}">the admin consent link</a>.</p>')
    elif consent_client_id:
        link = consent_url(consent_client_id, tid, state)
        consent = f"""<div class="ctas"><a class="btn primary" href="{e(link)}">Approve as administrator</a></div>
{_copy("guide-consent-link", link, "Not an administrator? Send this link to your administrator:", "Copy the link")}
<p class="muted tiny">Copying sends nothing; you send the link yourself.</p>"""
    else:
        consent = '<div class="ctas"><a class="btn primary" href="/it">For your IT department</a></div>'
    tick = "" if row.get("consented") else f"""<form method="post" action="{GUIDE_PATH}" class="guide-tick">{hidden}
<input type="hidden" name="step" value="consented"><button type="submit" class="btn ghost">Already approved? Mark this step done</button></form>"""
    if w["registration"]:
        who = ("Tried with Claude and with GitHub Copilot in VS Code. Other assistants that add a remote MCP server and "
               "sign in with Microsoft use the same address; the connect page has the steps for each.")
    else:
        who = f"In Claude: <strong>{e(CLAUDE_PATH)}</strong>, with this address."
    way_form = lambda way, label, kind="primary": (                                                       # noqa: E731
        f'<form method="post" action="{GUIDE_PATH}" class="ctas">{hidden}<input type="hidden" name="step" '
        f'value="way_chosen"><input type="hidden" name="way" value="{way}"><button type="submit" class="btn {kind}">'
        f'{label}</button></form>')
    browser = "" if "browser" not in w else f"""
<div class="guide-card"><h4>In the browser</h4>
<p>Find the relationships in your data for free; create with a subscription or trial. Sign in at
<a href="{e(w["browser"])}">{e(w["browser"])}</a> with your Microsoft work account: Krusgraph leads you through the
workspace, the source, the schema and the check against your rows, then Decide and a dry run, with buttons, with your
own Fabric rights. Create runs only after you have seen the dry run and said yes.</p>
{way_form("browser", "Open Krusgraph in the browser", "secondary")}</div>"""
    return f"""<section class="guide" aria-labelledby="guide-title">
<h2 id="guide-title">Get started</h2>
<p>Three steps from here to a check on your own tables. You can come back to this list later at
<a href="{e(welcome)}">{e(welcome)}</a>; bookmark it, and sign in with your work account when you open it.</p>
<ol class="guide-steps">
<li id="step-1"><h3>Approve the app for your organisation</h3>
{_done(row, "consented")}
<p>Once for the whole organisation, an administrator of your Microsoft Entra tenant gives admin consent for Krusgraph:
{CONSENT_ROLES}. Skip this step if your organisation has approved Krusgraph before. The app asks for delegated
permissions only: every call runs as the signed-in person, with that person's own Fabric rights.
<a href="/it">The page for your IT department</a> lists each permission and how to revoke it.
<a href="{e(steps_page)}">Every administrator's steps</a> (Entra, Fabric, capacity and workspace) are on one page.</p>
{consent}{tick}</li>
<li id="step-2"><h3>Choose your way in</h3>
{_done(row, "way_chosen")}
<div class="guide-cards">
<div class="guide-card"><h4>With your AI assistant</h4>
<p>Add Krusgraph to your assistant and sign in with your Microsoft work account. {who}</p>
{_copy("guide-connect", w["address"], "The address to add:", "Copy the address")}
{way_form("assistant", "Connect your assistant")}
<p class="muted tiny">Not sure which way suits you? <a href="/choose">Which Krusgraph should I use?</a></p></div>
<div class="guide-card"><h4>In Microsoft Fabric</h4>
<p>Krusgraph for Fabric is in public preview and is published to an organisation's tenant on request. Once it is
published to yours, choose <strong>+ New item</strong>, then <strong>Krusgraph</strong>, in a workspace on a Fabric
capacity; until then, your administrator follows <a href="{FABRIC_ADMIN_TUTORIAL}">For administrators: turn on Krusgraph
for your organisation</a>.</p>
{way_form("fabric", "Add the Krusgraph item", "secondary")}</div>{browser}
</div></li>
<li id="step-3"><h3>Check your own tables</h3>
<p>In the Krusgraph item: choose a source, then <strong>Check</strong>. In your assistant: type
<code>{e(START_PHRASE)}</code>; it leads you through the workspace, the source, the map of keys and links, and the check
against your rows.</p>
{_copy("guide-start", START_PHRASE, "What to type in your assistant:", "Copy the words", primary=True)}
<p>Or try it on the sample data first: <a href="{e(SAMPLE_CHECK)}">the check on a synthetic shop</a> in your browser, or
type <code>{e(SAMPLE_PHRASE)}</code> in your assistant.</p>
<p>Reading, checks, drafts and dry runs never change anything in Fabric. Create runs only after you have seen the dry
run and said yes; nothing is deleted.</p></li>
</ol></section>"""


def _expired_page():
    # The wording Microsoft asks for when the token cannot be resolved [M1]
    return _page("Purchase not found", """<span class="kicker">Microsoft Marketplace</span>
<h1>We couldn't identify this purchase.</h1>
<p class="lede">Reopen this SaaS subscription in the Azure portal or in Microsoft 365 Admin Center and select
<strong>Configure Account</strong> or <strong>Manage Account</strong> again.</p>
<p class="muted">Nothing was charged or changed on this page.</p>""", 400, delete=[FLOW_COOKIE])


def _problem_page(text: str, status: int = 502):
    return _page("Marketplace", f"""<span class="kicker">Microsoft Marketplace</span>
<h1>This step did not finish.</h1><p class="lede">{html.escape(text)}</p>
<p>Open the subscription again from the Azure portal or Microsoft 365 Admin Center (<strong>Configure Account</strong>);
if it keeps happening, <a href="/support">get help</a>. Nothing was charged on this page.</p>""", status)


def _personal_note(beneficiary: str, consent_client_id: str) -> str:
    """n204: what a buyer signed in with a personal Microsoft account must know: Fabric needs a work account."""
    e = html.escape
    org = f"the organisation this subscription is for (tenant id <code>{e(beneficiary)}</code>)" if beneficiary else \
        "the organisation this subscription is for"
    consent = ""
    if beneficiary and consent_client_id:
        url = f"{AUTHORITY}/{beneficiary}/adminconsent?" + urlencode({"client_id": consent_client_id})
        consent = (f' An administrator of that organisation opens <a href="{e(url)}">admin consent for Krusgraph in '
                   'Microsoft Entra</a> once.')
    return (f'<p id="personal-account"><strong>You signed in with a personal Microsoft account.</strong> '
            f'That is enough to see and activate this subscription. Using Krusgraph with Microsoft Fabric needs a work '
            f'account in {org}, and an administrator\'s one-time admin consent for the Krusgraph app.{consent} '
            f'<a href="/it">The page for your IT department</a> lists each permission.</p>')


def _subscription_page(sub: dict, signed_in_tid: str, csrf: str, activated: bool = False, consent_client_id: str = "",
                       guide: str = "", cookies=()):
    """The purchase's details and the one action that fits its status. OB1: once the subscription is Subscribed (just
    activated, or already), `guide` is the getting-started list for the beneficiary tenant (empty for an account of a
    third organisation, which sees the details only)."""
    e = html.escape
    f = subscription_fields(sub)
    beneficiary = _tenant_of(sub)
    status = f["status"] or "unknown"
    quantity = f["quantity"] if f["quantity"] is not None else "not applicable (flat rate)"
    rows = "".join(f"<li><strong>{k}</strong>: {v}</li>" for k, v in (
        ("Offer", f"<code>{e(f['offer'])}</code>"), ("Plan", f"<code>{e(f['plan'])}</code>"),
        ("Quantity", e(str(quantity))), ("Status", e(status) + (" (free trial)" if f["free_trial"] else "")),
        ("For the organisation (tenant id)", f"<code>{e(beneficiary or 'not named')}</code>"),
        ("Subscription", e(str(sub.get("name") or "")) or "<span class=\"muted\">no name</span>")))
    from .app_subscribe import back_link_html                      # APBUY1: back to the dry run in /app
    back = back_link_html() if _may_activate(signed_in_tid, sub) and signed_in_tid != MSA_TENANT else ""
    if activated:
        lede = "Activated. Your organisation can now create items in Fabric with Krusgraph."
        action = back + guide
    elif status == "PendingFulfillmentStart":
        lede = "Check the details, then activate. Microsoft starts billing when the subscription is activated."
        action = f"""<form method="post" action="{ACTIVATE_PATH}" class="ctas">
<input type="hidden" name="csrf" value="{e(csrf)}">
<button type="submit" class="btn primary">Activate the subscription</button></form>
<p class="muted">Activating is the only thing this button does; nothing is created in Fabric.</p>"""
    elif status == "Subscribed":
        lede = "This subscription is active; there is nothing to activate."
        action = back + guide
    else:
        lede = f"This subscription is {e(status)}; it cannot be activated from here."
        action = """<p>Manage it in the Azure portal or Microsoft 365 Admin Center. <a href="/support">Get help</a>.</p>"""
    other = ("" if _may_activate(signed_in_tid, sub) else
             '<p class="warn">You signed in with an account from another organisation than the one this subscription '
             'is for. Sign in with an account of that organisation to activate it.</p>')
    if signed_in_tid == MSA_TENANT:
        other = _personal_note(beneficiary, consent_client_id)
    if not _may_activate(signed_in_tid, sub) and status == "PendingFulfillmentStart" and not activated:
        action = ""
    if signed_in_tid == MSA_TENANT and guide:
        other = _personal_note(beneficiary, "")          # step 1 of the guide carries the consent link
    return _page("Your subscription", f"""<span class="kicker">Microsoft Marketplace</span>
<h1>Your Krusgraph subscription</h1><p class="lede">{lede}</p>
<ul>{rows}</ul>
{other}{action}
<p class="muted tiny">Billing, invoices and payment are handled by Microsoft; this page never asks for
payment details. Krusgraph keeps the tenant id, the subscription's state and which steps of the list are done, nothing
about who did them.</p>""", cookies=cookies, script=bool(guide) and action == back + guide)


class _HideQuery(logging.Filter):
    """n204: uvicorn's access line carries the path with its query: on /marketplace/ that is the purchase token
    (landing) or the authorization code (callback). The line keeps the path and drops the query."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) >= 3 and isinstance(args[2], str) and args[2].startswith("/marketplace/") \
                and "?" in args[2]:
            record.args = (*args[:2], args[2].split("?", 1)[0] + "?…", *args[3:])
        return True


def hide_query_in_access_log() -> None:
    access = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, _HideQuery) for f in access.filters):
        access.addFilter(_HideQuery())


# OB1: set by routes(); /consent/done (server.py) calls consent_return() to mark step 1 of the guide
_consent_hook = None


def consent_granted(params) -> bool:
    """CF1: Microsoft's answer is a grant only with admin_consent=True and no error: its documented error answer carries
    admin_consent=True as well (Microsoft Learn, "Admin consent on the Microsoft identity platform", the error response)."""
    return (str(params.get("admin_consent", "") or "").strip().lower() == "true"
            and not str(params.get("error", "") or "").strip() and not str(params.get("error_description", "") or "").strip())


def consent_return(params, cookies=None) -> dict:
    """Microsoft brought an administrator back from admin consent to /consent/done. `list` is the address of the
    tenant's getting-started list when the consent came from that list (OB1's /marketplace/welcome, or OT1's /welcome),
    else ""; `marked` says whether step 1 is now marked done for it.

    CF1: the list is known from the signed `state` the guide put in the consent link (it names the tenant in the link's
    path, where Entra granted the consent), or, when Microsoft brings no usable state back, from this browser's signed
    guide cookie. When Microsoft names a `tenant`, it must be that tenant (compared without case). The step is marked only
    when Microsoft answered a grant (consent_granted). When nothing is marked, one log line names the reason as a code,
    never a tenant id. Blocking (the store); call it in a thread. Never raises."""
    hook = _consent_hook
    if hook is None:
        return {"list": "", "marked": False}
    try:
        out = hook(params, cookies or {})
        return {"list": str(out.get("list") or ""), "marked": bool(out.get("marked"))}
    except Exception as e:  # noqa: BLE001 — the consent page must render whatever the store does
        log.warning("marketplace guide: marking the consent failed (%s)", type(e).__name__)
        return {"list": "", "marked": False}


def consent_returned(params, cookies=None) -> str:
    """OB1's answer: the list's address when step 1 was marked done, else ""."""
    out = consent_return(params, cookies)
    return out["list"] if out["marked"] else ""


def _welcome_page(body: str, status: int = 200, cookies=(), delete=(), script: bool = False):
    return _page("Get started", f"""<span class="kicker">Microsoft Marketplace</span>
<h1>Get started with Krusgraph</h1>{body}""", status, cookies=cookies, delete=delete, script=script)


# ------------------------------------------------------------------ OT1: the guide without a purchase ---------------

def _trial_page(body: str, status: int = 200, cookies=(), delete=(), script: bool = False):
    return _page("Get started", f"""<span class="kicker">Get started</span>
<h1>Get started with Krusgraph</h1>{body}""", status, cookies=cookies, delete=delete, script=script)


def trial_line(tid: str, store) -> str:
    """OT1: one quiet line on the organisation's trial when the trial is switched on (billing.py, KRUSGRAPH_TRIAL=1),
    read from its row and never written: opening the list starts no trial. Empty with the switch off, for an exempt
    tenant, or when the row cannot be read."""
    from . import billing
    if not billing.enabled() or billing.exempt(tid):
        return ""
    try:
        row = billing.Trials(store).row(tid, cached=False)
    except Exception as e:  # noqa: BLE001 — the list renders whatever the store does
        log.warning("welcome: reading the trial failed (%s)", type(e).__name__)
        return ""
    ends = str((row or {}).get("trial_ends") or "")
    if not ends:
        more = ", or with its first Create in the browser" if app_way_on() else ""       # APMKT1: reading in /app starts none
        return (f'<p class="muted">Your organisation\'s trial starts with its first sign-in in your assistant or in the '
                f'Krusgraph item{more}.</p>')
    try:
        running, when = time.time() < billing._parse(ends), billing.date_words(ends)
    except ValueError:
        return ""
    if running:
        return f'<p class="muted">Your organisation\'s trial runs until {html.escape(when)}.</p>'
    return (f'<p class="muted">Your organisation\'s trial ended on {html.escape(when)}. Reading, checks, drafts and dry runs '
            f'still work; creating in Fabric needs a subscription.</p>')


def buy_pointer() -> str:
    """OT1: the quiet way to buy, under the list: the offer's page (pages.marketplace_url()). No prices; Microsoft
    Marketplace shows them."""
    from .pages import marketplace_url
    return (f'<p class="muted tiny guide-buy">When your organisation wants a subscription: '
            f'<a href="{html.escape(marketplace_url())}">Buy through Microsoft Marketplace</a>. Microsoft handles billing.</p>')


def routes(entra_cfg, fulfilment: Fulfilment | None = None, validator: WebhookValidator | None = None,
           subs: Subscriptions | None = None, signin: SignIn | None = None, run_later=None) -> list:
    """The routes: landing, callback, activate and webhook, (OB1) the getting-started guide's welcome and guide, and
    (OT1) /welcome, the same guide without a purchase.
    Built only when KRUSGRAPH_MARKETPLACE=1 (server.build_app); every dependency can be a double."""
    global _consent_hook
    from starlette.concurrency import run_in_threadpool
    from starlette.responses import JSONResponse, RedirectResponse
    from starlette.routing import Route
    hide_query_in_access_log()
    cfg = Config.from_env() if fulfilment is None or validator is None else None
    fulfilment = fulfilment or Fulfilment(cfg)
    validator = validator or WebhookValidator(cfg)
    signin = signin or SignIn.for_landing(entra_cfg, SignInConfig.from_env())   # n204: /common when configured
    get_subs = (lambda: subs) if subs is not None else store
    consent_client_id = getattr(entra_cfg, "client_id", "") or ""    # the site's app: admin consent, after activation

    def cookie_key() -> bytes:
        return hmac.new(fulfilment.cfg.secret().encode(), b"krusgraph marketplace landing cookies", hashlib.sha256).digest()

    def origin_of(request) -> str:
        from .errors import site_origin
        return site_origin()

    def guide_cookie(tid: str) -> tuple[str, tuple]:
        """A fresh CSRF value and the signed cookie that lets this browser see and tick the tenant's guide."""
        csrf = secrets.token_urlsafe(24)
        return csrf, ((GUIDE_COOKIE, _seal({"tid": tid.lower(), "csrf": csrf, "at": int(time.time())}, cookie_key()),
                       GUIDE_TTL),)

    def guide_for(tid: str, row: dict | None, csrf: str, welcome: str = WELCOME_PATH) -> str:
        return guide_html(tid, row, csrf, consent_client_id, consent_state(tid, cookie_key()), welcome)

    def guide_session(request) -> dict:
        return guide_cookie_session(request.cookies)

    def guide_cookie_session(cookies) -> dict:
        sess = _unseal((cookies or {}).get(GUIDE_COOKIE, ""), cookie_key())
        if not sess or time.time() - int(sess.get("at") or 0) > GUIDE_TTL or not GUID.match(str(sess.get("tid", ""))):
            return {}
        return sess

    def consent_hook(params, cookies) -> dict:
        """CF1: see consent_return(). The reason codes in the log: no_state (neither a state of the guide nor a guide
        cookie), state_invalid (a state of the guide that does not verify), cookie_other_tenant (no usable state, and
        Microsoft names another tenant than the cookie's), tenant_differs (Microsoft names another tenant than the
        state's), not_granted, store_failed. A tenant Microsoft does not name at all is no reason to refuse."""
        def skip(reason: str, listed: str = "") -> dict:
            log.info("marketplace guide: admin consent returned, step 1 not marked (%s)", reason)
            return {"list": listed, "marked": False}
        state = str(params.get("state", "") or "").strip()
        named = str(params.get("tenant", "") or "").strip().lower()
        tid, reason, source = "", "no_state", "state"
        if state.startswith(CONSENT_STATE_PREFIX):
            tid = str(_unseal(state[len(CONSENT_STATE_PREFIX):], cookie_key()).get("t", "")).lower()
            if not GUID.match(tid):
                tid, reason = "", "state_invalid"
        if not tid:
            sess_tid = str(guide_cookie_session(cookies).get("tid", "")).lower()
            if sess_tid and named and named != sess_tid:
                return skip("cookie_other_tenant")
            tid, source = sess_tid, "cookie"
        if not tid:
            return skip(reason)
        if not consent_granted(params):
            return skip("not_granted", TRIAL_WELCOME_PATH)
        if named and named != tid:
            return skip("tenant_differs")
        try:
            subscribed = get_subs().mark_progress(tid, "consented")      # OT1: the guide row when there is no purchase
        except Exception as e:  # noqa: BLE001 — the page still renders; the list keeps its own "Mark this step done"
            log.warning("marketplace guide: marking the consent failed (%s)", type(e).__name__)
            return skip("store_failed", TRIAL_WELCOME_PATH)     # /welcome sends a subscribed tenant on to its list
        log.info("marketplace guide: admin consent returned, step 1 marked (%s)", source)
        return {"list": WELCOME_PATH if subscribed else TRIAL_WELCOME_PATH, "marked": True}
    _consent_hook = consent_hook

    async def landing(request):
        token = request.query_params.get("token", "")
        if not token or len(token) > 4096:
            return _page("Marketplace", """<span class="kicker">Microsoft Marketplace</span>
<h1>Nothing to show yet.</h1><p class="lede">This is where Microsoft Marketplace sends you after buying Krusgraph.
Opened directly, there is no purchase to show.</p><div class="ctas"><a class="btn primary" href="/start">The set-up guide</a></div>""")
        if signin is None:
            return _problem_page("Sign-in with Microsoft is not configured on this server.", 503)
        state, verifier, nonce = secrets.token_urlsafe(32), secrets.token_urlsafe(64), secrets.token_urlsafe(32)
        flow = _seal({"s": state, "v": verifier, "n": nonce, "t": token, "at": int(time.time())}, cookie_key())
        url = signin.authorize_url(origin_of(request), state, verifier, nonce)
        resp = RedirectResponse(url, status_code=302, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
        resp.set_cookie(FLOW_COOKIE, flow, max_age=FLOW_TTL, path="/", secure=True, httponly=True, samesite="lax")
        return resp

    async def callback(request):
        q = request.query_params
        flow = _unseal(request.cookies.get(FLOW_COOKIE, ""), cookie_key())
        if not flow or time.time() - int(flow.get("at") or 0) > FLOW_TTL or not hmac.compare_digest(
                str(flow.get("s", "")), q.get("state", "")):
            return _page("Sign-in", """<span class="kicker">Microsoft Marketplace</span><h1>This sign-in has expired.</h1>
<p class="lede">Open the subscription again from the Azure portal or Microsoft 365 Admin Center
(<strong>Configure Account</strong>).</p>""", 400, delete=[FLOW_COOKIE])
        if q.get("error"):
            return _problem_page(f"Microsoft Entra answered {q['error'][:60]}.", 400)
        if flow.get("w"):                              # OB1: the sign-in of /marketplace/welcome, no purchase token
            try:
                claims = await run_in_threadpool(signin.redeem, origin_of(request), q.get("code", ""), flow["v"], flow["n"])
            except MarketplaceError as e:
                log.warning("marketplace welcome: %s", e)
                return _problem_page(str(e))
            tid = str(claims.get("tid", "")).lower()
            to = {2: TRIAL_WELCOME_PATH, 3: ADMIN_STEPS_PATH, 4: TRIAL_ADMIN_STEPS_PATH}.get(flow.get("w"), WELCOME_PATH)
            if (tid == MSA_TENANT or not GUID.match(tid)) and to in (ADMIN_STEPS_PATH, TRIAL_ADMIN_STEPS_PATH):
                return _trial_page(f"""<p class="lede">You signed in with a personal Microsoft account.</p>
<p>The steps left for an organisation need a work or school account of that organisation. Every step is listed without
signing in.</p>
<div class="ctas"><a class="btn primary" href="{to}">Every administrator's steps</a></div>""", delete=[FLOW_COOKIE])
            if (tid == MSA_TENANT or not GUID.match(tid)) and to == TRIAL_WELCOME_PATH:
                return _trial_page(f"""<p class="lede">You signed in with a personal Microsoft account.</p>
<p>This list belongs to your organisation: Krusgraph works with the Microsoft Fabric of a work or school account.</p>
<div class="ctas"><a class="btn primary" href="{TRIAL_WELCOME_PATH}">Sign in with a work account</a></div>
<p>Or try it on the sample data first: <a href="{SAMPLE_CHECK}">the check on a synthetic shop</a> in your browser, with no
account.</p>""", delete=[FLOW_COOKIE])
            if tid == MSA_TENANT or not GUID.match(tid):
                return _welcome_page(f"""<p class="lede">You signed in with a personal Microsoft account.</p>
<p>This list belongs to your organisation, so it needs a work account of the organisation the subscription is for. Right
after the purchase, the page Microsoft opens (<strong>Configure Account</strong>) shows the same list.</p>
<div class="ctas"><a class="btn primary" href="{WELCOME_PATH}">Sign in with a work account</a></div>""", delete=[FLOW_COOKIE])
            _, cookies = guide_cookie(tid)
            resp = RedirectResponse(to, status_code=303, headers={"Cache-Control": "no-store"})
            for name, value, age in cookies:
                resp.set_cookie(name, value, max_age=age, path="/", secure=True, httponly=True, samesite="lax")
            resp.delete_cookie(FLOW_COOKIE, path="/", secure=True, httponly=True, samesite="lax")
            log.info("marketplace welcome: signed in (%s account)", "work")
            return resp
        try:
            claims = await run_in_threadpool(signin.redeem, origin_of(request), q.get("code", ""), flow["v"], flow["n"])
            sub = await run_in_threadpool(fulfilment.resolve, flow["t"])
        except MarketplaceError as e:
            if str(e) == "expired":
                return _expired_page()
            log.warning("marketplace landing: %s", e)
            return _problem_page(str(e))
        detail = sub.get("subscription") if isinstance(sub.get("subscription"), dict) else {}
        detail = {**detail, "id": sub.get("id") or detail.get("id"), "offerId": sub.get("offerId") or detail.get("offerId"),
                  "planId": sub.get("planId") or detail.get("planId"),
                  "name": sub.get("subscriptionName") or detail.get("name"),
                  "quantity": sub.get("quantity") if sub.get("quantity") not in (None, "") else detail.get("quantity")}
        sid, tid = str(detail.get("id") or "").lower(), _tenant_of(detail)
        if not GUID.match(sid):
            return _problem_page("The fulfilment API answered without a subscription id.")
        try:
            if tid:
                await run_in_threadpool(get_subs().record, tid, sid, subscription_fields(detail))
        except MarketplaceError as e:
            log.warning("marketplace landing: recording %s failed: %s", sid, e)
        csrf = secrets.token_urlsafe(24)
        signed = str(claims.get("tid", "")).lower()
        guide, cookies = "", ()
        if tid and _may_activate(signed, detail) and str(detail.get("saasSubscriptionStatus") or "").strip() == "Subscribed":
            gcsrf, cookies = guide_cookie(tid)          # OB1: already Subscribed (auto activation): the guide at once
            guide = guide_for(tid, await row_of(tid), gcsrf)
        resp = _subscription_page(detail, signed, csrf, consent_client_id=consent_client_id, guide=guide, cookies=cookies)
        resp.set_cookie(SESSION_COOKIE, _seal({"sub": sid, "csrf": csrf, "tid": signed, "at": int(time.time())}, cookie_key()),
                        max_age=FLOW_TTL, path="/", secure=True, httponly=True, samesite="lax")
        resp.delete_cookie(FLOW_COOKIE, path="/", secure=True, httponly=True, samesite="lax")
        log.info("marketplace landing: subscription %s shown (%s, %s account)", sid,
                 str(detail.get("saasSubscriptionStatus") or "").strip(), "personal" if signed == MSA_TENANT else "work")
        return resp

    async def activate(request):
        sess = _unseal(request.cookies.get(SESSION_COOKIE, ""), cookie_key())
        form = await request.form()
        own = origin_of(request)
        if request.headers.get("origin") not in (None, own) or not sess or time.time() - int(sess.get("at") or 0) > FLOW_TTL \
                or not hmac.compare_digest(str(sess.get("csrf", "")), str(form.get("csrf", ""))):
            return _problem_page("This page has expired. Open the subscription again from Microsoft (Configure Account).", 400)
        sid = str(sess.get("sub", ""))
        try:
            sub = await run_in_threadpool(fulfilment.subscription, sid)
            tid = _tenant_of(sub)
            if not _may_activate(str(sess.get("tid", "")), sub):
                return _subscription_page(sub, str(sess.get("tid", "")), "", consent_client_id=consent_client_id)
            status = str(sub.get("saasSubscriptionStatus") or "").strip()
            if status == "PendingFulfillmentStart":
                await run_in_threadpool(fulfilment.activate, sid)
                sub = {**sub, "saasSubscriptionStatus": "Subscribed"}
            elif status != "Subscribed":
                return _subscription_page(sub, str(sess.get("tid", "")), "", consent_client_id=consent_client_id)
            if tid:
                await run_in_threadpool(get_subs().record, tid, sid, subscription_fields(sub))
        except MarketplaceError as e:
            log.warning("marketplace activate %s: %s", sid, e)
            return _problem_page(f"Microsoft did not activate the subscription: {e}.")
        log.info("marketplace activate: %s activated", sid)
        guide, cookies = "", ()
        if tid:                                         # OB1: the guide right after activation
            gcsrf, cookies = guide_cookie(tid)
            guide = guide_for(tid, await row_of(tid), gcsrf)
        resp = _subscription_page(sub, str(sess.get("tid", "")), "", activated=True, consent_client_id=consent_client_id,
                                  guide=guide, cookies=cookies)
        resp.delete_cookie(SESSION_COOKIE, path="/", secure=True, httponly=True, samesite="lax")
        return resp

    async def row_of(tid: str) -> dict | None:
        try:
            return await run_in_threadpool(lambda: get_subs().tenant(tid, cached=False))
        except MarketplaceError as e:
            log.warning("marketplace guide: reading the progress failed: %s", e)
            return None

    def sign_in_for(request, which: int):
        """The sign-in of a list (the same app and PKCE flow as the landing page, without a purchase token): `which` 1
        comes back to /marketplace/welcome (OB1), 2 to /welcome (OT1), 3 and 4 to the administrators' steps (EN3)."""
        if signin is None:
            return _problem_page("Sign-in with Microsoft is not configured on this server.", 503)
        state, verifier, nonce = secrets.token_urlsafe(32), secrets.token_urlsafe(64), secrets.token_urlsafe(32)
        flow = _seal({"s": state, "v": verifier, "n": nonce, "w": which, "at": int(time.time())}, cookie_key())
        resp = RedirectResponse(signin.authorize_url(origin_of(request), state, verifier, nonce), status_code=302,
                                headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
        resp.set_cookie(FLOW_COOKIE, flow, max_age=FLOW_TTL, path="/", secure=True, httponly=True, samesite="lax")
        return resp

    async def welcome(request):
        """OB1: the guide at a stable address. With this browser's guide cookie the tenant's list; otherwise a sign-in
        (the same app and PKCE flow as the landing page, without a purchase token), and the tenant from the ID token."""
        sess = guide_session(request)
        if not sess:
            return sign_in_for(request, 1)
        tid = str(sess["tid"])
        try:
            row = await run_in_threadpool(lambda: get_subs().tenant(tid, cached=False))
        except MarketplaceError as e:
            log.warning("marketplace welcome: %s", e)
            return _problem_page("The list could not be read just now. Reload the page in a moment.", 503)
        e = html.escape
        if not row or not _subs_of(row):
            return _welcome_page(f"""<p class="lede">We found no Krusgraph subscription for your organisation (tenant id
<code>{e(tid)}</code>).</p><p>If it was bought in Microsoft Marketplace for another organisation, sign in with a work
account of that one. To try Krusgraph without a subscription, the same getting-started list is at
<a href="{TRIAL_WELCOME_PATH}">{TRIAL_WELCOME_PATH}</a>.</p>
<div class="ctas"><a class="btn primary" href="{TRIAL_WELCOME_PATH}">The getting-started list</a><a class="btn ghost" href="/start">The set-up guide</a></div>""")
        status = str(row.get("status") or "")
        if status not in ACTIVE:
            return _welcome_page(f"""<p class="lede">Your organisation's Krusgraph subscription is {e(status or 'not active')}.</p>
<p>Activate or manage it in the Azure portal or Microsoft 365 Admin Center (<strong>Configure Account</strong>);
<a href="/support">get help</a> if something looks wrong.</p>""")
        return _welcome_page(f"""<p class="lede">Your organisation's subscription is active (tenant id <code>{e(tid)}</code>).</p>
{guide_for(tid, row, str(sess.get("csrf", "")))}
<p class="muted tiny">Krusgraph keeps which steps of this list are done for your organisation and when, nothing about
who did them.</p>""", script=True)

    async def trial_welcome(request):
        """OT1: the same three steps for a work account without a purchase. With this browser's guide cookie the
        tenant's list; otherwise the sign-in. A tenant with an active subscription goes to /marketplace/welcome. Opening
        the list writes nothing; the progress is read from the marketplace row when there is one, else the guide row."""
        sess = guide_session(request)
        if not sess:
            return sign_in_for(request, 2)
        tid = str(sess["tid"])
        try:
            row, subscribed = await run_in_threadpool(lambda: get_subs().progress(tid))
        except MarketplaceError as e:
            log.warning("welcome: %s", e)
            return _problem_page("The list could not be read just now. Reload the page in a moment.", 503)
        if subscribed:
            return RedirectResponse(WELCOME_PATH, status_code=303, headers={"Cache-Control": "no-store"})
        trial = await run_in_threadpool(trial_line, tid, get_subs().store)
        e = html.escape
        return _trial_page(f"""<p class="lede">For your organisation (tenant id <code>{e(tid)}</code>). No purchase is needed for
this list.</p>
{trial}{guide_for(tid, row, str(sess.get("csrf", "")), TRIAL_WELCOME_PATH)}
{buy_pointer()}
<p class="muted tiny">Krusgraph keeps which steps of this list are done for your organisation and when, nothing about
who did them, and nothing until a step is marked.</p>""", script=True)

    def admin_state(tid: str) -> dict:
        """EN3: what the service already keeps for the tenant, read only: the guide's progress (the marketplace row, or
        the guide row) and the activity days of the marketplace and trial rows (activity.merged_days)."""
        from . import activity, billing
        row, _ = get_subs().progress(tid)
        trial = None
        try:
            trial = billing.Trials(get_subs().store).row(tid, cached=False)
        except Exception as ex:  # noqa: BLE001 — the page renders whatever the store does
            log.warning("admin steps: reading the trial row failed (%s)", type(ex).__name__)
        row = row or {}
        return {**{k: row.get(k) for k in GUIDE_KEYS + PUBLISH_KEYS if row.get(k)},
                **activity.merged_days(row, trial or {})}

    def admin_steps_page(purchase: bool):
        async def page(request):
            """EN3: each administrator's steps. Anonymous: every step. With this browser's guide cookie: only what
            is left for its tenant, judged from what the service already keeps; opening the page writes nothing.
            `?signin=1` starts the list's sign-in and comes back here."""
            from . import admin_steps as ast
            here = ADMIN_STEPS_PATH if purchase else TRIAL_ADMIN_STEPS_PATH
            sess = guide_session(request)
            if not sess and request.query_params.get("signin") == "1":
                return sign_in_for(request, 3 if purchase else 4)
            tid, state = (str(sess["tid"]) if sess else ""), None
            if tid:
                try:
                    state = await run_in_threadpool(admin_state, tid)
                except MarketplaceError as ex:
                    log.warning("admin steps: %s", ex)
                    tid = ""                                  # the full list rather than a wrong "left"
            all_steps = ast.steps(consent_client_id, tid, consent_state(tid, cookie_key()) if tid else "",
                                  origin_of(request))
            back = WELCOME_PATH if purchase else TRIAL_WELCOME_PATH
            body = ast.page_body(all_steps, state, bool(tid), back, here + "?signin=1")
            who = (f'<p>For your organisation (tenant id <code>{html.escape(tid)}</code>).</p>' if tid else "")
            kicker = "Microsoft Marketplace" if purchase else "Get started"
            return _page("Administrator steps", f"""<span class="kicker">{kicker}</span>
<h1>Administrator steps for Krusgraph</h1>{who}{body}""", script=True)
        return page

    async def guide_step(request):
        """OB1: mark a step of the guide done for the tenant of this browser's guide cookie (CSRF and Origin checked),
        then go back to the list, or for a way in, on to where that way starts (both on this site)."""
        sess = guide_session(request)
        form = await request.form()
        if request.headers.get("origin") not in (None, origin_of(request)) or not sess or not hmac.compare_digest(
                str(sess.get("csrf", "")), str(form.get("csrf", ""))):
            return _problem_page("This page has expired. Open the list again at " + WELCOME_PATH + " or "
                                 + TRIAL_WELCOME_PATH + ".", 400)
        step, way = str(form.get("step", "")), str(form.get("way", ""))
        ways = _ways()
        if step not in GUIDE_FLAGS or (step == "way_chosen" and (way not in WAYS or way not in ways)):
            return _problem_page("This step is not on the list.", 400)
        subscribed = None
        try:          # OT1: the marketplace row when there is one (OB1), else the tenant's guide row
            subscribed = await run_in_threadpool(lambda: get_subs().mark_progress(str(sess["tid"]), step))
            log.info("marketplace guide: %s marked", step)
        except MarketplaceError as e:
            log.warning("marketplace guide: marking %s failed: %s", step, e)
        if step == "consented":
            target = (TRIAL_WELCOME_PATH if subscribed is False else WELCOME_PATH) + "#step-1"
        else:
            target = ways[way]
        return RedirectResponse(target, status_code=303, headers={"Cache-Control": "no-store"})

    async def webhook(request):
        a = request.headers.get("authorization", "")
        token = a[7:].strip() if a.lower().startswith("bearer ") else ""
        if not token:
            return JSONResponse({"error": "a bearer token is required"}, status_code=401,
                                headers={"WWW-Authenticate": 'Bearer error="invalid_request"'})
        try:
            await run_in_threadpool(validator.validate, token)
        except WebhookTokenError as e:
            log.warning("marketplace webhook refused: %s", e)
            return JSONResponse({"error": "the token is not accepted"}, status_code=401,
                                headers={"WWW-Authenticate": 'Bearer error="invalid_token"'})
        try:
            body = json.loads(await request.body() or b"null")
        except ValueError:
            return JSONResponse({"error": "the body is not valid JSON"}, status_code=400)
        try:
            subs_now = get_subs()
        except MarketplaceError as e:
            log.warning("marketplace webhook: %s", e)
            return JSONResponse({"error": "the store is not configured"}, status_code=503)
        status, out = await run_in_threadpool(handle_webhook, body, fulfilment, subs_now, run_later)
        return JSONResponse(out, status_code=status)

    return [Route(LANDING_PATH, landing, methods=["GET"]), Route(CALLBACK_PATH, callback, methods=["GET"]),
            Route(ACTIVATE_PATH, activate, methods=["POST"]), Route(WEBHOOK_PATH, webhook, methods=["POST"]),
            Route(WELCOME_PATH, welcome, methods=["GET"]), Route(GUIDE_PATH, guide_step, methods=["POST"]),
            Route(TRIAL_WELCOME_PATH, trial_welcome, methods=["GET"]),
            Route(ADMIN_STEPS_PATH, admin_steps_page(True), methods=["GET"]),
            Route(TRIAL_ADMIN_STEPS_PATH, admin_steps_page(False), methods=["GET"])]
