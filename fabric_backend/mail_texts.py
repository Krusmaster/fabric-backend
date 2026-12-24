"""SU2 (14 December 2026): the fixed texts of every e-mail Krusgraph sends, in one place for the founder to review.

Nothing else in the code writes the words of an e-mail: mail.py sends what `render` returns and onboarding.py decides
when. A change to a text here is a change the founder approves in the pull request before KRUSGRAPH_MAIL is turned on.

Rules for these texts (tests/test_su2_onboarding_mail.py checks them): plain English, short; no price; no time, speed
or saving claim; none of "one-click", "seamless", "the only", "integrated with", "proven"; no partner, certified or
Microsoft-endorsement claim; nothing about another product. "Preview" where the product is in preview. Every e-mail ends
with the company line the site uses (legal.company_line) and a link to /privacy; a reminder (STEPS marked reminder)
also carries a link that stops the reminders, and mail.py adds the List-Unsubscribe header for it.

The steps:

  welcome            (a) right after a signup: the onboarding page and getting started with the MCP server
  fabric_available   (b) when the founder marks the tenant as published in Fabric
  consent_reminder   (c) 5 days after (b) when no sign-in from the organisation has been seen; once
  trial_ends_soon    (d) 7 days before the trial ends; once
  trial_ended        (e) after the trial has ended; once, with the Marketplace offer link when one is configured
"""
from __future__ import annotations

import html
import re
from dataclasses import dataclass

# step -> (letter in the round's brief, is a reminder: stopped by unsubscribe, carries List-Unsubscribe)
STEPS = {
    "welcome": ("a", False),
    "fabric_available": ("b", False),
    "consent_reminder": ("c", True),
    "trial_ends_soon": ("d", True),
    "trial_ended": ("e", True),
}
REMINDERS = frozenset(s for s, (_, r) in STEPS.items() if r)


@dataclass(frozen=True)
class Message:
    subject: str
    text: str
    html: str


def _footer(v: dict, reminder: bool) -> str:
    lines = ["--", v["company_line"], f"Privacy notice: {v['site']}/privacy",
             f"You get this e-mail because you signed up for a Krusgraph trial at {v['host']}."]
    if reminder:
        lines.append(f"Stop these reminders: {v['unsubscribe_url']}")
    return "\n".join(lines)


def _offer(v: dict) -> str:
    if v.get("offer_url"):
        return ("An administrator or purchaser in your organisation can subscribe once for everyone through Microsoft "
                f"Marketplace: {v['offer_url']}")
    return "To go on after the trial, reply to this e-mail."


def _body(step: str, v: dict) -> tuple[str, str]:
    """(subject, the text above the footer) for one step. `v` holds the values onboarding.py fills in."""
    if step == "welcome":
        return ("Your Krusgraph trial: the next steps", f"""Hello,

Thank you for signing up for a Krusgraph trial for {v['domain']}. Krusgraph is in preview.

Your onboarding page lists the steps for your organisation and shows which of them are done:
{v['onboard_url']}

The {v['days']} days of the trial start when your organisation first uses Krusgraph, not today.

Getting started with the MCP server (Krusgraph in Claude or another AI client):
1. An administrator of your organisation approves Krusgraph in Microsoft Entra. The approval link with your tenant id is on your onboarding page.
2. Add the connector {v['mcp_url']} in your AI client. The steps are at {v['site']}/start.
3. Ask: "{v['first_question']}"

Krusgraph for Fabric (the Krusgraph item in Fabric) needs a few more steps, also on your onboarding page. We will write to you when it is available for your organisation.

Questions: reply to this e-mail or write to {v['contact']}.

Kruse Consulting AB""")
    if step == "fabric_available":
        return ("Krusgraph is now available in Fabric for your organisation", f"""Hello,

Krusgraph for Fabric (preview) is now available in Microsoft Fabric for {v['domain']}.

What is left, if it is not done yet:
1. A Fabric administrator turns on the setting for additional workloads in Fabric's admin settings.
2. A Microsoft Entra administrator approves the Krusgraph for Fabric app for your organisation.
3. In a workspace, choose + New item, then Krusgraph.

Your onboarding page has the exact settings, the approval link with your tenant id, and shows which steps are done:
{v['onboard_url']}

Questions: reply to this e-mail or write to {v['contact']}.

Kruse Consulting AB""")
    if step == "consent_reminder":
        return ("Krusgraph for Fabric: waiting for approval in Microsoft Entra", f"""Hello,

Krusgraph for Fabric (preview) is available for {v['domain']}, and we have not yet seen a sign-in from your organisation. The usual next step is that a Microsoft Entra administrator approves the Krusgraph app.

The approval link with your tenant id, and the other steps, are on your onboarding page:
{v['onboard_url']}

If this is done, or you have decided not to go on, you can ignore this e-mail. We send this reminder once.

Kruse Consulting AB""")
    if step == "trial_ends_soon":
        return (f"Your Krusgraph trial ends on {v['trial_ends']}", f"""Hello,

The Krusgraph trial for {v['domain']} ends on {v['trial_ends']}.

After that, reading, checks and dry runs keep working. Creating or changing items in Fabric needs a subscription. {_offer(v)}

Items Krusgraph has already created stay in your workspaces.

Questions: reply to this e-mail or write to {v['contact']}.

Kruse Consulting AB""")
    if step == "trial_ended":
        return ("Your Krusgraph trial has ended", f"""Hello,

The Krusgraph trial for {v['domain']} ended on {v['trial_ends']}.

Reading, checks and dry runs still work. Creating or changing items in Fabric now needs a subscription. {_offer(v)}

Items Krusgraph has already created stay yours and can be changed or deleted in Fabric itself.

Thank you for trying Krusgraph. If you have feedback, reply to this e-mail.

Kruse Consulting AB""")
    raise KeyError(step)


