/**
 * SD1: the diff an Update of a semantic model would make, as the dry run of create_semantic_model answers it
 * (fabric_backend/verify_build.semantic_model_diff, added to the answer by server._model_diff). Words only: the engine
 * compares by rules (no AI), and this file only says its lists in plain lines, grouped added / changed / removed, with
 * what the live model has outside the plan marked, since the update removes it.
 */

export type DiffState = "compared" | "new_item" | "not_compared" | "refresh_only";
type Kind = "tables" | "columns" | "relationships" | "measures";
const KINDS: Kind[] = ["tables", "columns", "relationships", "measures"];

interface Change { what: string; from: unknown; to: unknown }
interface DiffItem {
  table?: string; column?: string; measure?: string; from?: string; to?: string; data_type?: string | null; key?: boolean;
  combined_key?: string[]; active?: boolean; cardinality?: string; cross_filter?: string; changes?: Change[];
  added_outside_krusgraph?: boolean;
}
type Groups = Record<Kind, DiffItem[]>;
export interface ModelDiff {
  added: Groups; changed: Groups; removed: Groups;
  outside_plan: { said: string; items: { kind: string; name: string; added_outside_krusgraph: boolean }[] };
  counts: { added: number; changed: number; removed: number };
  changes_nothing: boolean;
  summary: string;
}

export interface DiffLine { text: string; outside?: boolean }
export interface DiffGroup { verb: "added" | "changed" | "removed"; title: string; lines: DiffLine[] }
export interface DiffShown {
  state: DiffState;
  summary: string;
  changesNothing: boolean;
  groups: DiffGroup[];
  /** the call-out: what the live model has and the plan does not, which the update removes */
  outsideNote?: string;
}

const yes = (v: unknown) => (v === true ? "yes" : v === false ? "no" : String(v ?? "none"));

function changeWords(c: Change): string {
  if (c.what === "active") return `${c.from ? "active" : "inactive"} → ${c.to ? "active" : "inactive"}`;
  if (c.what === "key") return `key ${yes(c.from)} → ${yes(c.to)}`;
  if (c.what === "table") return `moved from ${String(c.from)} to ${String(c.to)}`;
  if (c.what === "expression") return `expression ${String(c.from)} → ${String(c.to)}`;
  return `${c.what.replace("_", " ")} ${String(c.from ?? "none")} → ${String(c.to ?? "none")}`;
}

function itemWords(kind: Kind, x: DiffItem): string {
  switch (kind) {
    case "tables":
      return `Table ${x.table}`;
    case "columns": {
      const what = [x.data_type, x.key ? "key" : "", x.combined_key?.length ? `combined key of ${x.combined_key.join(" + ")}` : ""].filter(Boolean);
      return `Column ${x.table}[${x.column}]` + (what.length && !x.changes ? ` (${what.join(", ")})` : "");
    }
    case "relationships":
      return `Relationship ${x.from} → ${x.to}` + (x.changes ? "" : ` (${x.cardinality}, ${x.active ? "active" : "inactive"})`);
    default:
      return `Measure [${x.measure}] on ${x.table}`;
  }
}

/** The dry run's diff fields as the page shows them; undefined when the answer has none (another output, an older engine). */
export function diffShown(answer: Record<string, any> | undefined): DiffShown | undefined {
  const state = answer?.diff_state as DiffState | undefined;
  if (!state || typeof answer?.diff_summary !== "string") return undefined;
  const d = answer.diff as ModelDiff | null | undefined;
  if (state !== "compared" || !d) return { state, summary: answer.diff_summary, changesNothing: false, groups: [] };
  const lines = (verb: "added" | "changed" | "removed"): DiffLine[] =>
    KINDS.flatMap((k) => (d[verb]?.[k] ?? []).map((x): DiffLine => {
      const text = itemWords(k, x) + (x.changes?.length ? `: ${x.changes.map(changeWords).join("; ")}` : "");
      return verb === "removed" ? { text: text + (x.added_outside_krusgraph ? " (added outside Krusgraph)" : " (no longer in the plan)"),
        outside: !!x.added_outside_krusgraph } : { text };
    }));
  const titles = { added: "Added", changed: "Changed", removed: "Removed by the update" } as const;
  const groups = (["added", "changed", "removed"] as const)
    .map((verb): DiffGroup => ({ verb, title: titles[verb], lines: lines(verb) }))
    .filter((g) => g.lines.length > 0)
    .map((g) => ({ ...g, title: `${g.title} (${g.lines.length})` }));
  return {
    state, summary: d.summary || answer.diff_summary, changesNothing: !!d.changes_nothing, groups,
    ...(d.outside_plan?.items?.length ? { outsideNote: d.outside_plan.said } : {}),
  };
}
