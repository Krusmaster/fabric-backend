/**
 * ED1 (the founder's editor test, 21 November 2026): fewer decisions on the Choose step. Every output that depends on another
 * says what it is built on, as a visible default: the report on the semantic model above (or the one this item built
 * before), the data agent on its layer, the ontology on the silver tables. Pure functions, no React (ed1Words.test.ts).
 */
import type { CreatedItem, OutputChoice } from "./ModelItemDefinition";
import type { DataFlow } from "./engineClient";
import { agentOf, jobsOf } from "./jobsWords";
import { ownerLine, planLine } from "./ed2Create";

const on = (choices: OutputChoice[], kind: string) => choices.find((c) => c.type === kind && c.enabled);

/** The semantic model this item built last, if any (outputs.json). */
export function builtModel(created: CreatedItem[]): string | undefined {
  return [...created].reverse().find((c) => c.output === "semantic_model" || c.type === "SemanticModel")?.name;
}

export interface BuiltOn {
  /** "Built on: shop_lh_model (the semantic model above)" */
  text: string;
  /** the report has nothing to be built on */
  missing?: boolean;
}

/** SC1: whether the semantic model of this build reads the gold views. The dry run's diagram is the answer when there is
 * one (its semantic model box has a line from each gold view it reads: workload_api.data_flow, DPM1), so Change and the
 * diagram say the same; before a dry run, the engine's own rule (workload_api.model_on_gold): the build has the semantic
 * model and the gold views or the pipeline, which runs them. */
export function modelOnGold(choices: OutputChoice[], flow?: DataFlow | null): boolean {
  // without gold views or the pipeline in the build the engine never reads gold (a dry run from before that change is old)
  if (!on(choices, "semantic_model") || !(on(choices, "gold_views") || on(choices, "pipeline"))) return false;
  // the diagram knows more (a lakehouse without schemas has no gold views, and the model reads silver there)
  if (flow?.nodes?.some((n) => n.id === "item:semantic_model")) return modelGoldEdges(flow).length > 0;
  return true;
}

/** SC1: the diagram's lines from gold views into the semantic model's box (none: it does not read gold). */
export function modelGoldEdges(flow: DataFlow): string[] {
  return (flow.edges ?? []).filter((e) => e.to === "item:semantic_model" && e.from.startsWith("gold:")).map((e) => e.from);
}

/** What an output is built on, or undefined for one that is not built on another output. SC1: `flow` is the last dry
 * run's diagram, so the semantic model's line says what the diagram says. */
export function builtOn(kind: string, choices: OutputChoice[], created: CreatedItem[], sourceName = "the source",
  flow?: DataFlow | null): BuiltOn | undefined {
  const silver = !!on(choices, "silver_notebook") || !!on(choices, "pipeline");
  if (kind === "report") {
    const report = choices.find((c) => c.type === "report");
    if (report?.model) return { text: `Built on: ${report.model} (a semantic model in this workspace)` };
    const model = on(choices, "semantic_model");
    if (model) return { text: `Built on: ${model.name} (the semantic model above)` };
    const before = builtModel(created);
    if (before) return { text: `Built on: ${before} (the semantic model this item built before)` };
    return { text: "A report needs a semantic model: tick Semantic model, or choose one under Change.", missing: true };
  }
  if (kind === "data_agent") {
    const layer = agentOf(choices.find((c) => c.type === "data_agent")).layer;
    const gold = choices.find((c) => c.type === "gold_views")?.name;
    if (layer === "gold") return { text: `Built on: the gold views${gold ? ` (${gold})` : ""}` };
    if (layer === "source") return { text: `Built on: the source tables of ${sourceName}` };
    return { text: silver ? "Built on: the silver tables this build writes" : `Built on: the silver tables of ${sourceName}` };
  }
  if (kind === "semantic_model" && modelOnGold(choices, flow)) {
    const gold = on(choices, "gold_views")?.name;
    return { text: `Built on: the gold views this build writes${gold ? ` (${gold})` : ""}` };
  }
  if (kind === "ontology" || kind === "semantic_model")
    return { text: silver ? "Built on: the silver tables this build writes" : `Built on: the tables of ${sourceName}` };
  if (kind === "graphql") return { text: `Built on: the tables of ${sourceName}` };
  return undefined;
}

