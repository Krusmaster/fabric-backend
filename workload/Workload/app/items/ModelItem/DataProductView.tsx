/**
 * n198: the Data product page (productWords.ts has its words and rules; fabric_backend/product_life.py its engine).
 * Native elements and its own CSS (PRODUCT_CSS, Fluent's tokens with light and dark fallbacks), so the same component
 * renders inside Fabric and, for the browser tests, on its own (dataProductPage.test.ts writes the rendered states to
 * tests/fixtures/n198/, which tests/test_n198_browser.py opens at 375 and 1280 px, light and dark, by keyboard).
 * Colour is never the only signal: every state has its word and a mark. Every action is a button in the tab order.
 */
import { adoptedLine, failedLine, ownerLine, ownerShown } from "./ed3Product";
import React, { useState } from "react";
import { BuildCard } from "./engineClient";
import { itemTypeLabel } from "./createWords";
import { KIND_TYPE } from "./fabricIcons";
import { ModelDiffList } from "./ModelDiffList";
import { TypeName } from "./itemIcons";
import { ArchiveReceipt, OutputsDefinition, ReviewFile } from "./ModelItemDefinition";
import { AboutRequest, aboutContract, aboutShown } from "./aboutProduct";
import { AboutProductSection } from "./AboutProductSection";
import {
  KEEPS_DATA, LeftoversAnswer, OWNER_WHY, OutOfDate, Person, ProductRow, RetireAnswer, STATE, StatusAnswer, healthWords, lastRunWords,
  leftoverWords, otherPlanRows, outOfDateSummary, ownerWords, planOf, planWords, removedLabel, resultWords, rowsOf, splitRemoved, summary,
  SHORTCUTS_HEADING, SHORTCUTS_WHY, shortcutRows, typedNameOk,
} from "./productWords";
import { SaveStatus, savedWords } from "./saveState";
import { SinceLastPanel } from "./SinceLastPanel";
import { SinceShown } from "./sinceLast";

/** F1: how many people and groups Fabric lists with a role in the workspace; one is "1 person or group has". */
export function roleLine(n: number): string {
  return n === 1 ? "1 person or group has a role in this workspace." : `${n} people and groups have a role in this workspace.`;
}

