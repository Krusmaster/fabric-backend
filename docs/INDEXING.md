# How search engines and AI crawlers find krusgraph.com

Round SE1, 29 November 2026. Nothing in this round was published, submitted or sent: no IndexNow call, no registry
publish. The founder's steps are at the end.

## robots.txt

`/robots.txt` (`fabric_backend/discovery.py`, `robots_txt`) lets every crawler read the site except private paths, and
names sixteen search engines and AI crawlers in one group with the same rules: Googlebot, Bingbot, Applebot,
DuckDuckBot, OAI-SearchBot, ChatGPT-User, Claude-SearchBot, Claude-User, PerplexityBot, Perplexity-User, GPTBot,
ClaudeBot, Google-Extended, Applebot-Extended, CCBot and Meta-ExternalAgent (the founder's decision of 29 November
2026: every crawler in, AI training included; only private paths out). The file names `/llms.txt`
and `/llms-full.txt` in a comment and ends with the `Sitemap:` line. Each token's source, and how it was read, is the
table in [SITE.md](SITE.md), "robots.txt and AI crawlers".

## Sitemap

`/sitemap.xml` lists every public page, the docs' sub-pages included (`/docs/facts`, `/docs/answers/...`, `/docs/why`,
`/docs/explore-and-check/match-records-across-systems`, `/start`). Each `<lastmod>` is the date of the last commit that
changed the page's own source (`tools/sitemap_dates.py` writes `fabric_backend/sitemap_dates.json`; the deploy runs it
on the full history before the image is built). `python tools/sitemap_dates.py --check` fails when a public page has
no source it can date.

## IndexNow

IndexNow is one submission that Bing, Yandex, Seznam, Naver and the other participating engines share
(https://www.indexnow.org/documentation; read through a search limited to indexnow.org on 29 November 2026, the host
was outside the session's network).

- The key is `INDEXNOW_KEY` in `fabric_backend/discovery.py`. It is public by design: the site serves it as plain text
  at `https://krusgraph.com/97893d19abee8602adda322a9d8f2a0d.txt`, which is how an engine checks that a submission
  comes from the site. A new key is a new constant; the old file then stops answering.
- `tools/indexnow.py` POSTs `{"host", "key", "keyLocation", "urlList"}` as JSON to `https://api.indexnow.org/indexnow`,
  at most 10,000 URLs, only URLs of the site's own host. With `--before` it sends only the URLs that are new or whose
  lastmod is newer than in the earlier sitemap; without it, every URL. `--dry-run` prints the payload.
- `.github/workflows/deploy.yml` saves the live sitemap before the update and, as its last step after a successful
  update, runs the tool. The step has `continue-on-error`, a two-minute limit, and writes the HTTP status to the run's
  summary: 200 received, 202 accepted while the key is checked (expected the first time), 403 key not valid, 422 URLs or
  key do not match the host, 429 too many requests. Nothing in it can fail or roll back a deployment.
- Google does not take IndexNow; it reads the sitemap named in robots.txt. To speed Google up, submit
  `https://krusgraph.com/sitemap.xml` once in Google Search Console (and in Bing Webmaster Tools, which also shows the
  IndexNow submissions).

## Bing Webmaster Tools verification

`discovery.BING_SITE_AUTH` holds the founder's verification token (public by design: Bing reads it from the page). The
home page carries it as `<meta name="msvalidate.01" content="...">` in its `<head>`, and the site serves
`/BingSiteAuth.xml` (`application/xml`, `<users><user>...</user></users>`). robots.txt does not block either. After
the deploy, click Verify in Bing Webmaster Tools; either method is enough.

## MCP Registry: 0.8.1 with the /mcp/connect address

`server.json` now names `https://krusgraph.com/mcp/connect` and version 0.8.1. Why that URL: `/mcp` does not let a
client register itself, so it works only for Claude connectors added before 8 November 2026; VS Code, Cursor and other
clients that find the server in a registry register themselves, which only `/mcp/connect` accepts
(`fabric_backend/pages.py`, `CLAUDE_URL` and `CLAUDE_WHY`; [CLIENT-REGISTRATION.md](CLIENT-REGISTRATION.md); VS Code and
Cursor signed in there in the maintainer's live test). `/mcp` keeps working for the connectors that use it; it is not
listed, because a registry client would be refused there. The registry checks the namespace, not the URL, so the
DNS login works as before.

### The founder's steps (private laptop)

The tag comes first and has its own page, [RELEASE-CHECKLIST.md](RELEASE-CHECKLIST.md): which commit to tag, `git tag v0.8.1`
with its message and push, and what to check. The registry does not read the tag, so the steps below work without it, but a
published version cannot be changed, and the tag says which code it was.

Once the build is deployed (`/healthz` shows the new build, and `/mcp/server-card` says 0.8.1):

```bash
git checkout main && git pull
python -m pytest -q tests/test_r1_mcp_registry.py tests/test_site.py tests/test_se1_crawlers.py
PRIVATE_KEY="$(openssl pkey -in key.pem -noout -text | grep -A3 "priv:" | tail -n +2 | tr -d ' :\n')"
mcp-publisher login dns --domain krusgraph.com --private-key "${PRIVATE_KEY}"
mcp-publisher validate
mcp-publisher publish
curl "https://registry.modelcontextprotocol.io/v0.1/servers?search=com.krusgraph/krusgraph"
```

The login is the DNS method the registry entry has used since 0.6.0 ([PUBLISHING.md](PUBLISHING.md), step 4; `key.pem`
is the private key that belongs to the TXT record on krusgraph.com, kept outside the repository). The last line should
show 0.8.1 with `"isLatest":true` and the `/mcp/connect` URL. The login token lasts a few minutes; log in again if
`publish` says it has expired. 0.8.0 stays in the registry as it was published and cannot be changed.