_URL = re.compile(r"https://[^\s\"<>]+")


def _html(text: str) -> str:
    """The same words as HTML: one paragraph per block, numbered lines as a list, links as links. No images, no
    tracking pixel, no external stylesheet."""
    out = []
    for block in text.split("\n\n"):
        lines = block.split("\n")

        def linked(s: str) -> str:
            esc = html.escape(s, quote=False)
            return _URL.sub(lambda m: f'<a href="{html.escape(m.group(0), quote=True)}">{m.group(0)}</a>', esc)
        items = [ln for ln in lines if re.match(r"^\d+\. ", ln)]
        if items and len(items) == len(lines) - 1 and not re.match(r"^\d+\. ", lines[0]):
            out.append(f"<p>{linked(lines[0])}</p><ol>" + "".join(f"<li>{linked(re.sub(r'^\d+\. ', '', ln))}</li>"
                                                                   for ln in items) + "</ol>")
        else:
            out.append("<p>" + "<br>".join(linked(ln) for ln in lines) + "</p>")
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"></head>'
            '<body style="font-family:Arial,Helvetica,sans-serif;font-size:15px;line-height:1.5;color:#1b1b1b">'
            + "".join(out) + "</body></html>")


def render(step: str, values: dict) -> Message:
    """The e-mail for one step, with the values filled in (domain, onboard_url, unsubscribe_url, ...)."""
    reminder = STEPS[step][1]
    subject, body = _body(step, values)
    text = body + "\n\n" + _footer(values, reminder)
    return Message(subject, text, _html(text))


def sample_values() -> dict:
    """Invented values for reviewing the texts and for the tests (no real organisation)."""
    return {"domain": "alpha.example", "onboard_url": "https://krusgraph.com/onboard/<token>",
            "unsubscribe_url": "https://krusgraph.com/unsubscribe/<token>", "days": 90,
            "mcp_url": "https://krusgraph.com/mcp", "site": "https://krusgraph.com", "host": "krusgraph.com",
            "first_question": "List my Fabric workspaces, then map how the tables in the lakehouse I choose connect, "
                              "and check the links against the rows.",
            "contact": "hello@krusgraph.com", "trial_ends": "15 March 2027", "offer_url": "",
            "company_line": "Kruse Consulting AB · Org. no. 559174-8719 · Svartmangatan 4 D, 753 12 Uppsala"}


if __name__ == "__main__":          # python -m fabric_backend.mail_texts: every text with invented values, for review
    for name in STEPS:
        m = render(name, sample_values())
        print(f"=== ({STEPS[name][0]}) {name}\nSubject: {m.subject}\n\n{m.text}\n")