// A11Y1: the state colours follow Fluent's status tokens like the rest of the page, so a browser in dark mode inside
// Fabric's light theme keeps dark text on the light rows (axe-core color-contrast); the literal colours are the fallbacks
export const PRODUCT_CSS = `
.kg-dp{--kg-fg:var(--colorNeutralForeground1,#1f1f1f);--kg-fg2:var(--colorNeutralForeground2,#424242);
--kg-bg:var(--colorNeutralBackground1,#ffffff);--kg-bg2:var(--colorNeutralBackground2,#f5f5f5);
--kg-line:var(--colorNeutralStroke1,#c7c7c7);--kg-brand:var(--colorBrandBackground,#0f6cbd);--kg-on-brand:var(--colorNeutralForegroundOnBrand,#ffffff);
--kg-ok:var(--colorStatusSuccessForeground1,#0e700e);--kg-bad:var(--colorStatusDangerForeground1,#b10e1c);--kg-warn:var(--colorStatusWarningForeground2,#8a3707);--kg-wait:var(--colorNeutralForeground2,#3b3a39);--kg-focus:var(--colorStrokeFocus2,#000000);
color:var(--kg-fg);background:var(--kg-bg);font-family:var(--fontFamilyBase,"Segoe UI",system-ui,sans-serif);font-size:14px;line-height:1.45;
box-sizing:border-box;max-width:960px;padding:16px;overflow-wrap:anywhere}
@media (prefers-color-scheme:dark){.kg-dp{--kg-fg:var(--colorNeutralForeground1,#f0f0f0);--kg-fg2:var(--colorNeutralForeground2,#d6d6d6);
--kg-bg:var(--colorNeutralBackground1,#1f1f1f);--kg-bg2:var(--colorNeutralBackground2,#2b2b2b);--kg-line:var(--colorNeutralStroke1,#666666);
--kg-brand:var(--colorBrandBackground,#115ea3);--kg-ok:var(--colorStatusSuccessForeground1,#6ccb5f);--kg-bad:var(--colorStatusDangerForeground1,#ff99a4);--kg-warn:var(--colorStatusWarningForeground2,#fce100);--kg-wait:var(--colorNeutralForeground2,#d6d6d6);--kg-focus:var(--colorStrokeFocus2,#ffffff)}}
.kg-dp *{box-sizing:border-box}
.kg-dp h2{font-size:20px;margin:0 0 4px}.kg-dp h3{font-size:16px;margin:0 0 8px}
.kg-dp section{border-top:1px solid var(--kg-line);padding:12px 0;margin:0}
.kg-dp p{margin:4px 0}.kg-dp .kg-dp-muted{color:var(--kg-fg2)}
.kg-dp ul{list-style:none;margin:8px 0;padding:0}
.kg-dp li.kg-dp-row{display:flex;flex-wrap:wrap;gap:4px 12px;align-items:baseline;padding:8px;border:1px solid var(--kg-line);border-radius:4px;margin:0 0 8px;background:var(--kg-bg2)}
.kg-dp .kg-dp-state{font-weight:600}
.kg-dp .kg-dp-mark{display:inline-block;min-width:1.4em;text-align:center;border-radius:3px;margin-right:4px;font-weight:700}
.kg-dp .tone-ok{color:var(--kg-ok)}.kg-dp .tone-bad{color:var(--kg-bad)}.kg-dp .tone-warn{color:var(--kg-warn)}
.kg-dp .tone-wait,.kg-dp .tone-off{color:var(--kg-wait)}
.kg-dp .kg-dp-name{font-weight:600}.kg-dp .kg-dp-why{flex-basis:100%;color:var(--kg-fg2)}
.kg-dp .kg-dp-actions{display:flex;flex-wrap:wrap;gap:8px;margin:8px 0}
.kg-dp button{font:inherit;min-height:32px;padding:4px 12px;border-radius:4px;border:1px solid var(--kg-line);background:var(--kg-bg);color:var(--kg-fg);cursor:pointer}
.kg-dp button.kg-dp-primary{background:var(--kg-brand);border-color:var(--kg-brand);color:var(--kg-on-brand)}
.kg-dp button.kg-dp-small{padding:2px 10px}
.kg-dp button.kg-dp-danger{border-color:var(--kg-bad);color:var(--kg-bad);background:var(--kg-bg)}
.kg-dp button:disabled{opacity:.55;cursor:not-allowed}
.kg-dp button:focus-visible,.kg-dp input:focus-visible,.kg-dp select:focus-visible,.kg-dp summary:focus-visible{outline:2px solid var(--kg-focus);outline-offset:2px}
.kg-dp label{display:inline-flex;gap:6px;align-items:center}
.kg-dp .krusgraph-item-title{display:inline-flex;align-items:center;gap:6px;align-self:center}
.kg-dp .krusgraph-item-icon{width:20px;height:20px;flex:none}
.kg-dp input[type=text]{font:inherit;min-height:32px;padding:4px 8px;border:1px solid var(--kg-line);border-radius:4px;background:var(--kg-bg);color:var(--kg-fg);width:100%;max-width:360px}
.kg-dp .kg-dp-field{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:8px 0}
.kg-dp .kg-dp-field>label{display:block;flex-basis:100%;font-weight:600}
.kg-dp .kg-dp-note{border-left:4px solid var(--kg-warn);padding:4px 8px;background:var(--kg-bg2);margin:8px 0}
.kg-dp .kg-dp-sr{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}
.kg-dp .kg-dp-facts{display:grid;grid-template-columns:minmax(0,1fr);gap:2px}
@media (min-width:640px){.kg-dp .kg-dp-facts{grid-template-columns:minmax(0,1fr) minmax(0,1fr)}}
.kg-dp .kg-dp-saved{display:flex;gap:6px;align-items:baseline;font-weight:600;margin:4px 0 8px}
.kg-dp details summary{cursor:pointer;min-height:32px;padding:4px 0}
@media (max-width:600px),(pointer:coarse){.kg-dp{padding:12px}
.kg-dp button,.kg-dp input[type=text],.kg-dp details summary{min-height:44px}
.kg-dp label{min-height:44px;display:flex;align-items:center}.kg-dp input[type=checkbox]{width:24px;height:24px}
.kg-dp .kg-dp-actions button,.kg-dp .kg-dp-field button{flex:1 1 100%}
.kg-dp input[type=text]{max-width:none}}
`;

