# Workload screenshots for the Marketplace listing

Round WL-D, 4 December 2026. The founder's guide for capturing the 1 to 5 screenshots of the Marketplace offer's
listing in Partner Center (`docs/PUBLISHING-READINESS.md`, stage 4: "1–5 screenshots PNG 1280×720 with captions").
Each shot is the Krusgraph editor (`Krusgraph.Modeler`, item type Model) open in Fabric, on synthetic data
only.

Nothing has been captured, uploaded or submitted by this round. Capturing needs a Fabric sign-in, so the founder does
it.

## 1. What every shot must be

- **PNG, exactly 1280 × 720 pixels.** Not 2560 × 1440 from a high-density screen, not cropped by hand (section 3).
- **Synthetic data only:** the synthetic shop sample, nothing else (section 2).
- **True:** the editor as it runs today in Fabric, unedited. No mock-up, no designed frame, no text added onto the
  picture. The one exception is in section 4 (the account picture), and only if a neutral account is not possible.
- **Light theme**, browser zoom 100%, the same window size and the same mascot setting (on or off) in all five shots.
- **No error or warning bars**, no "Reference for support" code, no spinner. Wait until the step has finished.

## 2. The synthetic data

Use the **synthetic shop sample** (`fabric_backend/seed.py`): seven tables (customers, categories, products,
addresses, orders, order_items, audit_log) with invented company names such as "Harbour Bikes" and "Fjord Outdoor".
It is the sample the design (`docs/WORKLOAD-UX-DESIGN.md` §4) and the live tests (`docs/LIVE-TEST.md`) use.

Load it once, in a Fabric notebook attached to the lakehouse (the lakehouse needs *Lakehouse schemas* turned on):

```python
%pip install git+https://github.com/Krusmaster/fabric-backend
from fabric_backend.seed import seed
seed(spark, schema="shop")
```

