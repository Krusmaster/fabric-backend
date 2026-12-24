/**
 * n198: the Data product page (docs/LIFECYCLE-DESIGN.md section 6, its first slice; docs/FABRIC-IQ-AT-SCALE.md
 * section 8). After Create, and on reopening an item with outputs, the item shows what Krusgraph built as one data
 * product: its name, its owner (picked from the workspace's people, kept in outputs.json), every item with its type and
 * state, Open in Fabric, the pipeline's last run, the plan id and, when n200's health route answers, its health.
 * From here: Check against the rows again (what is out of date, with the Update path), Retire (turn off what Krusgraph
 * scheduled, then Delete from Fabric with a dry run and the data product's name typed) and Clean up leftovers.
 *
 * Pure functions, no React, so productWords.test.ts runs them. The engine's side is fabric_backend/product_life.py.
 */
import { BuildCard } from "./engineClient";
import { ArchiveReceipt, CreatedItem, OutputsDefinition, ProductDefinition, RemovedItem } from "./ModelItemDefinition";
import { itemTypeLabel, readLastCreate } from "./createWords";
import { DiffShown, diffShown } from "./modelDiff";

export type ItemState = "built" | "pending" | "failed" | "changed_outside" | "missing" | "removed";

/** The state in words, a mark that is not a colour, and the tone (colour is never the only signal). */
export const STATE: Record<ItemState, { label: string; mark: string; tone: "ok" | "wait" | "bad" | "warn" | "off" }> = {
  built: { label: "Built", mark: "✓", tone: "ok" },
  pending: { label: "Pending", mark: "…", tone: "wait" },
  failed: { label: "Failed", mark: "✕", tone: "bad" },
  changed_outside: { label: "Changed outside Krusgraph", mark: "!", tone: "warn" },
  missing: { label: "Missing", mark: "?", tone: "bad" },
  removed: { label: "Removed", mark: "–", tone: "off" },
};

export const NOT_CHECKED = "Health: not checked yet";
export const NO_OWNER = "Nobody is the owner yet. Pick a person or a group with a role in this workspace.";
export const KEEPS_DATA =
  "Krusgraph never deletes a lakehouse, a warehouse, a table or a view's data, and never an item this data product did not build.";

/** One item of the data product as the page shows it. */
export interface ProductRow {
  key: string;
  id?: string;
  type: string;
  typeLabel: string;
  name: string;
  workspace?: string;
  output?: string;
  state: ItemState;
  /** why it has this state, in plain words (empty for built) */
  why: string;
  /** removed: when and by whom */
  removed?: { at: string; by: string };
  /** an id Fabric can open */
  openable: boolean;
}

/** The engine's status answer (POST /workload/v1/product, action status). */
export interface StatusAnswer {
  items: { id: string | null; type: string; name: string; workspace?: string | null; output?: string | null; state: ItemState; why: string }[];
  you?: string;
  people?: Person[] | null;
  /** ARCH1: the server offers Archive (KRUSGRAPH_ARCHIVE) */
  archive?: boolean;
  /** DPO1: the server offers About this data product (KRUSGRAPH_DPO1); absent otherwise */
  about?: boolean;
}

export interface Person {
  name: string;
  type: "User" | "Group";
  role?: string;
  upn?: string;
}

/** n225: why the owner matters, in one sentence (the founder: keep the owner, but say why). */
export const OWNER_WHY = "The owner is the person people ask when a number in this data product looks wrong, and who decides on "
  + "Update and Retire.";

/** n225: the data product's plan: the plan of the latest Create (outputs.json's plan, recorded by every Create since
 * n225), else the product's, else the review's (the plan the next Create sends), else the newest plan mark of a built
 * item. undefined when none is known. */
export function planOf(outputs: OutputsDefinition, reviewPlan?: string | null): string | undefined {
  const marks = outputs.created.map((c) => c.plan?.plan_id).filter((x): x is string => !!x);
  return outputs.plan?.plan_id || outputs.product?.plan?.plan_id || reviewPlan || marks[marks.length - 1] || undefined;
}

