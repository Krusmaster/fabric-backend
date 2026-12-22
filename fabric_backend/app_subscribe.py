"""Round APBUY1 (22 December 2026): from a refused Create in /app to the free month in Microsoft Marketplace, and back
to the same dry run.

What it does, in the guided chat at /app (guided_app.py, guided_build.py, static/app.js):

1. When Create is refused for want of a plan (guided_app.write_refusal answers kind upgrade), the answer carries one
   step, `subscribe` (step()): "Start the free month to build this", a link to the Krusgraph offer in Microsoft
   Marketplace (KRUSGRAPH_MARKETPLACE_OFFER_URL, an https address; without it the site's /pricing page), who in an
   organisation can buy, and a short note to copy and send to that person. Nothing is bought here and no payment detail
   is asked for: the purchase is Microsoft's.
2. Before the person leaves, the dry run they wanted to build is remembered (remember()): its inputs only (the
   workspace, the source, the schema, the build target and the update list; never a token, a plan or a name of a
   person), in this server's memory (PENDING, keyed by the person's digest, flow_state.who_of), for PENDING_TTL. No cookie
   beyond /app's own session. The Marketplace landing page, once the subscription is activated or already Subscribed,
   offers "Back to Krusgraph and build" (back_link_html(), to BACK_PATH).
3. Back in /app (the build actions "resume" and "check_again", answer()): the cached entitlement of the organisation is
   dropped first (entitlements.forget), so a subscription another replica has just recorded is read at once, then the
   same write decision is asked again (guided_app.write_refusal, the MCP creating tools' own). Allowed: the same dry
   run is made again from the remembered inputs (a dry run only reads), so the page shows its Create step once more;
   Create still asks for the confirm, as always. Still refused: the same step again, with "Check again" (Microsoft's
   webhook can arrive after the purchase page). Nothing remembered (the server restarted, another replica, or more
   than PENDING_TTL ago): the page says so plainly, says that nothing was lost in Fabric (the check, Decide and the
   dry run only read), and offers to run the check again with one button.

What Microsoft requires, read on Microsoft Learn on 22 December 2026:
  [L1] Plan a SaaS offer for Microsoft Marketplace (updated 2026-07-23),
       https://learn.microsoft.com/partner-center/marketplace-offers/plan-saas-offer: a transactable ("Sell through
       Microsoft") offer is one "in which Microsoft facilitates the exchange of money for a software license on the
       publisher's behalf. Microsoft bills SaaS offers using the pricing model you choose, and manages customer
       transactions on your behalf"; a free trial is configured "on each plan on the plan's Pricing and availability
       page ... for 1 to 180 days", with the same technical requirements (fulfilment APIs, landing page, webhook,
       "Microsoft Entra ID single sign-on for customers who are redirected to your landing page").
  [L2] Build the landing page for your transactable SaaS offer (updated 2026-05-18),
       https://learn.microsoft.com/partner-center/marketplace-offers/azure-ad-transactable-saas-landing-page: "After the
       buyer subscribes to an offer, Microsoft Marketplace directs them to the landing page to activate and configure
       their subscription"; "Buyers arrive at Microsoft Marketplace authenticated with a Microsoft Entra account or
       Microsoft account (MSA) ... You must let the buyer sign in to your application with Microsoft Entra SSO."
  [L3] How to purchase a SaaS offer in the Azure portal (updated 2026-12-21),
       https://learn.microsoft.com/marketplace/purchase-saas-offer-in-azure-portal: a purchase needs "an Azure user
       account with access to an appropriate Azure subscription" and "the necessary role and permission to purchase from
       Microsoft Marketplace"; "Permissions can come from Owner or Contributor roles"; an IT administrator's rules or a
       private marketplace can stop it ("Contact your IT Admin").
  [L4] Purchase apps on Microsoft Marketplace (updated 2026-07-20),
       https://learn.microsoft.com/marketplace/purchase-software-appsource: a work or school account and a payment
       method; after the order, "Configure" leads to the publisher's site, which is mandatory for the subscription to
       be activated.
So the purchase, and the Entra sign-in that comes with it, happen in Microsoft Marketplace (or the Azure portal), never
in Krusgraph's page; Krusgraph's part is the landing page (marketplace.py), the webhook, and reading the result.

With KRUSGRAPH_APP_TRIAL_NO_MARKETPLACE on (app_trial.py, off by default; the founder switches it on), the step also
offers "Start the <n>-day trial for your organisation" to an organisation that may start one (app_trial.offer_for),
behind a confirm dialog in the page; the build action "start_trial" starts it and makes the same dry run again; the
action "plan" gives the page its quiet line about the trial (days left, and near the end or after it the step to buy).
"""
from __future__ import annotations

import os
import time

from .guided_app import MAX_SESSIONS, PATH, Store

