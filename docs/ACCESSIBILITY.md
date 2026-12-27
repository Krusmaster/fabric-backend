# Accessibility: the automated check and its findings

30 November 2026, round A11Y1 (backlog X-12, WCAG 2.1 AA). It follows round G1 (15 November 2026, commit 6c5f57f), which
added the public statement at `/accessibility` (`fabric_backend/page_templates/accessibility.html`) and the browser
check `tests/g1_site_browser.js`.

This file says what an automated checker looked at, what it found, what was fixed and what is open. It is not a
statement that the site or the editor meets WCAG 2.1 AA: automated rules find only part of the problems, and nothing
here replaces a test by people who use assistive technology.

## What was checked

axe-core 4.14.0, pinned as the one devDependency of `tests/fixtures/a11y1_axe/` (`package.json` and
`package-lock.json`, installed with `npm ci` when missing; the scripts read `axe.min.js` from disk, never from a CDN).
The rules run are those tagged `wcag2a`, `wcag2aa`, `wcag21a` and `wcag21aa` (WCAG 2.0 and 2.1, levels A and AA). Any
violation fails the test, whatever axe calls its impact.

| What | How | Where it runs |
| --- | --- | --- |
| Every page of the site: the 84 paths of `discovery.sitemap_paths()` (the public pages and every docs sub-page) and `/check?example=sample` with and without `&guide=1` (the drawn map and the evidence) | `tests/a11y1_site_axe.js` against a local server, 375 and 1280 px, light and dark colour scheme: 344 scans | CI, `test` job, with every push and pull request (`tests/test_a11y1_axe.py`) |
| The editor's pages kept as fixtures: `tests/fixtures/n198/` (9 states of the Data product page) and `tests/fixtures/n225/` (Review, Decide (U2), Choose what to build, Dry run, Create (UX1: the confirmation before Create writes), Data product, three catalog states, Copilot), rendered by the workload's own vitest tests with Fluent's light theme tokens | the same script on `file:` URLs, 375 and 1280 px, light and dark: 76 scans | CI, `test` job |
| The live editor in the W13 end-to-end harness (`workload/scripts/e2e/`: the real `ModelItemEditor`, a stand-in Fabric host, the engine on the Fabric and SQL doubles, synthetic shop rows): the empty state, the source picked, the review after Find keys and the check (U2: the map, step 2), Decide with its list and a rule's popover open (U2, step 3), Choose what to build with More outputs open, the dry run, the result with the next steps, the reopened Data product page, and the no-access message (scenario `forbidden`) | `tests/a11y1_editor_axe.js`, 1280 and 390 px, light and dark colour scheme (the editor keeps Fabric's light theme): 33 scans | locally, when `workload/Workload/node_modules` is installed; **not in CI** (below) |

Run it locally from the repository root: `python -m pytest -q tests/test_a11y1_axe.py` (needs node, Playwright with
Chromium and, for the live editor, `npm ci` in `workload/Workload`).

## Results

