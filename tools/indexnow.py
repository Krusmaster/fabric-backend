"""SE1 (29 November 2026): tell IndexNow search engines which pages are new or changed after a deploy.

IndexNow (https://www.indexnow.org/documentation; Bing, Yandex, Seznam, Naver and others share what one of them
receives): a JSON POST to https://api.indexnow.org/indexnow with the site's host, its key, where the key file is
(keyLocation) and at most 10,000 URLs of that host (urlList). The key file is served by the site itself at
/<key>.txt (fabric_backend.discovery.INDEXNOW_KEY); the key is public by design.

    python tools/indexnow.py --site https://krusgraph.com                       every URL in the live sitemap
    python tools/indexnow.py --site https://krusgraph.com --before old.xml      only URLs new or with a newer lastmod
    python tools/indexnow.py --site https://krusgraph.com --dry-run             print the payload, send nothing

The deploy workflow (.github/workflows/deploy.yml) saves the live sitemap before the update and runs this after a
successful one, non-blocking. The exit code is 0 whatever IndexNow answers (the answer is printed: 200 received, 202
accepted and the key still being checked, 400 bad request, 403 key not valid, 422 URLs not of this host or key not
matching, 429 too many requests); it is 2 only for wrong arguments. Standard library only.
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urlsplit

ENDPOINT = "https://api.indexnow.org/indexnow"
MAX_URLS = 10_000
TIMEOUT = 20
NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
ANSWERS = {200: "received", 202: "accepted; the key is still being checked", 400: "bad request",
           403: "key not valid (the key file was not found or does not match)",
           422: "URLs not of this host, or the key does not match", 429: "too many requests"}


def key() -> str:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from fabric_backend.discovery import INDEXNOW_KEY
    return INDEXNOW_KEY


def parse_sitemap(xml: str) -> dict[str, str]:
    """{url: lastmod} from a sitemap (lastmod "" where it has none)."""
    root = ET.fromstring(xml)
    return {(u.findtext(f"{NS}loc") or "").strip(): (u.findtext(f"{NS}lastmod") or "").strip()
            for u in root.iter(f"{NS}url") if (u.findtext(f"{NS}loc") or "").strip()}


def changed(now: dict[str, str], before: dict[str, str] | None) -> list[str]:
    """The URLs to submit: all of them without a previous sitemap, else the new ones and those with a newer lastmod."""
    if before is None:
        return list(now)
    return [u for u, d in now.items() if u not in before or d > before[u]]


def payload(site: str, urls: list[str], k: str) -> dict:
    host = urlsplit(site).hostname or ""
    own = [u for u in urls if urlsplit(u).hostname == host]                    # IndexNow refuses another host's URLs
    return {"host": host, "key": k, "keyLocation": f"{site.rstrip('/')}/{k}.txt", "urlList": own[:MAX_URLS]}


def fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "krusgraph-indexnow/1"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return r.read().decode("utf-8")


def submit(body: dict, opener=urllib.request.urlopen) -> int:
    """POST the payload; returns the HTTP status (0 when no answer came)."""
    req = urllib.request.Request(ENDPOINT, data=json.dumps(body).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json; charset=utf-8",
                                          "User-Agent": "krusgraph-indexnow/1"})
    try:
        with opener(req, timeout=TIMEOUT) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        print(f"indexnow: no answer from {ENDPOINT}: {e}")
        return 0


def main(argv: list[str] | None = None, opener=urllib.request.urlopen) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--site", required=True, help="the site's origin, e.g. https://krusgraph.com")
    ap.add_argument("--sitemap", help="a sitemap file to read instead of <site>/sitemap.xml")
    ap.add_argument("--before", help="the sitemap as it was before the deploy (a missing or empty file: submit all)")
    ap.add_argument("--dry-run", action="store_true", help="print the payload and send nothing")
    args = ap.parse_args(argv)
    if urlsplit(args.site).scheme != "https" or not urlsplit(args.site).hostname:
        print("indexnow: --site must be an https origin")
        return 2
    try:
        now = parse_sitemap(Path(args.sitemap).read_text(encoding="utf-8") if args.sitemap
                            else fetch(args.site.rstrip("/") + "/sitemap.xml"))
    except Exception as e:                                                       # noqa: BLE001 - reported, not raised
        print(f"indexnow: could not read the sitemap: {e}")
        return 0
    before = None
    if args.before:
        try:
            before = parse_sitemap(Path(args.before).read_text(encoding="utf-8"))
        except Exception:                                                        # noqa: BLE001 - no previous: submit all
            print("indexnow: no usable previous sitemap; submitting every URL")
    urls = changed(now, before)
    if not urls:
        print(f"indexnow: nothing new or changed among {len(now)} URLs; nothing sent")
        return 0
    body = payload(args.site, urls, key())
    if args.dry_run:
        print(json.dumps(body, indent=1))
        return 0
    status = submit(body, opener)
    print(f"indexnow: {len(body['urlList'])} of {len(now)} URLs sent, HTTP {status} {ANSWERS.get(status, '')}".rstrip())
    return 0


if __name__ == "__main__":
    sys.exit(main())