export interface DataProductProps {
  productName: string;
  outputs: OutputsDefinition;
  /** the engine's states; absent until Fabric has been read */
  status?: StatusAnswer;
  /** n200's health in words (productWords.healthWords) */
  health?: string;
  /** what is running now, in words (the buttons wait) */
  busy?: string;
  /** n223: the editor's wait for the current step (OntoWait: Onto, the step, the slow line, the offer); the busy words
   * stand alone when it is absent (the static renders of the browser tests) */
  waiting?: React.ReactNode;
  /** a problem to say in one line (the engine's error and hint) */
  problem?: string;
  updates?: OutOfDate[];
  retire?: RetireAnswer;
  leftovers?: LeftoversAnswer;
  onRefresh?: () => void;
  onOpen?: (row: ProductRow) => void;
  onOwner?: (name: string) => void;
  /** DPO1: the review the About section's contract is read from, and its save */
  review?: ReviewFile;
  onAbout?: (fields: AboutRequest) => void;
  onCheckUpdates?: () => void;
  onUpdate?: (card: BuildCard) => void;
  onNewName?: (card: BuildCard) => void;
  /** a dry run (no confirm) or the real call (confirm from that dry run, typed for Delete from Fabric) */
  onRetire?: (scope: "soft" | "delete", ids: string[] | null, opts: { leftovers?: boolean; confirm?: string; typed?: string }) => void;
  /** ARCH1: Archive (ids, or null for the whole data product) or Restore (receipts); a dry run without confirm */
  onArchive?: (scope: "archive" | "restore", what: { ids?: string[] | null; receipts?: ArchiveReceipt[] }, opts: { confirm?: string; typed?: string }) => void;
  onFindLeftovers?: () => void;
  onAdopt?: (id: string) => void;
  /** ED3: what was found by the plan marker and added without asking, said once */
  adopted?: string[];
  /** ED3: Fix and finish on the result (ED2's one action for what a Create did not build) */
  onFixAndFinish?: () => void;
  /** ED3: one button in place of the health instructions */
  onCheckHealth?: () => void;
  /** n225: the data product's plan (productWords.planOf, with the review's plan); derived from outputs when absent */
  plan?: string;
  /** n225: whether this list is saved in the item in Fabric; Save again when it is not */
  saved?: SaveStatus;
  onSaveAgain?: () => void;
  /** the typed name and the chosen rows, for a rendering of a given moment (tests); the page keeps its own otherwise */
  initialTyped?: string;
  initialChosen?: string[];
  /** CS1: what has changed since the saved plan (sinceLast.ts); its button is a dry run of the update (onCheckUpdates) */
  sinceLast?: SinceShown;
}