| | Before (axe-core 4.14.0 on `main` at 08056c4) | After A11Y1 |
| --- | --- | --- |
| Site, 344 scans | 204 violations, one rule (`label-content-name-mismatch`, serious): the header's brand link on every page at 1280 px (168), the map's five table cards and four links on `/partners/workspace` (36) | 0 |
| Editor fixtures, 64 scans | 58: the Data product page's Refresh button on 10 pages (40, `label-content-name-mismatch`); the state words (Built, Missing, Changed outside Krusgraph, Pending) and the Delete button on `n225/product.html` in the dark scheme (18, `color-contrast`) | 0 |
| Live editor, 29 scans | 28: the dry run's data flow boxes (22, `label-content-name-mismatch`), the Refresh button (4), the Built state words at 1280 px dark (2, `color-contrast`) | 22, all the dry run's data flow boxes, left to U1; 0 after U1 (PR #247) |

The workload's own harness run (`workload/scripts/e2e/run.js`, WB8) used axe-core 4.10.2 from
`workload/Workload/package.json` and reported 0 findings on the same states; 4.14.0 finds more under the same tags.
Contrast on the site was already clean (G1's fixes): axe found no `color-contrast` violation on any site page.

## Fixed in A11Y1

- **The brand link** (`fabric_backend/pages.py`, every page's header): its name was "Krusgraph home" while it shows
  "krusgraph For Microsoft Fabric." Now "Krusgraph, for Microsoft Fabric, home", with a space between the wordmark and the
  tagline (not drawn: the two sit in a flex column) so the shown words read as words (WCAG 2.5.3, label in name).
- **The map's table cards** (`fabric_backend/static/site.js`, `Graph`): a card's `aria-label` replaced the column names it
  shows. The card is now named by its content: the table name first, then the key, rule and field count as visually
  hidden text, so a voice-control user can say what they see.
- **The map's links**: the name now starts with the text the link shows (its ends, such as "many — 1", and its rule chip),
  then the sentence ("orders.customer_id points at customers.customer_id, rule R1, …"); it is renamed whenever the layout
  changes those ends. A space text node sits between the two SVG texts so they read apart.
- **The Data product page's Refresh button** (`workload/.../DataProductView.tsx`): its name "Read Fabric again" did not
  contain "Refresh". Now "Refresh, read Fabric again" (the unit test and `run.js` flow 11 use the new name).
- **The Data product page's state colours**: the dark scheme set light status colours (#6ccb5f, #ff99a4, #fce100,
  #d6d6d6) while the rows took Fluent's light background tokens, so in Fabric's light theme with a browser in dark mode
  the state words were light on light. The colours now follow Fluent's status tokens
  (`colorStatusSuccessForeground1`, `colorStatusDangerForeground1`, `colorStatusWarningForeground2`,
  `colorNeutralForeground2`) like the rest of the page, with the old values as fallbacks. `tests/fixtures/n198/` and
  `n225/product.html` were regenerated (`N198_WRITE=1 N225_WRITE=1 npm test`).

## Left open

| Finding | Where | Why not now | Owner |
| --- | --- | --- | --- |
| The live editor check is not in CI | `tests/a11y1_editor_axe.js` | CI's `test` job does not install the workload's 728 packages, and installing them in the middle of that job would race other tests that look at `workload/Workload/node_modules`. Adding the check to the `workload` job (which runs `npm ci`) needs Playwright there, a change to `.github/workflows/ci.yml`, which a round may not merge (`needs-gustav`) | the maintainer |
| `workload/scripts/e2e/run.js` flows 3 and 4 failed on `main` ("unexpected review summary", "check result missing"): the expected sentences were older than the editor. Not an accessibility finding; seen while running the harness | `run.js` | U2 | both pass in U2's run of 1 December 2026 (flow 4 now opens Decide, where the evidence is) |

The one narrow exclusion that stays: in the live editor, Fluent UI's focus guards (`[data-tabster-dummy]`, `<i tabindex=0
aria-hidden>` at the edges of tab lists and toolbars, for arrow keys) are left out of the scan and counted, as WB8 did in
`run.js`; axe reports them as `aria-hidden-focus`. The data flow boxes A11Y1 left to U1 were fixed there (each box's name starts with its visible text,
`dataFlow.boxLabel`), so there is no other exception: the test fails on any finding. The site and the fixture pages have
no exclusion.

## The audit of 25 December 2026

Round A11Y1 of 25 December 2026 looked again at eleven pages, by hand-written checks in Chromium and with axe-core
4.14.0 from disk: `/`, `/docs`, the concept pages "How relationships are inferred" and "A worked example" (with
SITEIMG1's three sketches), the answers pages `bridge-table-many-to-many`, `merge-gives-duplicates` and
`total-is-not-the-sum-of-the-rows`, `/privacy`, `/accessibility`, `/support` and `/scores`. Each was opened at 1280 and
390 px, light and dark (by the system's colour scheme, and by the theme button's stored choice against the system's).
`/app` was not looked at: locally it answers with a redirect to Microsoft's sign-in, as it does for a visitor who is not
signed in, and the pages behind the sign-in need a work account.

| Looked at | How | Found |
| --- | --- | --- |
| Contrast | axe-core's `color-contrast` in both themes; the fills of the text in the three sketches computed against their own backgrounds (the sketches keep a light background in the dark theme) | nothing. axe-core cannot decide the text over the film posters and the gradient behind `/support`'s kicker; those were read by eye only |
| Alt text | every `img` has an `alt`, every drawn figure that is not hidden has a name; the sketches' alt texts say what is drawn | nothing |
| Heading order | one `h1`, no skipped level | nothing on the eleven pages. Elsewhere, see below |
| Landmarks | one `main`, a header and a footer, every `nav` named | nothing |
| Focus order and a visible focus | Tab through every stop: the skip link first, then in reading order, each with a 3 px outline (#5B4A9E on light, #CFC4F0 on dark) | nothing |
| Link names | no empty name, no "here" or "read more" | nothing. Two names lead to two addresses: "Use with Lovable" (the footer's page and the docs page) and "Why Krusgraph" on `/docs` |
| Language | `lang="en"` and a title of its own on every page | nothing |
| 200 % zoom | a 640 px viewport (a 1280 px window at 200 %) and 320 px (WCAG 1.4.10), then the text spacing of 1.4.12 | no sideways scroll, no clipped text. The header stays at the top (80 px), a third of a 256 px high window |
| Reduced motion | `prefers-reduced-motion: reduce`: running animations, transitions, smooth scrolling, a playing film | nothing moves. Without the setting the home page's first film starts by itself, muted, with a Pause button (below) |
| WCAG 2.2 AA rules (`wcag22aa`), which the check that runs with every change does not include | axe-core on the eleven pages, then on all 165 addresses of that check | `target-size` (2.5.8): the "On this page" links beside a docs page were 19 px high and stacked, on 22 docs pages at 1280 px, "A worked example" among them |

### Fixed

- **The "On this page" links** (`fabric_backend/static/site.css`, `.docs-otp a`): each link is now a block with 2 px of
  padding above and below, 26 px high for one line. After the change axe-core's WCAG 2.2 AA rules find nothing on any
  page of the site. `tests/test_a11y1.py` keeps this and what the audit found in order: alt texts and figure names,
  heading levels, one `main` and named navigation, a language and a title, names on links and buttons, captions and no
  `autoplay` attribute on films (read from the served HTML); and in Chromium (`tests/a11y1_audit.js`) the WCAG 2.2 AA
  rules, the height of the links, a visible focus indicator on every Tab stop, no sideways scroll at 640 and 320 px and
  nothing moving under reduced motion.

### Left for the maintainer

| Finding | Where | Why not in this round |
| --- | --- | --- |
| A film's heading is an `h3` directly under the page's `h1` (axe-core's `heading-order`, a best practice, not a WCAG rule) | seven docs pages, among them "The short version" and "Use with Lovable" (`pages.docs_film_html`, `mig_film_html`, `guide_film_html`) | the level depends on where the film sits in the text, and three tests pin the `h3`; not among the audited pages. Fixed in HEAD2 (below) |
| "Main links" is an `h4` under an `h2` | `/sources/salesforce`, `/sources/dynamics365`, `/sources/sap` (`sources_page.py`) | not among the audited pages. Fixed in A11Y2 (below) |
| A section and the table inside it are landmarks with one name (`landmark-unique`, a best practice) | `/choose`, the four `/sources/…` pages | not among the audited pages. Fixed in A11Y2 (below) |
| The connector address on the home page is a `pre` with an `aria-label` and no role (axe-core cannot decide `aria-prohibited-attr`) | `home.html` | a test pins the markup; a screen reader test would say whether the name is read. Fixed in A11Y2 (below): the `pre` has `role="group"` |
| The check that runs with every change does not include the WCAG 2.2 AA rules | `tests/a11y1_site_axe.js`, `TAGS` | adding `wcag22aa` there passes today, but `/accessibility` describes that check as WCAG 2.0 and 2.1, and that page is the maintainer's |
| Two link names with two addresses each | the footer and the docs menu | the footer is the maintainer's |

### What `/accessibility` says, and what the audit saw

The statement was not changed in this round. Where it and the audit differ:

| The statement says | The audit saw |
| --- | --- |
| "last updated 15 November 2026" | the text has a paragraph that begins "Since 30 November 2026"; the date in `legal.ACCESSIBILITY_UPDATED` did not follow |
| "The overview film has English captions and plays only when you start it." | on the home page that film starts by itself, muted and looping, unless the system asks for reduced motion (`site.js`, n196); it has controls, a Pause button and captions. The site also has many more films than one, all with a captions track |
| Known gap: the data flow boxes of the editor's dry run have names that do not start with the words they show | fixed in U1 (above, "Left open"); the gap is still listed |
| "Our aim is the WCAG 2.2 level AA standard", and the check of 15 November used the 2.2 rules | the check with every change runs the 2.0 and 2.1 rules, as the statement's next paragraph says; a 2.2 finding (target size) had come in since and is fixed here |
| The sign-in pages under `/oauth` and `/marketplace` are named as not checked | `/app` and the pages behind its sign-in are not checked either, and are not named |
| "every page of this site … at 375 and 1280 pixels" | holds: 165 addresses, 660 scans, no finding under the 2.0 and 2.1 rules on 25 December 2026 |

Not done in this round either: a test with a screen reader, a magnifier or voice control; the films' audio description;
contrast of text drawn inside pictures other than the three sketches.

## The second audit of 25 December 2026

Round A11Y2 ran axe-core 4.14.1 (in a scratch folder, for the audit) on `/`, `/check`, `/pricing`, `/trust`,
`/use-cases`, `/blog`, `/start`, `/mcp/connect`, `/docs`, "A worked example", "How relationships are inferred", the
answers page `why-is-my-power-bi-total-doubled` and "One plan, five Fabric pieces", and then on every address of the
sitemap and `/mcp/connect`: 174 addresses. Each was opened three ways: light at 1280 px, dark at 1280 px (the system's
colour scheme and the theme button's `data-theme` on `<html>`, both) and light at 390 px. The site ran with client
registration on, as production does: `/mcp/connect` exists only then, and the connector address on `/start` is longer.
The check with every change (`tests/test_a11y1_axe.py`) runs with it off, which is how the first finding got past it.

| | Before | After A11Y2 |
| --- | --- | --- |
| The 13 pages, 39 scans, WCAG 2.0 and 2.1 A and AA rules | 1 violation, serious (`scrollable-region-focusable`, `/start` at 390 px) | 0 |
| All 174 addresses, 522 scans, the same rules | 1 (the same one) | 0 |
| All 174 addresses, best practice `heading-order` | 42 (14 pages) | 30 (10 docs pages: a film's `h3`, below); 0 after HEAD2 |
| All 174 addresses, best practice `landmark-unique` | 18 (`/choose`, the four `/sources/…` pages) | 0 |
| All 174 addresses, `aria-prohibited-attr` that axe-core could not decide | 9 (`/`, `/partners`, `/partners/workspace`) | 0 |

Contrast: axe-core found no `color-contrast` violation in either theme. For the text it could not decide (behind the
sticky header, over the docs menu, inside figures) the round computed each text colour against the nearest solid
background on 18 pages, light, dark and at 390 px: nothing under 4.5:1 (3:1 for large text).
Tab reached the skip link first on each of the 13 pages, and every stop the pass reached had an outline.

### Fixed

- **The connector address on `/start`** (`site.css`, `.copy-row pre`): with registration on, the address is wider than
  a 390 px screen and scrolled sideways in a `pre` that Tab does not reach. It wraps now. The home page's row stays on
  one line; it takes focus, as before.
- **A name on an element with no role**: the home page's connector address (`home.html`) and the "Pilot steps" row on
  `/partners` and `/partners/workspace` are `role="group"`, a role that may have a name.
- **Two landmarks with one name**: on `/choose` and the four `/sources/…` pages the scrolling table is named "Table: …"
  where it had the name of the section around it (`offering.py`, `sources_page.py`).
- **Skipped heading levels**: a step on `/mcp/connect` is an `h3` under its panel's `h2` (`connect_guide.py`; `/start`
  keeps the `h4` under its `h3`), and "Main links" and "Traps" on three `/sources/…` pages are `h3`. They are drawn as
  before (`.cg-step-h`, `.src-mod h3`).

`tests/test_a11y2_axe.py` pins this from the served HTML with registration off and on (no name on an element whose
role does not allow one, landmark names, heading levels, one `h1`, the language, the skip link, alt texts, labels on
fields), and opens `/`, `/check`, `/start` and `/mcp/connect` in Chromium with registration on, light, dark and at
390 px, with the pinned axe-core 4.14.0 (`tests/a11y2_axe.js`): no serious or critical violation, and today none at all.

On 27 December 2026 (queue item 175) the browser half of that test opens every page the site serves instead of the four:
every address of the served `/sitemap.xml` (169 on that day: the public pages, the blog and the docs' sub-pages),
`/check` with the sample drawn (with and without the guide), `/mcp/connect` and the page for an unknown address (404),
each light and dark at 1280 px (the theme button's `data-theme` and the system's colour scheme, both) and light at
390 px, with client registration on. A serious or critical violation on any page fails; the four key pages still fail
on anything. The first run, 519 scans, found no violation of any impact, so nothing was changed in the templates or
`site.css`. The check with every change above (`tests/test_a11y1_axe.py`, 375 and 1280 px, the system's colour scheme,
registration off) is unchanged.

### Not changed

- The brand colours and the primary button's colour: no finding needed them. The dark text on the coral button
  measures 6.0:1 (7.2:1 in the dark theme).
- A film's heading was an `h3` directly under the page's `h1` on ten docs pages (`heading-order`, a best practice, not
  a WCAG rule), and A11Y2 left it. Round HEAD2 (25 December 2026) changed it: the level follows where the film sits
  (`fabric_backend/heading_order.py`), an `h2` directly under the `h1` and an `h3` inside a section, as on "Videos".
  `site.css` sets by class what `h2` and `h3` set differently, and full-page screenshots of four docs pages at 1280
  and 390 px were the same before and after, pixel for pixel. The same 522 scans then found no `heading-order`.
  `tests/test_head2_heading_order.py` reads every docs page with client registration off and on.
- The text over the gradient at the top of `/check` and over the film posters: axe-core cannot decide it and the
  round's own pass cannot either; read by eye only, as before.
- `/accessibility`, the accessibility row on `/trust`, and the check with every change, which still runs with client
  registration off.
- Not done: a screen reader, a magnifier or voice control; `/app` behind its sign-in.

## Films on the site (DV1)

Every film on the site is a native `<video>` with visible controls, no autoplay, `preload="none"` (only the poster loads
before a play), a poster and an English WebVTT captions track; the films' captions are also burned into the picture, so
the track is offered in the player's menu, not on by default. The docs page Videos (`/docs/get-started/videos`) gives
each tutorial and Krusgraph for Fabric film its length, its captions file and a transcript in a closed `<details>`.
`tests/test_dv1_videos_browser.py` checks at 390 and 1280 px that nothing scrolls sideways, nothing loads from another host
or plays before a play, Tab reaches every player in reading order and the transcript opens from the keyboard; axe-core
covers the page through the sitemap. Not checked: audio description of what the picture shows beyond the spoken words.
The two films on "Krusgraph for migration" (`/docs/concepts/krusgraph-for-migration`, round MIGDOCS1) have no captions
burned in, so their English track is on by default, and each player is followed by its transcript, open, read from the track
(`tests/test_migdocs1_migration_page.py`).

## What was not checked

- **A manual pass with a screen reader** (NVDA, JAWS, VoiceOver, TalkBack), a magnifier or voice control, on the site or
  the editor. Nobody who uses assistive technology has tested either.
- **The editor in Fabric's own themes and frame**: the harness and the fixtures use Fluent's light theme in a plain page;
  Fabric's dark theme, high contrast, its iframe and its own controls around the editor were not scanned.
- **The site's interactive states** beyond a page load and the sample check: the "Try a demo" chat after its first steps,
  a map after a click (the side panel, Accept in the demo), the use-case pages' steps, the cookie panel opened (G1's
  browser test covers its keyboard use).
- **Pages outside the sitemap**: `/oauth/*` and `/marketplace/*` sign-in and approval pages, `/mascots`, the
  `/workload/attestation` page, the generated Rayfin app (checked by `tests/test_n189_rayfin_design.py` with its own
  axe-core).
- **The screenshot harness** `workload/scripts/screens/` (its fixtures are generated, not kept).
- Rules axe-core has for WCAG 2.2 only, AAA and best practices; reflow at 400 % zoom and text spacing, which axe does not
  test. Automated rules cannot judge whether alt text, names and headings make sense.