OFFER_ENV = "KRUSGRAPH_MARKETPLACE_OFFER_URL"
BACK_PATH = PATH + "?back=build"                      # the landing page's "Back to Krusgraph and build"
ACTIONS = ("resume", "check_again", "start_trial")   # /app/api/build actions served here
PENDING_TTL = 24 * 3600                               # seconds a dry run's inputs are remembered for the way back
PENDING = Store(MAX_SESSIONS)                          # person digest -> {"c", "target", "update", "at"}

TITLE = "Start the free month to build this"
BUY_LABEL = "Start the free month in Microsoft Marketplace"
PRICING_LABEL = "See the plans"
CHECK_AGAIN = "Check again"


def offer_url() -> str:
    """The Krusgraph offer in Microsoft Marketplace (KRUSGRAPH_MARKETPLACE_OFFER_URL, https only), else /pricing on
    this site."""
    url = os.environ.get(OFFER_ENV, "").strip()
    if url.startswith("https://"):
        return url
    from .errors import site_origin
    return f"{site_origin()}/pricing"


def in_marketplace() -> bool:
    return os.environ.get(OFFER_ENV, "").strip().startswith("https://")


def note_text(url: str) -> str:
    """The short note the person copies and sends to whoever can buy in their organisation. No name, no price."""
    return ("Hello,\n\n"
            "I have checked our data in Microsoft Fabric with Krusgraph and run a dry run of what it would build. "
            "Building it needs a Krusgraph plan for our organisation. The plan starts with a free month and is bought "
            "once for everyone through Microsoft Marketplace, with your Microsoft work sign-in; Microsoft handles the "
            "billing.\n\n"
            f"Could you start it here? {url}\n\n"
            "After the purchase, Microsoft opens Krusgraph's page to activate the subscription. Then I can build from "
            "my dry run.\n\nThank you!")


def step(refusal: dict | None = None, tid: str | None = None) -> dict:
    """The refusal's one step, as the page draws it (text only; the page sets it with textContent). With `tid` and
    the trial switch on, the organisation's trial: the button to start one, or the line that says how it stands."""
    from . import app_trial
    url = offer_url()
    market = in_marketplace()
    lines = [
        "Your dry run is ready. Building it in Fabric needs a Krusgraph plan for your organisation, and the plan starts "
        "with a free month.",
        ("The purchase happens in Microsoft Marketplace, with your Microsoft work sign-in. Microsoft handles it and the "
         "billing; this page never asks for payment details." if market else
         "The plans page says how your organisation gets a plan; this page never asks for payment details."),
        "Who can buy: someone in your organisation who may buy in Microsoft Marketplace, often an IT administrator or "
        "the owner of an Azure subscription. That is usually not every user. If it is not you, send them the note below.",
        "When the subscription is active, choose Check again here, or come back from Microsoft's page with Back to "
        "Krusgraph and build. Your dry run is kept in this server's memory for up to a day.",
    ]
    out = {"title": TITLE, "lines": lines, "buy_url": url, "buy_label": BUY_LABEL if market else PRICING_LABEL,
           "marketplace": market, "note": note_text(url), "note_label": "A note for the person who can buy",
           "check_again": CHECK_AGAIN}
    if tid and app_trial.on():
        trial = app_trial.offer_for(tid)
        if trial:
            out["trial"] = trial
            out["lines"].insert(1, f"Or start a {trial['days']}-day trial for your whole organisation here, now: "
                                   "one trial per organisation, nothing is bought.")
        else:
            seen = app_trial.view(tid)
            if seen:
                out["lines"].insert(0, seen["words"])
    return out


def with_step(refusal: dict, tid: str | None = None) -> dict:
    """The refusal answer of /app, with the step and the link it names."""
    out = dict(refusal)
    out["subscribe"] = step(refusal, tid)
    return out


def remember(who: str, sid: str) -> bool:
    """Keep the inputs of this session's last dry run (guided_build.BUILDS) for the way back. A dry run of an update in
    place (AP3, a basis) is not kept: its basis is this session's own and is looked up again by the caretaker."""
    from . import guided_build as B
    st = B.BUILDS.get(sid) or {}
    dry = st.get("dry")
    if not who or not isinstance(dry, dict) or dry.get("basis"):
        return False
    PENDING.put(who, {"c": dict(dry.get("c") or {}), "target": dry.get("target"), "update": list(dry.get("update") or []),
                      "at": time.time()}, time.time() + PENDING_TTL)
    return True


def pending(who: str) -> dict | None:
    return PENDING.get(who) if who else None


def after_sign_in(who: str) -> str:
    """Where /app's sign-in returns to: back to the dry run when one waits for this person, else /app."""
    return BACK_PATH if pending(who) else PATH


def forget(tid: str | None) -> None:
    """Drop what this process has cached about the organisation's entitlement, so the next read is the store's."""
    from . import entitlements
    try:
        entitlements.forget(tid)
    except Exception:  # noqa: BLE001 — a cache that cannot be dropped only means the old answer for a minute
        pass


