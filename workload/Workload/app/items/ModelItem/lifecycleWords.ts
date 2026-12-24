/**
 * LC3 (21 December 2026): the words and the shapes of the item's Lifecycle tab (LifecycleView.tsx). The engine
 * (POST /workload/v1/lifecycle, fabric_backend/workload_api.run_lifecycle) answers with /app's own Lifecycle view
 * (guided_care.lifecycle_view): the same record, kept in the Files of the lakehouse with the health table
 * (docs/LIFECYCLE-DESIGN.md section 5.5). Nothing here calls Fabric; nothing here decides what a rule says.
 */

export type LifecycleAction =
  | "view" | "approve_preview" | "approve_confirm" | "approve_item" | "approve_state"
  | "reject" | "undo_preview" | "undo_confirm" | "versions";

export type ProposalState = "open" | "approved" | "rejected" | "undone";

export interface LifecycleConsent {
  error: string;
  hint?: string;
  scope: string;
  kind?: string;
  entra_steps?: string[];
}

/** Where the record is kept: in the lakehouse's Files ("fabric") or for this person and item only ("session"). */
export interface LifecycleWhere {
  stored: "fabric" | "session";
  line: string;
  words: string[];
  lakehouse?: string;
  consent?: LifecycleConsent;
  /** LC3: entries read from the record's earlier key (the workspace's name, round LC2) */
  old?: string;
  tried?: string;
}

export interface ProposalRow {
  id: string;
  rule: string;
  class: string;
  object: string;
  severity?: string;
  severity_words?: string;
  what: string;
  state: ProposalState;
  state_words: string;
  current: boolean;
  evidence: string;
  policy?: string;
  can: ("approve" | "reject" | "undo")[];
  fabric_says?: string;
  fix_words?: string;
  person?: string;
  note?: string;
  decided?: { at?: string; who?: string; reason?: string; kind?: string };
  change?: string;
  held?: string[];
}

export interface LogRow {
  id: string;
  at: string;
  when: string;
  who: string;
  kind: "approve" | "reject" | "undo";
  what: string;
  rules: string[];
  objects: string[];
  reason: string;
  notebooks: string[];
  held?: string[];
  held_word?: string;
  failed?: string[];
  kept?: string;
}

export interface VersionRow {
  id: string;
  kind: "before" | "after";
  at: string;
  approval: string;
  notebooks: string[];
  label: string;
}

export interface NotebookDiff {
  name: string;
  state: "none" | "only" | "same" | "changes" | "gone";
  words: string;
  diff?: string;
  added?: number;
  removed?: number;
  cut?: string;
  changed_since?: string;
}

export interface LifecycleAnswer {
  stage: "lifecycle" | "undo_done";
  title: string;
  header?: string;
  product: { id: string; name: string; from: string; source: string };
  where: LifecycleWhere;
  proposals: ProposalRow[];
  versions: VersionRow[];
  log: LogRow[];
  counts: Record<ProposalState, number>;
  note: string;
  can_approve?: boolean;
  approve_words?: string;
  report?: { say?: string };
  done?: string;
}

export interface ApproveDryRun {
  stage: "dry_run";
  token: string;
  say: string;
  header?: string;
  reason_needed?: string;
  target?: { line?: string };
  items: { kind: string; name: string; label?: string; badge?: string; words?: string; action?: string }[];
  creates: { kind: string; name: string; label: string }[];
  care?: { title: string; lines: string[]; after?: string; record?: string; also?: string };
}

export interface UndoDryRun {
  stage: "undo_preview";
  change: string;
  token?: string;
  items: string[];
  notebooks: NotebookDiff[];
  rules: string[];
  approved: string;
  note: string;
  say: string;
}

export interface VersionsAnswer {
  stage: "versions";
  from: string;
  to: string;
  notebooks: NotebookDiff[];
  note: string;
}

/** The promise, in view at every step of the tab. */
export const NOTHING_UNTIL_CONFIRM = "Nothing is written to Fabric until you confirm.";
export const REASON_NEEDED = "Say why: the reason is kept with the decision.";
export const TAB_TITLE = "Lifecycle";

/** "1 open, 2 approved, 0 rejected, 1 undone" (every state said, so a zero is never read as "not checked"). */
export function countsLine(c: Partial<Record<ProposalState, number>> | undefined): string {
  const n = (s: ProposalState) => c?.[s] ?? 0;
  return `${n("open")} open, ${n("approved")} approved, ${n("rejected")} rejected, ${n("undone")} undone`;
}

/** Whether a reason is given: one non-blank line. */
export function hasReason(text: string | undefined): boolean {
  return !!text && text.trim().length > 0;
}

/** The names a confirm sends back: exactly the ones the dry run said it writes. */
export function approveNames(d: ApproveDryRun | undefined): string[] {
  return (d?.creates ?? []).map((x) => x.name);
}

/** The tab's heading line for where the record is kept, said in words (never a colour alone). */
export function whereHeadline(w: LifecycleWhere | undefined): string {
  if (!w) return "";
  return w.stored === "fabric" ? `Kept in your Fabric: ${w.line}` : "Kept for you and this item only, not in your Fabric";
}

/** A proposal's one line: "CC7 · failed_run · demo_lh_silver: Open". */
export function proposalLine(p: ProposalRow): string {
  return `${p.rule} · ${p.class} · ${p.object}: ${p.state_words}`;
}

/** Who decided, when and why, in one line ("" for an open proposal). */
export function decidedLine(p: ProposalRow): string {
  const d = p.decided;
  if (!d) return "";
  const when = String(d.at ?? "").slice(0, 16).replace("T", " ");
  return [d.who ? `by ${d.who}` : "", when ? `${when} UTC` : "", d.reason ? `reason: ${d.reason}` : "no reason given"]
    .filter(Boolean).join(", ");
}

/** One audit log row in words: when, who, what, rules, reason, and whether the fix held (approvals only). */
export function logLine(r: LogRow): string {
  const parts = [r.when, r.who || "someone not named", r.what];
  if (r.rules.length) parts.push(`rules ${r.rules.join(", ")}`);
  parts.push(r.reason ? `reason: ${r.reason}` : "no reason given");
  if (r.kind === "approve") parts.push(`the fix: ${r.held_word ?? "not known yet"}`);
  if (r.failed?.length) parts.push(`not written: ${r.failed.join(", ")}`);
  if (r.kept) parts.push(`kept ${r.kept}`);
  return parts.join(" · ");
}

/** Two different versions are chosen. */
export function canCompare(a: string | undefined, b: string | undefined): boolean {
  return !!a && !!b && a !== b;
}

/** Undo's confirm button: what it writes, in one line. */
export function undoButton(u: UndoDryRun | undefined): string {
  const n = u?.items.length ?? 0;
  return n ? `Undo: write ${n} notebook${n === 1 ? "" : "s"} back` : "Nothing to undo";
}