export function DataProductView(props: DataProductProps) {
  const plan = props.plan ?? planOf(props.outputs);
  const rows = rowsOf(props.outputs, props.status, plan);
  const others = otherPlanRows(props.outputs, props.status, plan);
  const split = splitRemoved(rows);
  const saved = savedWords(props.saved);
  const [chosen, setChosen] = useState<string[]>(props.initialChosen ?? []);
  const [typed, setTyped] = useState(props.initialTyped ?? "");
  // ED3: filled: the saved owner, else the signed-in person by default (ED2's rule); saved only when changed
  const [owner, setOwner] = useState(ownerShown(props.outputs.product?.owner, props.status?.you).owner);
  const busy = !!props.busy;
  const people: Person[] = props.status?.people ?? [];
  // n225: with nothing chosen, Retire is this data product's: its plan's items, never those of another plan
  const ids = chosen.length ? chosen : others.length ? rows.filter((x) => x.id && x.state !== "removed").map((x) => x.id!) : null;
  const toggle = (id: string) => setChosen((c) => (c.includes(id) ? c.filter((x) => x !== id) : [...c, id]));
  const r = props.retire;
  const archiveOn = !!props.status?.archive;
  const archived: ArchiveReceipt[] = props.outputs.archived ?? [];
  const deletable = chosen.length ? chosen : rows.filter((x) => x.id && x.state !== "removed");
  return (
    <div className="kg-dp" aria-busy={busy}>
      <style>{PRODUCT_CSS}</style>
      <h2>Data product: {props.productName}</h2>
      <div className="kg-dp-facts">
        <p>{ownerLine(props.outputs.product?.owner, props.status?.you) ?? ownerWords(props.outputs.product)}</p>
        <p>{props.health ?? healthWords(undefined)}
          {props.onCheckHealth && /not checked yet/i.test(String(props.health ?? healthWords(undefined))) && (
            <> <button type="button" className="kg-dp-small" onClick={() => props.onCheckHealth?.()} disabled={busy}>Check health now</button></>
          )}
        </p>
        <p>{lastRunWords(props.outputs)}</p>
        <p>{planWords(props.outputs, plan)}</p>
      </div>
      {props.busy && props.waiting ? props.waiting
        : <p className="kg-dp-muted" aria-live="polite">{props.busy ? `${props.busy}` : summary(rows)}</p>}
      {props.problem && <p className="kg-dp-note" role="alert">{props.problem}</p>}
      {adoptedLine(props.adopted ?? []) && <p className="kg-dp-note" role="status">{adoptedLine(props.adopted ?? [])}</p>}
      {props.sinceLast && <SinceLastPanel since={props.sinceLast} busy={busy} onDryRunUpdate={props.onCheckUpdates} />}
      {/* ED3: read when the page opens and after every action; this small button is the manual refresh. A11Y1: its name
          starts with the word it shows (WCAG 2.5.3, label in name) */}
      <div className="kg-dp-actions">
        <button type="button" className="kg-dp-small" onClick={() => props.onRefresh?.()} disabled={busy}
          aria-label="Refresh, read Fabric again">Refresh</button>
      </div>

      <section aria-labelledby="kg-dp-owner">
        <h3 id="kg-dp-owner">Owner</h3>
        <div className="kg-dp-field">
          <label htmlFor="kg-dp-owner-input">The person or group who answers for this data product</label>
          <input id="kg-dp-owner-input" type="text" list="kg-dp-people" value={owner} autoComplete="off"
            onChange={(e) => setOwner(e.target.value)} placeholder={people.length ? "Start typing a name" : "A name or an e-mail address"} />
          <datalist id="kg-dp-people">
            {people.map((p) => <option key={`${p.type}:${p.name}:${p.upn ?? ""}`} value={p.upn ? `${p.name} (${p.upn})` : p.name}>{`${p.name}, ${p.type === "Group" ? "group" : p.role ?? "person"}`}</option>)}
          </datalist>
          <button type="button" onClick={() => props.onOwner?.(owner)} disabled={busy || owner.trim() === (props.outputs.product?.owner ?? "")}>Save owner</button>
          {props.status?.you && <button type="button" onClick={() => { setOwner(props.status!.you!); props.onOwner?.(props.status!.you!); }} disabled={busy}>Me ({props.status.you})</button>}
        </div>
        <p>{OWNER_WHY}</p>
        <p className="kg-dp-muted">{people.length ? roleLine(people.length) : "Kept in this item (outputs.json)."}</p>
      </section>

      {aboutShown(props.status?.about, props.outputs) && (
        <AboutProductSection about={props.outputs.about} owner={props.outputs.product?.owner ?? null}
          contract={aboutContract(props.review)} busy={busy} onSave={props.onAbout} />
      )}

      <section aria-labelledby="kg-dp-items">
        <h3 id="kg-dp-items">Items</h3>
        <p className="kg-dp-saved" data-saved={props.saved?.state ?? "loaded"} aria-live="polite">
          <span className={`kg-dp-mark tone-${saved.tone}`} aria-hidden="true">{saved.mark}</span><span>{saved.words}</span>
        </p>
        {props.saved?.state === "failed" && (
          <div className="kg-dp-actions"><button type="button" className="kg-dp-primary" onClick={() => props.onSaveAgain?.()} disabled={busy}>Save again</button></div>
        )}
        <p className="kg-dp-muted">{plan ? `Every item plan ${plan} built, from every Create of this item.` : "Every item this item's Creates built."}</p>
        <ItemRows rows={split.live} chosen={chosen} toggle={toggle} busy={busy} onOpen={props.onOpen} onFix={props.onFixAndFinish} />
        {/* W4: what Retire deleted is folded away, closed by default; the live items stay at full weight above */}
        {split.removed.length > 0 && (
          <details data-removed="">
            <summary>{removedLabel(split.removed.length)}</summary>
            <p className="kg-dp-muted">Deleted from Fabric by Retire; kept here as a record of what this data product had.</p>
            <ItemRows rows={split.removed} chosen={chosen} toggle={toggle} busy={busy} onOpen={props.onOpen} />
          </details>
        )}
        {others.length > 0 && (
          <details data-other-plans="">
            <summary>{others.length} item(s) this item built from another plan: not part of this data product</summary>
            <ItemRows rows={others} chosen={chosen} toggle={toggle} busy={busy} onOpen={props.onOpen} />
          </details>
        )}
      </section>

      {/* MLF: the schema shortcuts the product reads (round MLB2), read-only: no action, Retire never touches one */}
      {shortcutRows(props.outputs).length > 0 && (
        <section aria-labelledby="kg-dp-shortcuts" data-shortcuts="">
          <h3 id="kg-dp-shortcuts">{SHORTCUTS_HEADING}</h3>
          <p className="kg-dp-muted">{SHORTCUTS_WHY}</p>
          <ul>
            {shortcutRows(props.outputs).map((x) => (
              <li key={x.key} className="kg-dp-row" data-shortcut={x.name}>
                <span className="kg-dp-name">{x.from}</span>
                <span aria-hidden="true">→</span><span className="kg-dp-sr">points into</span>
                <span>{x.to}</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section aria-labelledby="kg-dp-update">
        <h3 id="kg-dp-update">Update</h3>
        <p>Counts the rows again and makes a dry run of every output: what is out of date, with Update (a dry run first, then your confirmation) or a new name. Nothing is written until you confirm.</p>
        <div className="kg-dp-actions">
          <button type="button" className="kg-dp-primary" onClick={() => props.onCheckUpdates?.()} disabled={busy}>Check against the rows again</button>
        </div>
        {props.updates && (
          <>
            <p aria-live="polite">{outOfDateSummary(props.updates)}</p>
            <ul>
              {props.updates.map((u) => (
                <li key={u.output} className="kg-dp-row" data-update={u.kind}>
                  <span className={`kg-dp-state tone-${u.kind === "up_to_date" ? "ok" : u.kind === "differs" ? "warn" : "bad"}`}>
                    <span className="kg-dp-mark" aria-hidden="true">{u.kind === "up_to_date" ? "✓" : u.kind === "differs" ? "!" : "?"}</span>
                    {u.kind === "up_to_date" ? "Up to date" : u.kind === "differs" ? "Out of date" : u.kind === "missing" ? "Not in the workspace" : "Not checked"}
                  </span>
                  <span>{u.label}</span><span className="kg-dp-name">{u.name}</span>
                  <span className="kg-dp-why">{u.words}</span>
                  {u.diff && <ModelDiffList diff={u.diff} name={u.name} />}
                  {u.actions.length > 0 && (
                    <span className="kg-dp-actions">
                      {u.actions.includes("update") && <button type="button" onClick={() => props.onUpdate?.(u.card)} disabled={busy}>Update {u.name}: see the dry run</button>}
                      {u.actions.includes("confirm_update") && <button type="button" className="kg-dp-primary" onClick={() => props.onUpdate?.(u.card)} disabled={busy}>Update {u.name} in Fabric</button>}
                      {u.actions.includes("new_name") && <button type="button" onClick={() => props.onNewName?.(u.card)} disabled={busy}>Build {u.name} under a new name</button>}
                    </span>
                  )}
                </li>
              ))}
            </ul>
          </>
        )}
      </section>

      <section aria-labelledby="kg-dp-retire">
        <h3 id="kg-dp-retire">Retire</h3>
        <p>{chosen.length ? `${chosen.length} item(s) chosen above.` : "No item chosen above: Retire applies to the whole data product."} {KEEPS_DATA}</p>
        <div className="kg-dp-actions">
          <button type="button" onClick={() => props.onRetire?.("soft", ids, {})} disabled={busy || !deletable.length}>1. Turn off: see what stops</button>
          {archiveOn && <button type="button" onClick={() => props.onArchive?.("archive", { ids }, {})} disabled={busy || !deletable.length}>2. Archive: see the dry run</button>}
          <button type="button" className="kg-dp-danger" onClick={() => props.onRetire?.("delete", ids, {})} disabled={busy || !deletable.length}>{archiveOn ? "3." : "2."} Delete from Fabric: see the dry run</button>
        </div>
        {archiveOn && <p className="kg-dp-muted">Archive saves each item's definition, moves it into the folder _Archive in this workspace and switches its schedules off. Nothing is deleted, and Restore puts it back.</p>}
        {archiveOn && archived.length > 0 && (
          <ul aria-label="Archived items">{archived.map((a) => <li key={a.receipt_id} className="kg-dp-row">
            <TypeName type={a.item.type} text={itemTypeLabel(a.item.type)} /><span className="kg-dp-name">{a.item.name}</span>
            <span className="kg-dp-why">Archived {a.at.slice(0, 10)}{a.by ? ` by ${a.by}` : ""}</span>
            <button type="button" disabled={busy} onClick={() => props.onArchive?.("restore", { receipts: [a] }, {})}>Restore {a.item.name}: see the dry run</button></li>)}</ul>
        )}
        {r && <RetirePanel r={r} typed={typed} setTyped={setTyped} busy={busy} productName={props.productName} onRetire={props.onRetire} onArchive={props.onArchive} archived={archived} />}
      </section>

      <section aria-labelledby="kg-dp-left">
        <h3 id="kg-dp-left">Clean up leftovers</h3>
        <p>Items in this workspace that carry Krusgraph's plan marker but that no Krusgraph item lists, such as one Fabric finished after a Create stopped waiting.</p>
        <div className="kg-dp-actions">
          <button type="button" onClick={() => props.onFindLeftovers?.()} disabled={busy}>Look for leftovers</button>
        </div>
        {props.leftovers && (
          <>
            {props.leftovers.unread_models.length > 0 && (
              <p className="kg-dp-note">Another Krusgraph item ({props.leftovers.unread_models.join(", ")}) could not be read, so nothing below can be deleted from here.</p>
            )}
            <p aria-live="polite">{props.leftovers.leftovers.length ? `${props.leftovers.leftovers.length} leftover(s) found.` : "No leftovers: every item with Krusgraph's marker belongs to a Krusgraph item."}</p>
            <ul>
              {props.leftovers.leftovers.map((x) => (
                <li key={x.id} className="kg-dp-row" data-leftover={x.id}>
                  <span className="kg-dp-state tone-warn"><span className="kg-dp-mark" aria-hidden="true">!</span>Leftover</span>
                  <span className="kg-dp-why">{leftoverWords(x)}</span>
                  {!x.adopt_ok && x.adopt_why && <span className="kg-dp-why">{x.adopt_why}</span>}
                  {!x.delete_ok && x.why && <span className="kg-dp-why">{x.why}</span>}
                  <span className="kg-dp-actions">
                    <button type="button" onClick={() => props.onAdopt?.(x.id)} disabled={busy || !x.adopt_ok}>Adopt {x.name} into this data product</button>
                    <button type="button" className="kg-dp-danger" onClick={() => props.onRetire?.("delete", [x.id], { leftovers: true })} disabled={busy || !x.delete_ok}>Delete {x.name}: see the dry run</button>
                  </span>
                </li>
              ))}
            </ul>
          </>
        )}
      </section>
    </div>
  );
}

/** ED3: Fabric's own message for a failed row, behind one Details button (a button, so the keyboard reaches it like
 * every other control). */
function FailedDetails(props: { text: string }) {
  const [open, setOpen] = useState(false);
  return (
    <span className="kg-dp-why">
      <button type="button" aria-expanded={open} onClick={() => setOpen((o) => !o)}>{open ? "Hide details" : "Details"}</button>
      {open && <span> {props.text}</span>}
    </span>
  );
}

function ItemRows(props: { rows: ProductRow[]; chosen: string[]; toggle: (id: string) => void; busy: boolean; onOpen?: (row: ProductRow) => void; onFix?: () => void }) {
  const { chosen, toggle, busy } = props;
  const failed = props.rows.filter((x) => x.state === "failed");
  return (
    <ul>
      {props.rows.map((x) => {
        const s = STATE[x.state];
        const f = x.state === "failed" ? failedLine(x) : undefined;
        return (
          <li key={x.key} className="kg-dp-row" data-state={x.state}>
            <span className={`kg-dp-state tone-${s.tone}`}><span className="kg-dp-mark" aria-hidden="true">{s.mark}</span>{s.label}</span>
            <TypeName type={x.type || KIND_TYPE[x.output ?? ""]} text={x.typeLabel} />
            <span className="kg-dp-name">{x.name}</span>
            {/* ED3: a failed row: one line and ED2's one action; Fabric's message under Details */}
            {f ? (
              <>
                <span className="kg-dp-why">{f.line}</span>
                {f.details && <FailedDetails text={f.details} />}
                {props.onFix && failed[0]?.key === x.key && (
                  <span className="kg-dp-actions"><button type="button" className="kg-dp-primary" onClick={() => props.onFix?.()} disabled={busy}>
                    {`Fix and finish (${failed.length} not built)`}</button></span>
                )}
              </>
            ) : x.why && <span className="kg-dp-why">{x.why}</span>}
            {(x.openable && x.id) || (x.id && x.state !== "removed") ? (
              <span className="kg-dp-actions">
                {x.openable && x.id && <button type="button" className="kg-dp-open" onClick={() => props.onOpen?.(x)}>Open in Fabric<span className="kg-dp-sr">: {x.name}</span><span className="kg-dp-sr"> (opens a new tab)</span></button>}
                {x.id && x.state !== "removed" && (
                  <label><input type="checkbox" checked={chosen.includes(x.id)} onChange={() => toggle(x.id!)} disabled={busy} />Choose {x.name} for Retire</label>
                )}
              </span>
            ) : null}
          </li>
        );
      })}
    </ul>
  );
}

function RetirePanel(props: { r: RetireAnswer; typed: string; setTyped: (s: string) => void; busy: boolean; productName: string;
  onRetire?: DataProductProps["onRetire"]; onArchive?: DataProductProps["onArchive"]; archived?: ArchiveReceipt[] }) {
  const { r } = props;
  if (r.scope === "archive" || r.scope === "restore") return <ArchivePanel {...props} />;
  const ok = typedNameOk(props.typed, props.productName);
  const ids = r.items?.map((x) => x.id) ?? null;
  return (
    <div role="region" aria-label={r.dry_run ? "Dry run" : "Result"} className="kg-dp-panel">
      <p><strong>{r.dry_run ? "Dry run: nothing has been changed yet." : "Done."}</strong> {r.words}</p>
      {r.scope === "soft" && r.steps && r.steps.length > 0 && (
        <ul>{r.steps.map((s, i) => <li key={i} className="kg-dp-row"><span className="kg-dp-name">{s.name}</span><span className="kg-dp-why">{s.words}</span>
          {s.result && <span className="kg-dp-why">{resultWords(s as { result: string; why?: string })}</span>}</li>)}</ul>
      )}
      {r.scope === "delete" && r.dry_run && r.items && r.items.length > 0 && (
        <ul aria-label="These items would be deleted">{r.items.map((x) => <li key={x.id} className="kg-dp-row"><span className="kg-dp-state tone-bad"><span className="kg-dp-mark" aria-hidden="true">✕</span>Would be deleted</span><TypeName type={x.type} text={itemTypeLabel(x.type, x.output ?? undefined)} /><span className="kg-dp-name">{x.name}</span></li>)}</ul>
      )}
      {r.results && (
        <ul aria-label="Result per item">{r.results.map((x) => <li key={x.id} className="kg-dp-row" data-result={x.result}>
          <span className={`kg-dp-state tone-${x.result === "failed" ? "bad" : "ok"}`}><span className="kg-dp-mark" aria-hidden="true">{x.result === "failed" ? "✕" : "✓"}</span>{resultWords(x)}</span>
          <TypeName type={x.type} text={itemTypeLabel(x.type)} /><span className="kg-dp-name">{x.name}</span></li>)}</ul>
      )}
      {r.refused.length > 0 && (
        <ul aria-label="Left alone">{r.refused.map((x) => <li key={x.id} className="kg-dp-row"><span className="kg-dp-state tone-off"><span className="kg-dp-mark" aria-hidden="true">–</span>Left alone</span><span className="kg-dp-name">{x.name ?? x.id}</span><span className="kg-dp-why">{x.why}</span></li>)}</ul>
      )}
      {r.dry_run && r.confirm && r.scope === "soft" && (
        <div className="kg-dp-actions">
          <button type="button" className="kg-dp-primary" disabled={props.busy} onClick={() => props.onRetire?.("soft", ids ?? (r.steps ?? []).map((s) => s.id), { confirm: r.confirm! })}>Turn these off now</button>
        </div>
      )}
      {r.dry_run && r.confirm && r.scope === "delete" && (
        <div className="kg-dp-field">
          <label htmlFor="kg-dp-typed">Type the data product's name, {props.productName}, to delete {r.items?.length ?? 0} item(s) from Fabric</label>
          <input id="kg-dp-typed" type="text" value={props.typed} autoComplete="off" onChange={(e) => props.setTyped(e.target.value)} aria-describedby="kg-dp-typed-help" />
          <span id="kg-dp-typed-help" className="kg-dp-muted">{ok ? "The name matches." : "Delete stays off until the name matches exactly."}</span>
          <button type="button" className="kg-dp-danger" disabled={props.busy || !ok}
            onClick={() => props.onRetire?.("delete", ids, { leftovers: r.leftovers, confirm: r.confirm!, typed: props.typed })}>
            Delete {r.items?.length ?? 0} item(s) from Fabric
          </button>
        </div>
      )}
      <p className="kg-dp-muted">{r.keeps}</p>
    </div>
  );
}

/** ARCH1: the dry run and the result of Archive or Restore (archive.py): each item's steps, a typed confirm, the result. */
function ArchivePanel(props: { r: RetireAnswer; typed: string; setTyped: (s: string) => void; busy: boolean; productName: string;
  onArchive?: DataProductProps["onArchive"]; archived?: ArchiveReceipt[] }) {
  const { r } = props;
  const ok = typedNameOk(props.typed, props.productName);
  const verb = r.scope === "archive" ? "Archive" : "Restore";
  const stepIds = (r.steps ?? []).map((s) => s.id);
  const what = r.scope === "archive" ? { ids: stepIds } : { receipts: (props.archived ?? []).filter((a) => stepIds.includes(a.item.id)) };
  return (
    <div role="region" aria-label={r.dry_run ? "Dry run" : "Result"} className="kg-dp-panel">
      <p><strong>{r.dry_run ? "Dry run: nothing has been changed yet." : "Done."}</strong> {r.words}</p>
      {r.dry_run && r.steps && r.steps.length > 0 && (
        <ul aria-label={`These items would be ${r.scope === "archive" ? "archived" : "restored"}`}>{r.steps.map((s) => <li key={s.id} className="kg-dp-row">
          <TypeName type={s.type} text={itemTypeLabel(s.type)} /><span className="kg-dp-name">{s.name}</span><span className="kg-dp-why">{s.words}</span></li>)}</ul>
      )}
      {r.results && (
        <ul aria-label="Result per item">{r.results.map((x) => <li key={x.id} className="kg-dp-row" data-result={x.result}>
          <span className={`kg-dp-state tone-${x.result === "archived" || x.result === "restored" ? "ok" : "bad"}`}><span className="kg-dp-mark" aria-hidden="true">{x.result === "archived" || x.result === "restored" ? "✓" : "✕"}</span>{resultWords(x)}</span>
          <TypeName type={x.type} text={itemTypeLabel(x.type)} /><span className="kg-dp-name">{x.name}</span></li>)}</ul>
      )}
      {r.refused.length > 0 && (
        <ul aria-label="Left alone">{r.refused.map((x, i) => <li key={`${x.id}-${i}`} className="kg-dp-row"><span className="kg-dp-state tone-off"><span className="kg-dp-mark" aria-hidden="true">–</span>Left alone</span><span className="kg-dp-name">{x.name ?? x.id}</span><span className="kg-dp-why">{x.why}</span></li>)}</ul>
      )}
      {r.dry_run && r.confirm && (
        <div className="kg-dp-field">
          <label htmlFor="kg-dp-typed-arc">Type the data product's name, {props.productName}, to {verb.toLowerCase()} {r.steps?.length ?? 0} item(s)</label>
          <input id="kg-dp-typed-arc" type="text" value={props.typed} autoComplete="off" onChange={(e) => props.setTyped(e.target.value)} />
          <button type="button" className="kg-dp-primary" disabled={props.busy || !ok}
            onClick={() => props.onArchive?.(r.scope as "archive" | "restore", what, { confirm: r.confirm!, typed: props.typed })}>
            {verb} {r.steps?.length ?? 0} item(s) now
          </button>
        </div>
      )}
      {r.preview && <p className="kg-dp-muted">{r.preview}</p>}
      <p className="kg-dp-muted">{r.keeps}</p>
    </div>
  );
}
