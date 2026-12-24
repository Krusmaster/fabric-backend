/**
 * CS1: "what has changed since last time" on the Data product page. The engine compares (fabric_backend/since_last.py:
 * the item's saved review.json against today's review, by rules); this file says its answer in lines. Two answers
 * feed it: the review read again when the item opens (tables, columns and keys; the checks as the file recorded them)
 * and, after "Dry run the update" has counted the rows, the check's (the checks that now fail). Names and counts, no row value.
 */

export type SinceState = "compared" | "no_saved_plan" | "not_compared";

export interface SinceLast {
  state: SinceState;
  changed: boolean;
  say: string;
  lines: string[];
  not_compared: string[];
  counts?: Record<string, number>;
  checks_now_failing?: { id: string; what: string; before: string }[];
  saved?: { from?: string; plan_id?: string | null; saved_at?: string | null } | null;
}

export interface SinceShown {
  state: SinceState;
  /** the one line at the top */
  say: string;
  lines: string[];
  /** what was not compared, in words: never left out silently */
  notes: string[];
  /** whether to offer the dry run of the update (something changed) */
  offerUpdate: boolean;
}

/** The page's panel from the opening's answer and, when the rows were counted since, the check's answer. undefined when
 * the engine sent nothing (an older engine) or the item has no saved plan and nothing was counted. */
export function sinceShown(opened?: SinceLast, checked?: SinceLast): SinceShown | undefined {
  const base = opened ?? checked;
  if (!base || base.state === "no_saved_plan") return undefined;
  if (base.state === "not_compared") return { state: base.state, say: base.say, lines: [], notes: [], offerUpdate: false };
  const lines = [...(base.lines ?? [])];
  let notes = [...(base.not_compared ?? [])];
  let changed = !!base.changed;
  let say = base.say;
  if (checked && checked !== base && checked.state === "compared") {
    // the rows were counted after the opening: the checks come from that count, the rest stays as it was on opening
    const now = checked.checks_now_failing ?? [];
    const links = now.filter((c) => !c.id.startsWith("key:")).map((c) => c.what);
    const keys = now.filter((c) => c.id.startsWith("key:")).map((c) => c.id.slice(4));
    for (const k of keys) lines.push(`The key of ${k} failed its check against the rows.`);
    if (links.length) lines.push(`Checks that now fail: ${links.join(", ")}.`);
    if (!now.length) lines.push("Counted against the rows just now: no check that held before now fails.");
    notes = notes.filter((n) => !/not counted against the rows again/.test(n)).concat(checked.not_compared ?? []);
    notes = Array.from(new Set(notes));
    changed = changed || now.length > 0;
    if (now.length) say = `${say.replace(/\.$/, "")}; ${now.length === 1 ? "1 check now fails" : `${now.length} checks now fail`}.`;
  }
  return { state: "compared", say, lines, notes, offerUpdate: changed };
}
