/**
 * W13: what the review's check proved, counted from review.json alone (proofOf), and the doubled total the proven grain
 * prevents (grainLine). PERF1: moved here from nextSteps.ts unchanged, so the check's tiles on Decide (proofStrip.tsx)
 * show without loading the next steps and their notebook templates; nextSteps.ts re-exports both.
 */
import type { ReviewFile, ReviewItem } from "./ModelItemDefinition";

/** A link proven on the rows whose source has more rows than its target: summing over it repeats the target's rows. */
export interface Grain {
  child: string;
  parent: string;
  childColumns: string[];
  parentColumns: string[];
  childKey: string[];
  /** every column of the child that is a key or a link (never summed: summing ids means nothing) */
  childIds: string[];
  childRows: number;
  parentRows: number;
  /** childRows / parentRows, rounded to one decimal */
  ratio: number;
  /** the child's key holds the link's columns (order_items keyed on order_id + line_no): lines of a header */
  lines: boolean;
}

export interface Proof {
  keysPassed: number;
  keysChecked: number;
  linksPassed: number;
  linksChecked: number;
  /** rows counted in the tables whose key was checked */
  rows: number;
  tables: number;
  orphans: number;
  duplicates: number;
  checkedAt?: string;
  grains: Grain[];
}

const num = (x: unknown): number => (typeof x === "number" && Number.isFinite(x) ? x : 0);
const passed = (it: ReviewItem) => it.check?.status === "passed";
const checked = (it: ReviewItem) => it.check?.status === "passed" || it.check?.status === "failed";

/** What the review's check proved, counted from review.json alone. */
export function proofOf(review: ReviewFile | undefined): Proof {
  const items = (review?.items ?? []).filter((it) => it.review !== "rejected");
  const keys = items.filter((it) => it.type === "key");
  const links = items.filter((it) => it.type === "relationship");
  const keyOf = new Map(keys.map((k) => [k.table ?? "", k]));
  let rows = 0, tables = 0, duplicates = 0, orphans = 0;
  let checkedAt: string | undefined;
  for (const k of keys.filter(checked)) {
    const r = k.check?.result ?? {};
    rows += num(r.rows);
    tables += 1;
    duplicates += Math.max(0, num(r.rows) - num(r.nulls) - num(r.distinct));
  }
  for (const l of links.filter(checked)) orphans += num(l.check?.result?.orphans);
  // ED3: the same source of truth as ED2's freshest review (ed2Create.reviewStamp): the newest check of any item
  for (const it of items) {
    const at = it.check?.checked_at;
    if (at && (!checkedAt || at > checkedAt)) checkedAt = at;
  }
  const grains: Grain[] = [];
  for (const l of links.filter(passed)) {
    const parentKey = keyOf.get(l.target ?? "");
    const childKey = keyOf.get(l.source ?? "");
    const parentRows = num(parentKey?.check?.result?.rows);
    const childRows = num(childKey?.check?.result?.rows) || num(l.check?.result?.rows_with_value);
    if (!parentKey || !passed(parentKey) || parentRows <= 0 || childRows <= parentRows) continue;
    const childCols = childKey?.columns ?? [];
    const childIds = [...new Set([...childCols, ...links.filter((x) => x.source === l.source).flatMap((x) => x.columns)])];
    grains.push({
      childIds,
      child: l.source ?? "", parent: l.target ?? "", childColumns: l.columns, parentColumns: l.target_columns?.length ? l.target_columns : parentKey.columns,
      childKey: childCols, childRows, parentRows, ratio: Math.round((childRows / parentRows) * 10) / 10,
      lines: childCols.length > l.columns.length && l.columns.every((c) => childCols.includes(c)),
    });
  }
  // header and lines first (the classic doubled total), then the link that repeats its target most
  grains.sort((a, b) => Number(b.lines) - Number(a.lines) || b.ratio - a.ratio || a.child.localeCompare(b.child));
  return {
    keysPassed: keys.filter(passed).length, keysChecked: keys.filter(checked).length,
    linksPassed: links.filter(passed).length, linksChecked: links.filter(checked).length,
    rows, tables, orphans, duplicates, checkedAt, grains,
  };
}

/** The doubled total the proven grain prevents, in one sentence; empty when no link repeats its target. */
export function grainLine(g: Grain | undefined): string {
  if (!g) return "";
  // ED1 (the founder, 21 November 2026): plain words, the way a person says it ("Summing an orders amount over order items
  // would count each order about 2 times; sum items per order first.")
  const child = g.child.replace(/_/g, " ");
  const one = g.parent.replace(/_/g, " ").replace(/s$/, "");
  const times = Math.max(2, Math.round(g.ratio));
  return `Summing an ${g.parent.replace(/_/g, " ")} amount over ${child} would count each ${one} about ${times} times; sum ${child} per ${one} first.`;
}