The notebook needs [Python 3.12 or later](NOTEBOOKS.md#use-the-library-in-a-notebook): Fabric Runtime 2.0, not 1.3.

The repository has other synthetic samples (the manufacturing sample `mill`, `docs/SAMPLE-MILL.md`; the SAP-shaped
samples `sap_sd` and `sap_mm`, `docs/SAMPLE-SAP.md`). Do not use the SAP-shaped ones for the listing: a picture with
SAP table names next to the offer can be read as a tie to SAP that does not exist. Keep all five shots on `shop`.

**Names that appear on screen.** Choose names that say nothing about anyone:

| What | Use | Never |
| --- | --- | --- |
| Workspace | `Krusgraph sample` (a workspace on a Fabric capacity, holding only the sample) | a workspace named after a company, a customer, a pilot, a person or a project |
| Lakehouse | `demo_lh` | |
| Schema | `shop` | |
| Krusgraph item | `shop_model` | |
| Data product | `shop` (the default from the schema) | |

Create a new, empty workspace for the shots if the existing demo workspace holds anything else; its item list may show
in a shot.

## 3. Getting exactly 1280 × 720

In Chrome or Edge, on the desktop:

1. Open Fabric (`https://app.fabric.microsoft.com`), signed in as the account of section 4, and open the item.
2. Set the browser zoom to 100% (Ctrl+0).
3. Open DevTools (F12), then the device toolbar (Ctrl+Shift+M).
4. In the toolbar: **Dimensions: Responsive**, width **1280**, height **720**. Open the toolbar's **⋮** menu → *Add
   device pixel ratio*, and set **DPR 1.0** (with DPR 2 the picture comes out 2560 × 1440).
5. Leave the page at that size for a few seconds so Fabric and the editor lay out again, then reload once (F5) if the
   editor was opened at another size.
6. Toolbar **⋮** → **Capture screenshot**. It saves a PNG of the 1280 × 720 viewport only, without the address bar
   (whose URL holds the workspace and item ids) and without DevTools.

Check the file before using it:

```bash
file krusgraph-1.png        # PNG image data, 1280 x 720, ...
```

On Windows: right-click the file → Properties → Details → Dimensions 1280 × 720. Anything else: capture again; do not
resize or crop.

Name the files `workload-1280-1.png` to `workload-1280-5.png`. Keep them outside the repository until the founder has
looked at each one (section 4's list); they can be added to `docs/screenshots/` afterwards.

## 4. What must never be visible

Look at each shot at full size before using it. None of these may show:

- **Tenant ids, workspace ids, item ids** or any other GUID. The device toolbar capture leaves out the address bar; do
  not open Fabric's *About*, item settings or the "Reference for support" line.
- **E-mail addresses and real names.** Fabric's header shows the signed-in account's picture or initials; its menu
  shows the name and address, so never open it. Sign in with an account whose display name says nothing about a person
  or a company, for example a test user named `Krusgraph Demo` in the publishing tenant. If that is not possible, the
  only edit allowed is a flat grey square over the account picture, nothing else.
- **The data product's owner.** The data product page (shot 5) has an *Owner* section whose *Me (…)* button shows the
  signed-in account's name. Do not choose an owner in the sample item, do not type in the owner field (its list shows
  people of the tenant), and frame shot 5 so the Owner section is out of view unless the account is the neutral one.
- **Workspace or item names that reveal anything** (section 2): no company, customer, pilot, person, employer or project
  names, in the breadcrumb, the item header or a list.
- **Notifications, trial banners or capacity messages** that name the tenant or the organisation. Dismiss them first.
- **Any other tab, window or desktop** (the capture takes the page only).
- **Real row values.** The shop sample has none; `sample_rows`-style row views are not part of these shots.

## 5. The five shots

Open the item `shop_model` in the workspace `Krusgraph sample` and go through the steps once. The step indicator at the
top of the canvas reads *Your data · Check · Decide · Dry run · Create* (`stepWords.ts`); each shot is one step.

### Shot 1. Your data

- **View:** the first step, *Choose a source* (`EmptyView`).
- **State:** the source `demo_lh` chosen, the schema `shop` selected, before *Find keys and relationships* is pressed.
- **Must be visible:** the step indicator with *Your data* current; the title *Choose a source*; the source button
  naming `demo_lh`; the schema
  `shop`; the primary button *Find keys and relationships*.
- **Must not be visible:** the self-check's answer if it names a tenant setting you have not turned on; a lakehouse
  picker listing other workspaces.
- **Caption (93):** Pick a lakehouse and schema: Krusgraph reads table and column names before anything is built.

### Shot 2. Check: the map

- **View:** *Check: the map* (`ReviewView`, the map part).
- **State:** after *Find keys and relationships* and the row check that follows it; the map tab open, Onto's sentence
  with the totals shown.
- **Must be visible:** the step indicator with *Check* current; the line `demo_lh / shop`; the three tiles (tables,
  keys, links); the *Map* tab with the seven tables and the lines between them.
- **Must not be visible:** an open tooltip covering the map; a failed count caused by a half-loaded sample (reload the
  sample if any count looks wrong).
- **Caption (79):** Suggested keys and links between your tables, shown on one map with the totals.

### Shot 3. Decide

- **View:** *Decide* (`ReviewView`, the decide part).
- **State:** after the check, before *Accept* is pressed, with the list of keys and relationships open
  (*Show the …, one by one*) so that a few rows with their check result are on screen.
- **Must be visible:** the step indicator with *Decide* current; the passed and failed totals; two or three rows, each
  with its rule (such as R1 or K5) and Accept and Reject.
- **Must not be visible:** rows scrolled half out of view at the top; an open "Show" section with a long text that hides
  the totals.
- **Caption (93):** Each key and relationship counted against the rows; you accept or reject what needs a person.

### Shot 4. Dry run

- **View:** *Dry run* (`PreviewView`).
- **State:** after *Accept*, the dry run finished, the Change drawer closed.
- **Must be visible:** the step indicator with *Dry run* current; the summary card with the number of outputs Create
  would make and its *Change* button; the first output cards with their state badges (*Would be created*); the
  primary button *Create …*.
- **Must not be visible:** a *Create is off* or permission bar (fix the cause first, or choose a state without it);
  the Change drawer.
- **Caption (86):** A dry run lists every item Create would make in your workspace before anything exists.

### Shot 5. The data product

- **View:** *Data product: shop* (`DataProductView`), reached after *Create*.
- **State:** every output created (creating them needs the workspace on a running capacity; they are ordinary Fabric
  items in `Krusgraph sample`); no owner chosen; nothing chosen for Retire.
- **Must be visible:** the items with their state and the *Update* section with *Check against the rows again*; the
  heading *Data product: shop* if it fits above them without the Owner section.
- **Must not be visible:** the *Owner* section with its *Me (…)* button (scroll down to *Items*), or any owner's name
  (section 4); a failed item; the *Clean up leftovers* list naming other items
  in the workspace.
- **Caption (89):** One data product page for the items built from the reviewed plan, with Update and Retire.

Fewer than five is allowed. If only three: shots 2, 4 and 5.

## 6. The captions

Each caption is at most 100 characters (the count is in brackets above), states what the person sees and gets, and
claims nothing the shot does not show. Do not add claims about speed, money, release stage, Microsoft approval or any
company relationship. If the editor's words change before the shots are taken, change the caption to match the
picture, not the other way round.

## 7. Checklist before upload

- [ ] Five (or fewer) PNG files, each `1280 x 720` by `file` or Properties.
- [ ] Every shot from the shop sample in `Krusgraph sample`; no other workspace in view.
- [ ] No GUID, e-mail address, personal name, owner, organisation name or notification in any shot.
- [ ] Same theme, zoom and mascot setting in all of them; no error, warning or spinner.
- [ ] Each caption at most 100 characters and true of its picture.
- [ ] The founder has looked at every file at full size.

Uploading them to the offer in Partner Center is the founder's step 8 in `docs/PUBLISHING-READINESS.md` and is not part
of this guide.
