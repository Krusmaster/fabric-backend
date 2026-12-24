/**
 * SWV1 (22 December 2026, experimental): the shapes and the few words of the item's Clean up view (CleanupView.tsx).
 * Every other word is the engine's (POST /workload/v1/cleanup, fabric_backend/guided_cleanup.py): the view says what
 * the rules found and decides nothing itself.
 */
export type CleanupAction = "read" | "dry_run" | "confirm" | "undo_preview" | "undo_confirm";

export interface CleanupCard {
  rank: number;
  rule: string;
  title: string;
  class: string;
  basis: string;
  item: string;
  says: string;
  why: string;
  evidence: string[];
  load: string;
  money: string;
  cannot_see: string[];
  next: string;
  schedules?: { target: string; what: string }[];
  apply_off?: string;
}

export interface CleanupRead {
  workspace: string;
  cards: CleanupCard[];
  read: string;
  ranking?: string;
  cannot_see: string[];
  not_read: string[];
  not_checked: string[];
  apply: boolean;
  never: string;
  status: string;
  writes: string;
  empty?: string;
  choose?: string;
}

export interface CleanupConsent {
  scope: string;
  says: string;
  admin: string;
  steps: string[];
  manual?: string;
  operation?: string;
  call?: { method: string; url: string; body: string } | null;
  call_says: string;
}

export interface CleanupRow {
  target: string;
  item: string;
  status: string;
  would?: string;
  request?: { method: string; url: string; body: string };
  needs?: string;
  keeps?: string;
  consent?: CleanupConsent;
  why?: string;
  says?: string;
  check?: string;
  receipt?: string;
}

export interface CleanupDry {
  stage: "dry_run" | "undo_preview";
  rows: CleanupRow[];
  writes: string;
  never: string;
  token?: string;
  typed?: string;
  count?: number;
  confirm_says?: string;
  nothing?: string;
}

export interface CleanupReceipt {
  receipt: string;
  action: "switch_off" | "switch_on";
  item: string;
  target: string;
  at: string;
  by: string;
  what: string;
  previous: string;
  after: string;
  verified: boolean;
  read_back: string;
  undo: boolean;
}

export interface CleanupDone {
  stage: "receipt" | "undone";
  rows: CleanupRow[];
  writes: string;
  sent: number;
  never: string;
  receipts?: CleanupReceipt[];
  receipt_markdown?: string;
  keep?: string;
}

/** What the view says above the Read button (the same words /app shows, guided_cleanup.READ_COSTS). */
export const READ_COSTS =
  "Reading runs a few SQL statements on the workspace's SQL endpoints (Query Insights, at most 5 endpoints). They are " +
  "billable and wake an idle endpoint. Everything else is a REST read as you.";
export const TITLE = "Clean up: what runs with no use";

/** The words typed must be these, case and spaces aside (the engine checks them again). */
export function typedOk(typed: string, want: string | undefined): boolean {
  return !!want && typed.trim().toLowerCase().split(/\s+/).join(" ") === want;
}

/** The targets answered Yes, in the order the cards show them. */
export function chosen(read: CleanupRead | null, yes: Record<string, boolean>): string[] {
  if (!read) return [];
  return read.cards.flatMap((c) => (c.schedules ?? []).map((s) => s.target)).filter((t) => yes[t]);
}

export function confirmLabel(dry: CleanupDry): string {
  const n = dry.count ?? 0;
  return dry.stage === "dry_run" ? `Switch off ${n} schedule(s)` : `Switch on ${n} schedule(s)`;
}

export function cardMeta(c: CleanupCard): string {
  return `${c.rule} · class ${c.class} · ${c.basis}`;
}