/** n225: the plan line: its id and the Create that recorded it. */
export function planWords(outputs: OutputsDefinition, plan: string | undefined): string {
  if (!plan) return "Plan id: not recorded yet. The next Create records it.";
  const at = outputs.plan?.plan_id === plan ? outputs.plan.at : outputs.product?.plan?.plan_id === plan ? outputs.product.built_at : undefined;
  return `Plan id: ${plan}` + (at ? ` (the plan of the Create of ${dayOf(at)})` : "") + ".";
}

/** n225: does this item belong to the plan? An item without a plan mark (built before n180) belongs to no plan. */
function ofPlan(c: CreatedItem, plan: string | undefined): boolean {
  return plan === undefined || c.plan?.plan_id === plan;
}

export const NO_ID_SAVED = "The latest Create built it, but this item has no id saved for it. Look for leftovers below finds it "
  + "by Krusgraph's plan marker, and Adopt adds it here.";

/** The rows of the page: outputs.json alone (status undefined: Fabric not read yet), or with the engine's states.
 * n225: with a plan, only what that plan built (old and new Creates alike); otherPlanRows lists the rest apart. The
 * outputs the latest Create built that have no saved item are listed too (NO_ID_SAVED), never dropped. */
export function rowsOf(outputs: OutputsDefinition, status?: StatusAnswer, plan?: string): ProductRow[] {
  const rows: ProductRow[] = [];
  const removed = outputs.removed ?? [];
  const gone = new Set(removed.map((r) => r.id));
  const live = outputs.created.filter((c) => c.id && !gone.has(c.id) && ofPlan(c, plan));
  const said = new Map((status?.items ?? []).filter((s) => s.id).map((s) => [s.id as string, s]));
  for (const c of live) {
    const s = said.get(c.id);
    const state: ItemState = s?.state && s.state in STATE ? s.state : "built";
    rows.push({
      key: c.id, id: c.id, type: c.type, typeLabel: itemTypeLabel(c.type, c.output), name: c.name, workspace: c.workspace, output: c.output,
      state, why: s ? s.why : status ? "" : "As this item recorded it; Fabric has not been read yet.", openable: state !== "missing",
    });
  }
  const made = new Set(live.map((c) => `${c.type}:${c.name.toLowerCase()}`));
  for (const p of outputs.pending ?? []) {
    if (made.has(`${p.type}:${p.name.toLowerCase()}`)) continue;
    rows.push({ key: `pending:${p.type}:${p.name}`, type: p.type, typeLabel: itemTypeLabel(p.type, p.output), name: p.name, output: p.output,
      state: "pending", why: "A Create sent it and has not seen it finish. Reopening the item or Try again adopts it once Fabric has made it.",
      openable: false });
    made.add(`${p.type}:${p.name.toLowerCase()}`);
  }
  const last = readLastCreate(outputs.last_create);
  const builtOutputs = new Set(live.map((c) => c.output).filter(Boolean));
  for (const o of last?.outputs ?? []) {
    if ((o.state !== "failed" && o.state !== "lost") || builtOutputs.has(o.output)) continue;
    if (rows.some((r) => r.output === o.output && r.state === "pending")) continue;
    rows.push({ key: `failed:${o.output}`, type: "", typeLabel: o.label, name: o.name, output: o.output, state: "failed",
      why: o.reason ? o.reason : o.state === "lost" ? "The last Create got no answer for it." : "The last Create did not build it.", openable: false });
  }
  if (last && plan !== undefined) {
    const have = new Set(rows.map((r) => r.output).filter(Boolean));
    // W1 (the founder's Data product step, 23 November 2026): the pipeline writes the silver and gold notebooks itself and
    // records them with output "pipeline", so "Gold views demo_lh_gold" was listed as "no id saved" while its id was
    // saved (and Update showed it up to date, and Look for leftovers found none). An item saved under that name counts.
    const named = new Set(rows.filter((r) => r.id).map((r) => r.name.toLowerCase()));
    for (const o of last.outputs) {
      if ((o.state !== "created" && o.state !== "todo") || have.has(o.output) || named.has(o.name.toLowerCase())) continue;
      rows.push({ key: `unsaved:${o.output}`, type: "", typeLabel: o.label, name: o.name, output: o.output, state: "built",
        why: NO_ID_SAVED, openable: false });
    }
  }
  for (const r of removed) {
    rows.push({ key: `removed:${r.id}`, id: r.id, type: r.type, typeLabel: itemTypeLabel(r.type, r.output), name: r.name, workspace: r.workspace,
      output: r.output, state: "removed", why: `Deleted from Fabric on ${dayOf(r.removed_at)}${r.by ? ` by ${r.by}` : ""}.`,
      removed: { at: r.removed_at, by: r.by }, openable: false });
  }
  return rows;
}