/** The pipeline's and the agent's own defaults, said in one line each (changed under Change). */
export function defaultsLine(kind: string, c: OutputChoice): string | undefined {
  if (kind === "pipeline") {
    const j = jobsOf(c);                                        // GOLD2: no choice saved yet is Run once (DEFAULT_JOBS)
    if (!j.run_once && !j.schedule) return "It is not run or scheduled.";   // GOLD2: the card's words say Run once is the default
    const run = j?.run_once ? "runs once after Create" : "is not run";
    const sched = j?.schedule ? `, scheduled ${j.schedule.every === "hours" ? `every ${j.schedule.hours ?? 4} hours` : `daily at ${j.schedule.at}`}` : j.run_once ? "; it is not scheduled" : " or scheduled";
    return `It ${run}${sched}.`;
  }
  if (kind === "data_agent") {
    const a = agentOf(c);
    return a.publish ? `It is published in Fabric${a.copilot ? " and in Microsoft 365 Copilot" : ""}.` : "It is left as an unpublished draft.";
  }
  return undefined;
}

/** ED1: a sentence run into the next one without a space ("workspace.Silver"): what rendered help text must never have. */
export const JOINED = /(?:^|[\s(])[a-z]+[a-z)]\.[A-Z][a-z]+[\s,:;]/;

/** ED1: the data product card's owner line. Never a "?" placeholder: the plan is named once it is known, otherwise the
 * clause is left out ("Owner: <name>. Plan ?." before). */
export function productOwnerLine(p: { owner?: string | null; plan?: { plan_id?: string | null; schema_fingerprint?: string | null } | null }): string {
  const plan = planLine(p.plan ?? undefined);                  // ED2: the same owner and plan sentences everywhere
  return plan ? `${ownerLine(p.owner)} ${plan}` : ownerLine(p.owner);
}

type CheckedItem = {
  id: string; type: string; table?: string; source?: string; target?: string; columns: string[];
  check?: { status?: string; result?: { rows?: number; rows_with_value?: number }; not_counted?: string; stale_because?: string } | null;
};

function itemName(it: CheckedItem): string {
  return it.type === "key" ? `the key of ${it.table}` : `${it.source}.${it.columns.join("+")} → ${it.target}`;
}

function why(it: CheckedItem): { text: string; again: boolean } {
  const c = it.check ?? {};
  if (c.status === "stale") return { text: c.stale_because || "it changed since the check", again: true };
  if (c.result && it.type === "key" && c.result.rows === 0) return { text: `${it.table} has no rows`, again: false };
  if (c.result && it.type !== "key" && c.result.rows_with_value === 0) return { text: "no row has a value in the column", again: false };
  if (c.not_counted) return { text: c.not_counted.replace(/^not counted: /, "").replace(/\.$/, ""), again: false };
  return { text: "the last check did not count it", again: false };
}

/** ED1: the one plain line behind "3 not checked": which ones and why ("not checked: the key of audit_log (audit_log has
 * no rows), ..."), and whether a check again would count them. Empty when every item was checked or nothing was. */
export function notCheckedLine(items: CheckedItem[] | undefined, checked: number): { text: string; again: boolean } | undefined {
  if (!checked) return undefined;
  const left = (items ?? []).filter((it) => it.check?.status !== "passed" && it.check?.status !== "failed");
  if (!left.length) return undefined;
  const parts = left.map((it) => ({ it, w: why(it) }));
  const shown = parts.slice(0, 3).map(({ it, w }) => `${itemName(it)} (${w.text})`).join("; ");
  const more = parts.length > 3 ? `; and ${parts.length - 3} more` : "";
  return { text: `Not checked: ${shown}${more}.`, again: parts.some((p) => p.w.again) };
}

