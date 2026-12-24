# Onboarding e-mails and the personal onboarding page

Round SU2, 14 December 2026. Builds on SU1's website signup (`fabric_backend/signup.py`, `docs/BILLING-MODEL.md`
section 7). The founder's decision of 14 December 2026: Krusgraph may send fixed-text transactional e-mails
automatically (a welcome, onboarding reminders and trial reminders). The founder approves the texts in the pull request
before the switch is turned on. **Everything here is off by default.**

The code: `fabric_backend/mail.py` (the sender and the outbox), `fabric_backend/mail_texts.py` (every word of every
e-mail, in one module), `fabric_backend/onboarding.py` (the page, the steps, the reminders, the founder's mark, the
auto-allow, deletion). Tests: `tests/test_su2_onboarding_mail.py` (no e-mail is sent and no network is used).

## The switches

| Variable | Default | What it does |
| --- | --- | --- |
| `KRUSGRAPH_SIGNUP` | `0` | SU1's signup. Also turns on `/onboard/<token>`, `/unsubscribe/<token>`, `/admin/onboarding`, the progress days and the onboarding sweep; off, all three addresses are the site's 404 |
| `KRUSGRAPH_MAIL` | `0` | Sending. Off, nothing is sent and nothing is written: each e-mail that would have gone out is logged once per replica as `{"krusgraph":"mail","event":"mail_not_sent","reason":"switch_off",...}` with the address masked (`a…@alpha.example`) |
| `KRUSGRAPH_SIGNUP_AUTO_ALLOW` | `0` | With `KRUSGRAPH_SIGNUP=1`: an organisation with a signup is answered by the workload's backend like one on `workload_allowed_tenants` (below) |

Settings: `KRUSGRAPH_MAIL_CONNECTION_STRING` (a container-app secret) or `KRUSGRAPH_MAIL_ENDPOINT` (with the managed
identity); `KRUSGRAPH_MAIL_SENDER` (default `hello@krusgraph.com`); `KRUSGRAPH_MAIL_RATE` (default `30/hour,200/day` per
replica); `KRUSGRAPH_MAIL_RATE_TENANT` (default `10/day` per organisation); `KRUSGRAPH_ONBOARD_TOKEN_DAYS` (default
`120`). The Marketplace offer link in the trial e-mails is `KRUSGRAPH_MARKETPLACE_OFFER_URL`, the setting `/pricing` and
the upgrade link already read; without it the e-mails say to reply. Replies go to `CONTACT_EMAIL`.

## The e-mails

All texts are in `fabric_backend/mail_texts.py`; `python -m fabric_backend.mail_texts` prints them with invented
values. Each ends with the company line the site uses (`legal.company_line`) and a link to `/privacy`. Plain English,
short, no price, no time or speed claim. No tracking: `userEngagementTrackingDisabled` is set, and there are no images.

| Step | When | To whom | Reminder |
| --- | --- | --- | --- |
| (a) `welcome` | Right after a new signup | The person who signed up | No |
| (b) `fabric_available` | When the founder marks the tenant as published in Fabric | Every person of that organisation who signed up | No |
| (c) `consent_reminder` | 5 days after (b), when no sign-in from the organisation has been seen; not later than 30 days after (b) | The same | Yes, once |
| (d) `trial_ends_soon` | From 7 days before the trial ends (needs `KRUSGRAPH_TRIAL=1`; not for exempt or subscribed organisations) | The same | Yes, once |
| (e) `trial_ended` | After the trial has ended, within 14 days | The same | Yes, once |

