# Next-step chips in the /check demo (experimental)

Status: **experimental**, off by default. Round CHK1, 15 December 2026. No customer measurements exist for any part of it.

The guided demo on the synthetic shop sample, `/check?example=sample&guide=1`, is Onto's four steps over a check that
runs in the visitor's browser: how the tables connect, the total that doubles, the suggestion on `orders.ship_to_id`,
and on to Power BI or an app. While the switch `KRUSGRAPH_CHECK_CHIPS` is `1`, `true`, `yes` or `on` (read on every
request), it gains two things.

## Next-step chips (built, experimental)

Under the guide's Back and Next, two to four chips, chosen by the step on screen. A chip is a real button; it says its
own words as the visitor's message, and Onto's answer under it is copied from what the page already shows from the
engine's result. The script holds no count and no word about a key or a link of its own.

| Step | Chips | Onto's answer comes from |
| --- | --- | --- |
| How the tables connect | Check the keys, Explain this link | Each table's key and rule; the relationship the step marks; the engine's own step lines (keys, relationships, `validate_plan`) |
| The total that doubles | Ask Onto's question about the total | Ask Onto's own answer |
| The suggestion to decide on | Why is `<column>` unsure? (the column the engine names) | The suggestion's counts, what it means and the next step |
| Before the dry run, any step | Show what would be built | Opens the Power BI model draft, as the existing "Build a Power BI model" choice does |
| After the dry run, any step | Explain the semantic model, Try on my own tables | The model draft's own description; the card below |

Here the dry run is the Power BI model draft that `/check` makes in the browser: what would be built, nothing created.
`/check` has no data agent, so the prototype's chip "Ask the data agent" is not shown: a chip whose answer is not on
the page is not shown.

## A path to your own data (built, experimental)

Once the guided demo has shown the model draft, a card "Try this on your own tables" appears under it, with one line
and a link, "Sign in with Microsoft", to `/app`: the signed-in guided chat, with its own Microsoft sign-in. Nothing on
`/check` signs anyone in, and the card is hidden again when a new check starts. While `/app` is closed
(`KRUSGRAPH_APP_OPEN=off`), `/check` is as with the switch off.

## What stays the same

- With the switch off, `/check` and every other page and asset are byte for byte as before. The chips' two files are
  under `/static/chips/` and are the site's 404 while the switch is off; `pages.asset_version` hashes only the top-level
  static files, so it does not change (the pattern of `KRUSGRAPH_STUDIO_VIEW`, [STUDIO-VIEW.md](STUDIO-VIEW.md)).
- `/check`'s Content-Security-Policy is unchanged: no inline script, no new host, and the chips make no request.
- `deploy/azure_containerapp.py` does not carry the switch.

The code: `fabric_backend/check_chips.py`, `fabric_backend/static/chips/`. The tests: `tests/test_chk1_check_chips.py`
and `tests/chk1_chips_browser.js`.