/** n225: items this Krusgraph item built from another plan (or with no plan recorded): listed apart, never mixed in. */
export function otherPlanRows(outputs: OutputsDefinition, status: StatusAnswer | undefined, plan: string | undefined): ProductRow[] {
  if (plan === undefined) return [];
  const gone = new Set((outputs.removed ?? []).map((r) => r.id));
  const said = new Map((status?.items ?? []).filter((s) => s.id).map((s) => [s.id as string, s]));
  return outputs.created.filter((c) => c.id && !gone.has(c.id) && !ofPlan(c, plan)).map((c) => {
    const s = said.get(c.id);
    const state: ItemState = s?.state && s.state in STATE ? s.state : "built";
    return { key: `other:${c.id}`, id: c.id, type: c.type, typeLabel: itemTypeLabel(c.type, c.output), name: c.name, workspace: c.workspace,
      output: c.output, state, why: c.plan?.plan_id ? `Built from another plan (${c.plan.plan_id}).` : "Built before plans were recorded.",
      openable: state !== "missing" };
  });
}

export function dayOf(iso: string | undefined): string {
  if (!iso) return "an unknown day";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toISOString().slice(0, 16).replace("T", " ") + " UTC";
}

/** W4 (the founder's tenant test, 24 November 2026): items Retire deleted are a record, not part of the live list. Manage lists
 * the live items at full weight and the removed ones folded under "Removed (n)", closed by default. */
export function splitRemoved(rows: ProductRow[]): { live: ProductRow[]; removed: ProductRow[] } {
  return { live: rows.filter((r) => r.state !== "removed"), removed: rows.filter((r) => r.state === "removed") };
}

export function removedLabel(n: number): string {
  return `Removed (${n})`;
}

/** "3 built, 1 missing, 1 changed outside Krusgraph": the counts in words, in a fixed order. */
export function summary(rows: ProductRow[]): string {
  const order: ItemState[] = ["built", "pending", "failed", "changed_outside", "missing", "removed"];
  const parts = order.map((s) => [s, rows.filter((r) => r.state === s).length] as const).filter(([, n]) => n > 0)
    .map(([s, n]) => `${n} ${STATE[s].label.charAt(0).toLowerCase()}${STATE[s].label.slice(1)}`);
  return parts.length ? parts.join(", ") : "No items yet: Create builds them.";
}

/** The pipeline's last run, from outputs.json's pipeline_jobs (n185/n197 job polling). */
/** WB10 (the founder's live test, 18 Nov 2026, #62): said when this data product has no pipeline at all. */
export const NO_PIPELINE = "No pipeline built for this data product. The Data Factory card under Next steps builds one (a dry run first).";

export function lastRunWords(outputs: OutputsDefinition): string {
  const runs = outputs.pipeline_jobs?.runs ?? [];
  const r = runs[runs.length - 1];
  const hasPipeline = (outputs.created ?? []).some((c) => c.output === "pipeline" || c.type === "DataPipeline");
  if (!r && !hasPipeline) return NO_PIPELINE;
  if (!r) return "Last pipeline run: none recorded. Run once on the pipeline, or its schedule, starts one.";
  const st = r.status === "Succeeded" ? "succeeded" : r.status === "Failed" ? "failed" : r.status === "Running" ? "still running when last read"
    : r.status === "NotStarted" ? "did not start" : `status ${r.status}`;
  return `Last pipeline run: ${st}, ${r.pipeline}, started ${dayOf(r.started ?? r.at)}.`;
}

export function ownerWords(p: ProductDefinition | undefined): string {
  if (!p?.owner) return NO_OWNER;
  return `Owner: ${p.owner}` + (p.owner_set ? ` (chosen on ${dayOf(p.owner_set.at)}${p.owner_set.by ? ` by ${p.owner_set.by}` : ""})` : "") + ".";
}