(a) and (b) are what the person asked for when signing up and are always sent. (c), (d) and (e) carry a link that stops
the reminders, and the `List-Unsubscribe` and `List-Unsubscribe-Post: List-Unsubscribe=One-Click` headers (RFC 8058).
Opening the link shows a button; the button, or a mail program's POST to the same address, stops the reminders
(`unsubscribed_at` in the person's signup row). (b) is still sent after that.

The sweep that already runs every 6 hours for the trial notices (`billing.start_sweeper`) also runs
`onboarding.sweep`: it reads the status of e-mails Communication Services has accepted, tries again the ones whose time
has come, and sends (c), (d) and (e) where they are due. It now starts with `KRUSGRAPH_TRIAL=1` or
`KRUSGRAPH_SIGNUP=1`.

## The outbox: once, retries, failures

One row per e-mail, in the table SU1 writes to: PartitionKey `outbox`, RowKey `<tenant id>.<16 hex of the address's
hash>.<step>`. The row is inserted, never replaced, before anything is sent, so a person never gets the same step twice
whichever replica tries, and each try of a row uses the same `Operation-Id`. The row holds the tenant, the step, the
signup row's key, the status (`sending`, `accepted`, `sent`, `retry`, `failed`), the number of tries and the reason of
the last failure (an HTTP status or an error's type). It never holds the address or the text.

- A 429, a 5xx or a network error is tried again up to 3 times in a row (1 s, then 2 s, or the `Retry-After`, at most
  30 s), then the row waits 15 minutes, 1 hour, 6 hours, 24 hours for the sweep. After 5 sends it is `failed`.
- Another 4xx (an address Communication Services refuses, a wrong setting) is `failed` at once.
- An operation that ends `Failed` or `Canceled` when the sweep reads it is `failed`.
- `failed` sends the founder event `mail_failed` (billing's channel: the console line and the optional webhook card),
  with the tenant, the step, the reason and the address masked.
- The rate limits (in memory per replica) keep a row waiting for the sweep; they do not drop it.

Bounces that arrive after Communication Services has sent an e-mail come as delivery reports through Azure Event Grid,
which is not subscribed in this round. The founder can see them in the Communication Services resource's logs.

## The onboarding page

`/onboard/<token>`. The token is 32 random bytes, sent only in an e-mail to the address that signed up, never shown on
a web page and never logged. The table keeps its SHA-256 only (PartitionKey `onboard-token`), with the tenant, the
signup row's key and when it expires (`KRUSGRAPH_ONBOARD_TOKEN_DAYS`, default 120 days; unsubscribe links 400 days).
Each e-mail with a link carries a new token; the earlier ones keep working until they expire. The address holds no
personal data. The page is `no-store`, `noindex` and `Referrer-Policy: no-referrer`, uses the site's stylesheet and
content security policy, has no script of its own, and shows one organisation: the one in the token's row (its e-mail
domain and tenant id, never an address). A token that is unknown or expired gets one plain page, 404.

What it shows:

- the steps, from what the server already knows:

  | Step | Done when |
  | --- | --- |
  | Signed up | Always (the signup row) |
  | Krusgraph available in Fabric | The founder marked the tenant as published and the workload's backend answers it. Until then: "We are making Krusgraph available for your organisation", with no time promised |
  | Approved in Microsoft Entra | The first call from the tenant with a valid token (on the MCP server or the workload), or the trial row's `first_seen` |
  | First item opened | `/workload/v1/access` from the tenant |
  | First build | A Create that succeeded (or `activity.py`'s `first_create_at`) |

  The three days are written into the organisation's `signup-tenant` row (no personal data), only for organisations
  that signed up; each replica remembers what it wrote.
- the admin consent links with the tenant id filled in: the Krusgraph app (`ENTRA_CLIENT_ID`) and the Krusgraph for
  Fabric app `853a0cf0-7d35-42b7-b384-26178755a72a`, as in `docs/PILOT-ONBOARDING.md`;
- the Fabric admin settings of `docs/PILOT-ONBOARDING.md`, path B step 3;
- the MCP connector address and `/start`.

## Auto-allow, and what stays manual

With `KRUSGRAPH_SIGNUP_AUTO_ALLOW=1`, the workload's tenant check (`entra.Validator` with
`tenant_access.workload_answered`) answers an organisation with a signup, next to the static `workload_allowed_tenants`
and the Marketplace subscriptions of AU1. Cached for 60 seconds per tenant; a store that cannot be read answers no. The
hosted MCP server's own list (`ENTRA_ALLOWED_TENANTS`) is not widened.

**Fabric's publish list stays manual for the founder.** Fabric shows the Krusgraph item only to the tenants on
`Krusgraph.Modeler`'s **Publish → Selected tenants** list, at most 20 tenants, until the Workload Hub listing is public.
The app cannot read or write that list. The founder event `signup` therefore says "publish to this tenant in Fabric"
with the tenant id. When it is done, the founder marks it:

```bash
# list the organisations with a signup (no addresses)
curl -s -H "Authorization: Bearer $KRUSGRAPH_METRICS_TOKEN" https://krusgraph.com/admin/onboarding
# mark one as published in Fabric: e-mail (b) goes to each person of it, once
curl -s -X POST -H "Authorization: Bearer $KRUSGRAPH_METRICS_TOKEN" -H "Content-Type: application/json" \
  -d '{"action":"published","tenant":"<tenant id>"}' https://krusgraph.com/admin/onboarding
# take the mark back (sends nothing)
curl -s -X POST -H "Authorization: Bearer $KRUSGRAPH_METRICS_TOKEN" -H "Content-Type: application/json" \
  -d '{"action":"unpublished","tenant":"<tenant id>"}' https://krusgraph.com/admin/onboarding
```

`/admin/onboarding` sits behind the operator token of `/metrics` and `/admin/customers` (`KRUSGRAPH_METRICS_TOKEN`, 32
characters or more): 404 without the setting, 401 without the bearer token. The answer to a mark says whether the
backend answers the tenant yet, and warns when it does not.

## Personal data

- The address stays in SU1's signup row only. The outbox, the tokens and the logs hold no address; the logs and the
  founder events hold it masked.
- Unsubscribing stops (c), (d) and (e). (b) is still sent, once, because the person asked for it.
- Deletion on request removes the person's signup row, their outbox rows and every token made for them:

  ```bash
  curl -s -X POST -H "Authorization: Bearer $KRUSGRAPH_METRICS_TOKEN" -H "Content-Type: application/json" \
    -d '{"action":"delete","email":"<address>"}' https://krusgraph.com/admin/onboarding
  ```

  The answer gives counts only. The organisation's `signup-tenant` row has no personal data and stays.
- The legal pages are not changed in this round; the pull request carries the suggested privacy text.

## Setting it up (the founder)

The `az` commands, the DNS records and the settings are in the pull request of round SU2, because the DNS values are
made per resource. In short: an Email Communication Services resource with the domain `krusgraph.com` (customer
managed), verified with the TXT, SPF and two DKIM records its `verificationRecords` list; a sender username `hello`; the
domain linked to a Communication Services resource; then `KRUSGRAPH_MAIL_CONNECTION_STRING` (or
`KRUSGRAPH_MAIL_ENDPOINT` with a role for the identity) on the container app, and `KRUSGRAPH_MAIL=1` once the texts are
approved.
