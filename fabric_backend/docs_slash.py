"""SLASH1: a docs address written with a trailing slash answers 301 to the same address without it.

https://krusgraph.com/docs/ answered 404: the route /docs/{part:path} took it and found no page named "/docs/". Now
/docs/ and a docs page with a trailing slash (/docs/concepts/worked-example/) answer 301 to /docs and to the page, the
same status the site's other moved addresses use (pages.REDIRECTS, pages.docs_redirects). The query string is kept.
Only the docs are covered: /, /mcp, /mcp/read, /healthz and /api... are not routed here and answer as before. An
address that is no docs page with or without the slash still answers 404, so nothing is redirected to a missing page.
"""
from __future__ import annotations


def slash_target(path: str, query: str, known) -> str | None:
    """Where a docs address with a trailing slash moves to, or None. `known(bare)` says whether the address without
    the slash is a docs page (the overview /docs included)."""
    if not path.startswith("/docs/") or not path.endswith("/"):
        return None
    bare = path.rstrip("/")
    if not bare.startswith("/docs") or not known(bare):
        return None
    return bare + ("?" + query if query else "")
