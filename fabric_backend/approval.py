"""Round CONSENT1 (29 December 2026): what a person can do when Microsoft Entra says the app is not approved.

One source for the words, so the tools' answers (errors.py), the start path (missing.py), the note on the pages after a
stopped sign-in and in the Connect menu (pages.admin_note), the e-mail on /start (start_guide.it_email) and the docs page
First-time errors say the same: what the app is, the approval link, each permission with why it is asked for, that every
call runs with the person's own permissions, and where to read more. Nothing is sent or stored here: a person copies the
text and sends it.

What Microsoft says (Microsoft Learn, read 29 December 2026):
- AADSTS65001, "The user or administrator hasn't consented to use the application with ID X" (entra/identity-platform/
  reference-error-codes). In the on-behalf-of exchange it means that no approval covers this person, this app and the
  resource asked for (Fabric, SQL).
- "User consent by nonadministrators is possible only in organizations where user consent is allowed for the application
  and for the set of permissions the application requires" (entra/identity/enterprise-apps/user-admin-consent-overview).
  Which of the two holds in an organisation is not in the error, so the texts name the administrator's approval, which
  covers everyone, and do not say that only an administrator can approve.

The link is entra.admin_consent_url for the app that made the exchange: the MCP server's own (server.auth.entra), or the
Fabric workload's inside a workload request. A self-hosted server therefore names its own app; with no client id there is
no link and no text to send.
"""
from __future__ import annotations

import os
import sys
from types import SimpleNamespace

REPO_DOCS = "https://github.com/Krusmaster/fabric-backend/blob/main/docs"

# Why each permission is asked for, in few words; access.py and docs/SCOPES.md have the long ones. Every permission of
# access.table_grants() and access.OPT_IN is in exactly one row (tests/test_consent1_approval_answer.py).
WHY = (
    (("User.Read",), "sign-in"),
    (("Workspace.Read.All", "Item.Read.All"), "find the workspaces and items the person can already open"),
    (("user_impersonation",), "read table and column names, count rows to check keys and links, show sample rows, and "
                              "create views the person confirms (Azure SQL Database)"),
    (("Item.ReadWrite.All",), "create or update a semantic model, ontology, data agent or report the person confirms after a "
                              "dry run, and read semantic models' definitions"),
    (("Notebook.ReadWrite.All", "DataPipeline.ReadWrite.All"), "create or update notebooks and pipelines the person confirms "
                                                               "after a dry run, and read a pipeline's activities"),
    (("GraphQLApi.ReadWrite.All", "GraphQLApi.Execute.All"), "create or update an API for GraphQL the person confirms after "
                                                             "a dry run, read its definition, and run the read-only queries "
                                                             "the person asks for"),
    (("Dataset.Read.All",), "read a semantic model's refresh history and figures"),
    (("DataPipeline.Execute.All",), "run or schedule a pipeline when the person confirms it"),
    (("Lakehouse.Read.All", "OneLake.Read.All"), "read the list of a lakehouse's tables and shortcuts"),
)


def product() -> str:
    return os.environ.get("PRODUCT_NAME", "").strip() or "Krusgraph"


def contact() -> str:
    """The contact address the site shows (CONTACT_EMAIL), only when the operator has set one: never a made-up address,
    and never Krusgraph's on somebody else's server."""
    return os.environ.get("CONTACT_EMAIL", "").strip()


def help_line() -> str:
    c = contact()
    return f"If you would like help with this, you can write to {c}. Nothing is sent automatically." if c else ""


def permission_lines() -> str:
    """The app's permissions with why, one row per reason; an opt-in one only when it is on for this server."""
    from . import access
    have = {g.scope for g in access.table_grants()} | {o.scope for o in access.OPT_IN if access.opt_in_on(o)}
    return "\n".join(f"- {', '.join(s for s in names if s in have)}: {why}" for names, why in WHY if have & set(names))