/** n200's health answer, when that route exists; anything else is "not checked yet". */
export function healthWords(h: { word?: string; status?: string; words?: string; checked_at?: string } | undefined | null): string {
  const word = h?.word ?? h?.status;
  if (!h || !word) return NOT_CHECKED;
  const said = h.words ? h.words.charAt(0).toUpperCase() + h.words.slice(1) : "";       // n210: a sentence after the period
  return `Health: ${word}` + (said ? `. ${said}` : "") + (h.checked_at ? ` (checked ${dayOf(h.checked_at)})` : "");
}

/** n225: the health answer as the Data product page reads it (workload_api._with_word). */
export interface HealthAnswer {
  word?: string | null;
  status?: string | null;
  words?: string;
  checked_at?: string | null;
  run_id?: string | null;
  plan_id?: string | null;
}

/**
 * n225: the health line, never an old result shown as current. The founder's test of 12 November 2026 read "Health: red.
 * 7 failed in the latest run (checked 2026-11-11 19:23 UTC)" on the day after, for a Create that run had not seen. Now:
 * the run and its date are said; a result of another plan, or one older than this data product's latest Create, says
 * "not checked since this Create" first and then what that older run found.
 */
export function healthFor(h: HealthAnswer | undefined | null, plan: string | undefined, createdAt: string | undefined): string {
  const word = h?.word ?? h?.status;
  if (!h || !word || word === "not checked yet") return NOT_CHECKED + (createdAt ? " since this Create." : ".");
  const said = h.words ? h.words.charAt(0).toUpperCase() + h.words.slice(1) : "";
  const run = h.run_id ? `run ${h.run_id}` : "a run";
  const when = h.checked_at ? `checked ${dayOf(h.checked_at)}` : "date not recorded";
  const found = `${word}${said ? `. ${said}` : ""}`;
  if (plan && h.plan_id && h.plan_id !== plan) {
    return `Health: not checked since this Create. The latest health result is for another plan (${h.plan_id}), ${run}, ${when}: ${found}.`;
  }
  const t = (x: string | undefined | null) => (x ? new Date(x).getTime() : NaN);
  if (createdAt && h.checked_at && t(h.checked_at) < t(createdAt)) {
    return `Health: not checked since this Create (${dayOf(createdAt)}). The latest result is from ${run}, ${when}: ${found}.`;
  }
  return `Health: ${found} (${run}, ${when}).`;
}

/** n225: when this data product's latest Create was (the time its health is compared with). */
export function createdAtOf(outputs: OutputsDefinition): string | undefined {
  return readLastCreate(outputs.last_create)?.at ?? outputs.plan?.at ?? outputs.product?.built_at;
}

/** n225: the plan of a Create, into outputs.json (and into the stored product, so its health is read for this plan). */
export function withPlan(outputs: OutputsDefinition, plan: string | undefined, at: string): OutputsDefinition {
  if (!plan) return outputs;
  const p = outputs.product;
  return { ...outputs, plan: { plan_id: plan, at },
    ...(p ? { product: { ...p, plan: { ...(p.plan?.plan_id === plan ? p.plan : {}), plan_id: plan }, built_at: at } } : {}) };
}

// ------------------------------------------------------------------ owner, removals, adoptions into outputs.json -------

export function withOwner(outputs: OutputsDefinition, owner: string, by: string, at: string, fallbackName: string): OutputsDefinition {
  const p: ProductDefinition = outputs.product ?? { name: fallbackName, owner: null, plan: {}, items: [], domains: [] };
  const name = owner.trim().slice(0, 200);
  return { ...outputs, product: { ...p, owner: name || null, owner_note: name ? undefined : p.owner_note, owner_set: name ? { at, by } : undefined } };
}

/** The removals the engine reported, recorded: out of created and the product's items, into removed (when, by whom). */
export function withRemoved(outputs: OutputsDefinition, removed: RemovedItem[]): OutputsDefinition {
  if (!removed.length) return outputs;
  const ids = new Set(removed.map((r) => r.id));
  const was = outputs.removed ?? [];
  return {
    ...outputs,
    created: outputs.created.filter((c) => !ids.has(c.id)),
    removed: [...was.filter((r) => !ids.has(r.id)), ...removed],
    ...(outputs.product ? { product: { ...outputs.product, items: outputs.product.items.filter((c) => !ids.has(c.id)) } } : {}),
  };
}