def refusal_for(s: dict) -> dict | None:
    """guided_app.write_refusal after dropping the cache: None when Create may run now."""
    from . import app_trial, billing
    from .guided_app import write_refusal
    forget(s.get("tid"))
    if not billing.enabled() and app_trial.allows(s.get("tid")):     # the organisation's trial (billing.py reads it itself)
        return None
    return write_refusal(s["tid"], s.get("oid"))


EXPIRED = ("Your earlier dry run is no longer kept here: Krusgraph keeps it in this server's memory only, for a day, "
           "and this sign-in cannot find it. Nothing was lost in Fabric: the check, Decide and the dry run only read, "
           "and nothing was created. Run the check again and the dry run comes back with your decisions.")
NOT_YET = ("The subscription is not active for your organisation yet. After a purchase, Microsoft tells Krusgraph in "
           "a separate message, which can arrive a little later than the purchase page. Choose Check again in a moment.")


def answer(action: str, tokens, sid: str, s: dict) -> tuple[dict, int]:
    """The build actions "resume" (back from the landing page), "check_again" (the refusal step's button),
    "start_trial" (the organisation's trial, app_trial.py) and "plan" (the page's quiet line about the trial)."""
    from . import app_trial, guided_build as B
    from .guided_app import log
    started = None
    if action == "start_trial":
        started = app_trial.start(s.get("tid"), s.get("who") or "")
        log("app_trial", outcome="started" if started.get("started") else started.get("reason"))
        if not started.get("started"):
            return started, 409
    refusal = refusal_for(s)
    ref = pending(s.get("who") or "")
    if refusal is not None:
        log("subscribe_pending", action=action, kept=bool(ref))
        out = with_step(refusal)
        out["pending"] = True
        out["say"] = NOT_YET
        return out, 402
    if ref is None:
        log("subscribe_resume", action=action, outcome="expired")
        c = None
        try:
            c = (B.BUILDS.get(sid) or {}).get("dry", {}).get("c")
        except AttributeError:
            c = None
        again = {"step": "check", **{k: c[k] for k in ("workspace", "source", "schema") if c.get(k)}} if c else {}
        return {"stage": "resume", "expired": True, "active": True, "trial": started,
                "say": (started["words"] + " The trial has started for your organisation. " if started else "") + EXPIRED,
                "again": {"label": "Run the check again" if c else "Start with the workspace", "arguments": again}}, 200
    v = B.dry_run(tokens, sid, ref["c"], ref.get("target"), list(ref.get("update") or []))
    log("subscribe_resume", action=action, outcome="error" if v.get("error") else "dry_run")
    if v.get("error"):
        return v, 200
    PENDING.drop(s.get("who") or "")
    head = (started["words"] + " The trial has started for your organisation." if started
            else "Your organisation's subscription is active.")
    return {"stage": "resume", "active": True, "dry": v, "trial": started,
            "say": head + " Here is the same dry run again, made now: check it, then Create asks once more before "
                          "anything is written."}, 200


def plan(tid: str | None) -> dict | None:
    """The organisation's trial as /app shows it when it opens: the days left; near the end and after it, the step to
    buy. None while the trial switch is off or the organisation has no trial row."""
    from . import app_trial
    v = app_trial.view(tid)
    if v and v["near_end"]:
        v["subscribe"] = step(None)
        v["subscribe"]["title"] = ("Your organisation's trial ends soon: keep building with a plan" if v["running"]
                                   else "Your organisation's trial has ended: keep building with a plan")
        v["subscribe"]["lines"][0] = v["words"]
    return v


def with_plan(page: str, tid: str | None) -> str:
    """The /app page with plan() as JSON in the page (id app-trial), so opening /app asks no endpoint for it (the sample
    shop never reaches /app/api/build). The page is unchanged when there is nothing to say."""
    import json
    try:
        v = plan(tid)
    except Exception:  # noqa: BLE001 — the line is a convenience
        v = None
    if not v:
        return page
    data = json.dumps(v, ensure_ascii=False).replace("<", "\\u003c")
    anchor = '<script type="application/json" id="app-lines">'
    return page.replace(anchor, f'<script type="application/json" id="app-trial">{data}</script>\n' + anchor, 1)


def back_link_html() -> str:
    """The landing page's way back to /app, shown once the subscription is Subscribed, while /app is on. A plain
    button: the getting-started guide keeps its one primary button per step (OB1, CF1)."""
    from .guided_app import allowed_tenants, open_to_all
    if not (open_to_all() or allowed_tenants()):
        return ""
    return (f'<p class="ctas"><a class="btn" href="{BACK_PATH}">Back to Krusgraph and build</a></p>'
            '<p class="muted">If you started from a dry run in Krusgraph in the browser, it is waiting there: Create '
            'asks once more before anything is written.</p>')