def request(link: str, more: str, name: str | None = None, workload: bool = False) -> str:
    """The body of the text for the administrator, without greeting or signature. `workload`: for the Fabric workload's
    own app, whose permissions are its own (admin_steps.workload_permissions)."""
    p = name or product()
    if workload:
        from .admin_steps import workload_permissions
        permissions = "- " + ", ".join(dict.fromkeys(s for s, _, why in workload_permissions() if not why.startswith("optional")))
    else:
        permissions = permission_lines() + "\noffline_access is also asked for, to keep the person signed in."
    what = "is an item in Microsoft Fabric" if workload else "connects Claude and other AI clients to Microsoft Fabric"
    never = "" if workload else " Its MCP tools never delete an item."
    return (f"What it is: {p} {what}. It maps how our tables connect, "
            f"checks that against the rows, and creates Fabric items when a person confirms them.{never}\n\n"
            f"Admin consent link (sign in with an administrator account): {link}\n\n"
            f"What you approve: delegated permissions only. Every call runs as the signed-in person, with that person's own "
            f"Fabric permissions; the app asks for no application permissions. Microsoft's page lists the permissions "
            f"before you accept:\n{permissions}\n\n"
            f"The approval covers everyone in the organisation and can be revoked at any time in Microsoft Entra, under "
            f"Enterprise applications.\n\n"
            f"{'Each permission and why, what is stored, and how to revoke it' if more.endswith('/it') else 'Read more'}: {more}")


def note(link: str, more: str, name: str | None = None, workload: bool = False) -> str:
    """The short text a person sends to their administrator."""
    return f"Hi, could you approve {name or product()} for our Microsoft Entra tenant?\n\n" + request(link, more, name, workload)


# ------------------------------------------------------------------ the tools' answers ------------------------------

def _server():
    """The running server module, never imported from here (a library or CLI call has no app to approve)."""
    got = sys.modules.get("fabric_backend.server")
    if got is None:
        main = sys.modules.get("__main__")
        got = main if getattr(getattr(main, "__spec__", None), "name", "") == "fabric_backend.server" else None
    return got


def _app() -> tuple[str, bool]:
    """(client id of the app whose exchange Entra refused, whether it is the Fabric workload's own app); "" when none."""
    s = _server()
    if s is None:
        return "", False
    w = s._WORKLOAD_TOKENS.get()
    if w is not None and hasattr(w, "app_id"):                       # workload_api.Tokens: the item in Fabric
        return str(w.app_id or ""), True
    return str(getattr(getattr(s.auth, "entra", None), "client_id", "") or ""), False


def _more(workload: bool) -> str:
    from .errors import site_origin
    from .self_host import self_hosted
    if self_hosted():                                                # the site's pages are not served there
        return f"{REPO_DOCS}/SCOPES.md"
    return f"{site_origin()}/pilot/fabric#consent" if workload else f"{site_origin()}/it"


def _steps_url() -> str:
    from .errors import docs_url
    from .self_host import self_hosted
    return f"{REPO_DOCS}/TOOL-ERRORS.md" if self_hosted() else docs_url("first-time-errors")


def fields() -> dict:
    """{approval_link, message_to_admin, help?} for the app of this call; {} without a client id."""
    client_id, workload = _app()
    if not client_id:
        return {}
    from .entra import admin_consent_url
    from .self_host import authority_tenant
    link = admin_consent_url(SimpleNamespace(client_id=client_id), authority_tenant())
    text = note(link, _more(workload), f"{product()} for Fabric" if workload else None, workload)
    more = help_line()
    return {"approval_link": link, "message_to_admin": text, **({"help": more} if more else {})}


def words(code: str = "") -> tuple[str, str, dict]:
    """(error, hint, fields) of the tool answer when Entra refused the exchange because the app is not approved
    (errors._aadsts makes the answer). `code`: Entra's AADSTS number, "" when it named none."""
    from .errors import HINTS
    got, workload = fields(), _app()[1]
    said = f" (Entra AADSTS{code})" if code else ""
    error = (f"Your organisation has not approved {product()} yet{said}. You are signed in, but Microsoft lets "
             f"{product()} act as you in Fabric only after that approval.")
    hint = HINTS["consent"] if not workload else (
        "A Microsoft Entra administrator can approve the app once for everyone. Then reload the page in Fabric.")
    # /app shows at most 400 characters of a hint (guided_app.view): both addresses fit whole
    where = f" Approve here: {got['approval_link']} (Microsoft's page)." if got else ""
    return error, f"{hint}{where} Step by step: {_steps_url()}", got


def text_of(answer_: dict) -> str:
    """The text for the administrator as plain lines, from a tool's answer or the start path's `missing`; "" when none.
    A client that shows only text gets it with its line breaks, not as a JSON string."""
    got = answer_ if answer_.get("message_to_admin") else next(
        (r for r in ((answer_.get("missing") or {}).get("rows") or []) if isinstance(r, dict) and r.get("message_to_admin")), None) \
        if isinstance(answer_.get("missing") or {}, dict) else None
    if not got:
        return ""
    return ("Text to send to your administrator:\n\n" + str(got["message_to_admin"])
            + (f"\n\n(End of the text.) {got['help']}" if got.get("help") else "\n\n(End of the text.)"))