/** Adopted leftovers into created (and the product's items), each with when and by whom. */
export function withAdopted(outputs: OutputsDefinition, adopted: CreatedItem[]): OutputsDefinition {
  const have = new Set(outputs.created.map((c) => c.id));
  const add = adopted.filter((a) => a.id && !have.has(a.id));
  if (!add.length) return outputs;
  return {
    ...outputs,
    created: [...outputs.created, ...add],
    ...(outputs.product ? { product: { ...outputs.product, items: [...outputs.product.items, ...add] } } : {}),
  };
}

// ------------------------------------------------------------------ Update: what is out of date --------------------

export interface OutOfDate {
  output: string;
  label: string;
  name: string;
  /** up_to_date: built from this plan; differs: built from another plan; missing: Create would build it; stopped: the
   * dry run refused it */
  kind: "up_to_date" | "differs" | "missing" | "stopped";
  words: string;
  /** what the person can do: Update (a dry run, then confirm_update) or a new name (an App, a report) */
  actions: ("update" | "confirm_update" | "new_name")[];
  card: BuildCard;
  /** SD1: a semantic model's Update dry run: what it would add, change and remove in the live model */
  diff?: DiffShown;
}

/** The dry run's cards after Check against the rows again, as the page lists them. */
export function outOfDate(cards: BuildCard[]): OutOfDate[] {
  return cards.map((c): OutOfDate => {
    const base = { output: c.output, label: c.label, name: c.name, card: c };
    if (c.refusal || c.answer?.error) {
      const r = c.refusal ?? c.answer;
      return { ...base, kind: "stopped", words: [r?.error, r?.hint].filter(Boolean).join(" "), actions: [] };
    }
    if (c.confirm_update) {
      const diff = diffShown(c.answer);                     // SD1: the model's diff, listed under the row
      return { ...base, kind: "differs", words: `${c.built_from?.words ?? "built from another plan"}. ` +
        (diff ? "The Update's dry run, compared with the model in Fabric, is below; nothing was written yet." : "The Update's dry run is above; nothing was written yet."),
        actions: ["confirm_update"], ...(diff ? { diff } : {}) };
    }
    if (c.built_from && c.choices?.length) {
      const inPlace = c.choices.includes("update");
      return { ...base, kind: "differs", words: `Out of date: ${c.built_from.words}.` + (inPlace ? "" :
        c.output === "rayfin_app" ? " An App is never updated in place: choose a new name to build a new one." :
          " It is never updated in place: choose a new name."), actions: inPlace ? ["update", "new_name"] : ["new_name"] };
    }
    if (c.already_built) return { ...base, kind: "up_to_date", words: "Up to date: built from this plan.", actions: [] };
    return { ...base, kind: "missing", words: "Not in the workspace: Create builds it again.", actions: [] };
  });
}

export function outOfDateSummary(list: OutOfDate[]): string {
  const n = (k: OutOfDate["kind"]) => list.filter((x) => x.kind === k).length;
  if (!list.length) return "";
  const parts = [`${n("up_to_date")} up to date`, `${n("differs")} out of date`];
  if (n("missing")) parts.push(`${n("missing")} not in the workspace`);
  if (n("stopped")) parts.push(`${n("stopped")} could not be checked`);
  return parts.join(", ") + ".";
}

// ------------------------------------------------------------------ Retire and leftovers ----------------------------

/** The typed confirmation: exactly the data product's name (spaces around it do not count). */
export function typedNameOk(typed: string, productName: string): boolean {
  return typed.trim() === productName.trim() && productName.trim() !== "";
}

export interface RetireAnswer {
  /** ARCH1: archive and restore answer in the same shape (archive.py) */
  scope: "soft" | "delete" | "archive" | "restore";
  leftovers: boolean;
  dry_run: boolean;
  product: string;
  words: string;
  keeps: string;
  confirm?: string | null;
  items?: { id: string; type: string; name: string; workspace: string; output?: string | null }[];
  steps?: { id: string; name: string; type: string; action?: "remove_schedule" | "manual"; words: string; result?: string; why?: string }[];
  refused: { id: string; name?: string; type?: string; why: string; gone?: boolean }[];
  results?: { id: string; name: string; type: string; result: "deleted" | "already_gone" | "failed" | "archived" | "partial" | "restored" | "mismatch"; why?: string }[];
  removed?: RemovedItem[];
  /** ARCH1: one receipt per archived item, kept in outputs.json's archived[] */
  receipts?: ArchiveReceipt[];
  /** ARCH1: the ids Restore put back and read back from Fabric */
  restored?: string[];
  /** ARCH1: Fabric's folders API is a preview, said with the dry run */
  preview?: string;
}

