/**
 * 2026-12-23, round PRESCAN1 (round 1): the words of the first screen "Suggested data products", built from the names
 * pass (fabric_backend/prescan.py, POST /workload/v1/scan). Pure functions, no React, so they run in unit tests.
 *
 * Shown only while the engine's /access answer carries `prescan` (KRUSGRAPH_PRESCAN on) and the item has no source yet.
 * Everything here is from names: no row was read or counted, and each card says so.
 */
import type { ScanFile, ScanSuggestion } from "./ModelItemDefinition";

export const TITLE = "Suggested data products";
export const READING_LINE = "Reading the names of the tables in this workspace…";
export const STOPPED_LINE = "Stopped. Nothing in Fabric changed; what was read so far is shown.";
export const NAMES_ONLY = "By name only, not counted.";
export const NOTHING_RUNS = "Only table and column names were read, with your sign-in. Nothing is counted until you choose Plan this and then check against the rows.";
export const CHOOSE_YOURSELF = "Choose a source yourself";

/** "Read 23 Dec 09:12": the time a source was read, in the person's own locale. */
export function readAt(iso?: string | null): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  return `Read ${d.toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}`;
}

/** One card's lines: the title, where its tables are, the keys found by name rules, the open items. */
export function cardLines(c: ScanSuggestion): { title: string; where: string; tables: string; keys: string; open: string[]; reasons: string } {
  const n = c.tables.length;
  const keys = c.keys.length
    ? `Keys found by name rules: ${c.keys.map((k) => `${k.table}.${k.columns.join("+")} (${k.rule})`).join(", ")}.`
    : "No key found by the name rules.";
  return {
    title: c.name,
    where: `${n} table${n === 1 ? "" : "s"} in ${c.source_name}${c.schema && c.schema !== "dbo" ? `, schema ${c.schema}` : ""}${c.catalog ? ` · ${c.catalog}` : ""}`,
    tables: c.tables.join(", "),
    keys,
    open: c.open_items,
    reasons: c.reasons.join("; "),
  };
}

/** The line above the cards: how many sources were read and what is left. */
export function summaryLine(s: ScanFile, hidden = 0): string {
  const read = s.sources.filter((x) => x.state !== "not_read").length;
  const parts = [`${s.suggestions.length} suggestion${s.suggestions.length === 1 ? "" : "s"} from ${read} source${read === 1 ? "" : "s"}`];
  if (s.next) parts.push(`${s.next.left} more source${s.next.left === 1 ? "" : "s"} not read yet`);
  if (hidden > 0) parts.push(`${hidden} saved source${hidden === 1 ? "" : "s"} left out because your sign-in cannot open ${hidden === 1 ? "it" : "them"}`);
  return parts.join("; ") + ".";
}

/** Sources that could not be read, each with why, and schemas left for another pass. */
export function notReadLines(s: ScanFile): string[] {
  const out: string[] = [];
  for (const x of s.sources) {
    if (x.state === "not_read") out.push(`${x.name}: not read (${x.why ?? "no answer"}).`);
    for (const n of x.not_read ?? []) out.push(`${x.name}, schema ${n.schema}: not read, ${n.why}.`);
  }
  return out;
}

/** Sources whose tables changed since the saved scan (another schema fingerprint). */
export function changedLines(s: ScanFile): string[] {
  return s.sources.filter((x) => x.changed).map((x) => `${x.name}: the tables changed since the last read; its suggestions are read again.`);
}

/** The scan to keep: the answer's, unless it is the same as the one kept (then nothing is saved). */
export function sameScan(a?: ScanFile, b?: ScanFile): boolean {
  if (!a || !b) return false;
  const strip = (s: ScanFile) => JSON.stringify({ ...s, read_at: null, sources: s.sources.map((x) => ({ ...x, read_at: "", state: "" })) });
  return strip(a) === strip(b);
}