/** ARCH1: a receipt's saved definition is kept in this item only up to this size (characters of JSON); above it only
 * its digest is kept, and the receipt says so. */
export const RECEIPT_KEEP = 256 * 1024;

/** ARCH1: Archive's receipts into archived[] (a newer receipt of the same item replaces the older one). */
export function withArchived(outputs: OutputsDefinition, receipts: ArchiveReceipt[]): OutputsDefinition {
  if (!receipts.length) return outputs;
  const ids = new Set(receipts.map((r) => r.item.id));
  const kept = receipts.map((r) => (JSON.stringify(r).length > RECEIPT_KEEP ? { ...r, definition: undefined } : r));
  return { ...outputs, archived: [...(outputs.archived ?? []).filter((r) => !ids.has(r.item.id)), ...kept] };
}

/** ARCH1: the receipts of the items Restore put back, taken out of archived[]. */
export function withRestored(outputs: OutputsDefinition, ids: string[]): OutputsDefinition {
  if (!ids.length) return outputs;
  const gone = new Set(ids);
  return { ...outputs, archived: (outputs.archived ?? []).filter((r) => !gone.has(r.item.id)) };
}

export function resultWords(r: { result: string; why?: string }): string {
  if (r.result === "deleted") return "Deleted from Fabric";
  if (r.result === "already_gone") return "Already gone from Fabric";
  if (r.result === "done") return "Done";
  if (r.result === "manual") return "A step for you in Fabric";
  if (r.result === "archived") return "Archived: in _Archive, schedules off";
  if (r.result === "restored") return "Restored and read back from Fabric";
  if (r.result === "partial") return `Archived, but: ${r.why ?? "a schedule is still on"}`;
  if (r.result === "mismatch") return `Restored, but: ${r.why ?? "Fabric does not match the receipt"}`;
  return `Not deleted: ${r.why ?? "Fabric refused"}`;
}

export interface Leftover {
  id: string;
  type: string;
  name: string;
  workspace: string;
  plan_id: string;
  same_plan: boolean;
  adopt_ok: boolean;
  adopt_why: string;
  delete_ok: boolean;
  why: string;
}

export interface LeftoversAnswer {
  leftovers: Leftover[];
  unread_models: string[];
}

export function leftoverWords(x: Leftover): string {
  const plan = x.same_plan ? "built from this data product's plan" : `built from another plan (${x.plan_id})`;
  return `${itemTypeLabel(x.type)} ${x.name}: carries Krusgraph's plan marker, ${plan}, and no Krusgraph item lists it.`;
}

/** MLF: the schema shortcuts this data product reads (outputs.json's `shortcuts`, round MLB2), one row each, read-only.
 * `from` is the source as workspace / lakehouse / schema (its ids when an older record has no names); `to` the schema it
 * is in the product lakehouse. Nothing here reads Fabric: Verify what was built reads each one back. */
export interface ShortcutRow {
  key: string;
  name: string;
  from: string;
  to: string;
}

export const SHORTCUTS_HEADING = "Shortcuts it reads";
export const SHORTCUTS_WHY =
  "Schema shortcuts Create the shortcuts made in the product lakehouse: the data stays in its source. Retire leaves them alone; Krusgraph never deletes a shortcut.";

export function shortcutRows(outputs: OutputsDefinition): ShortcutRow[] {
  return (outputs.shortcuts ?? []).map((s) => {
    const t = s.target.oneLake;
    const from = s.source
      ? `${s.source.workspace} / ${s.source.lakehouse} / ${s.source.schema}`
      : `workspace ${t.workspaceId} / item ${t.itemId} / ${t.path.replace(/^\/?Tables\//i, "")}`;
    return { key: s.id, name: s.name, from, to: `schema ${s.name}` };
  });
}
