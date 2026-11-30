/**
 * U1 (backlog U-01, docs/WORKLOAD-UX-DESIGN.md 4.4 and 10 A): the dry run as summary cards. Each output's card shows
 * its state in a word and one sentence; the full card as it was is one "Show details" away. This file holds those words:
 * the state badge, the one sentence, whether the card opens by itself, and the summary card at the top (how many
 * outputs, the data product, the suggested set or your choice, what is left out). Pure, no React, so the words are
 * tested (outputSummary.test.ts). Every count comes from the engine's own dry run (cardFacts); nothing is invented.
 */
import { cardProblem, kindInfo, KINDS, needsChoice } from "./buildWords";
import { featureOff } from "./appWords";
import { visualCount } from "./createWords";
import { isWaiting } from "./ed2Create";
import type { BuildCard, ManyAnswer } from "./engineClient";
import { SUGGESTED_SET } from "./stepWords";

export type DryRunState = "create" | "update" | "ask" | "refused" | "skip" | "waiting";

/** The state words, the same as the design's: Would be created, Would be updated, Create will ask, Refused. */
export const DRY_RUN_WORDS: Record<DryRunState, { word: string; color: "success" | "brand" | "warning" | "danger" | "informative" }> = {
  create: { word: "Would be created", color: "success" },
  update: { word: "Would be updated", color: "brand" },
  ask: { word: "Create will ask", color: "warning" },
  refused: { word: "Refused", color: "danger" },
  skip: { word: "Already built, skipped", color: "informative" },
  waiting: { word: "Waits for silver", color: "informative" },
};

const refusedCard = (c: BuildCard): boolean => !!(c.refusal || c.answer?.error) && !isWaiting(c);

/** What Create would do with this output, as one state (the same decision the engine sends, workload_api.decision_of). */
export function dryRunState(c: BuildCard): DryRunState {
  if (refusedCard(c) || featureOff(c) || c.decision?.action === "refuse" || c.decision?.action === "error") return "refused";
  if (isWaiting(c)) return "waiting";
  if (c.decision?.action === "choose" || needsChoice(c) || (c.dry_run && !!c.confirm_update)) return "ask";
  if (c.already_built || c.decision?.action === "skip") return "skip";
  if (c.would === "update" || c.decision?.action === "update") return "update";
  return "create";
}

/** A card opens by itself when it needs you: refused, Create will ask, a permission or consent problem. */
export function needsYou(c: BuildCard): boolean {
  const s = dryRunState(c);
  if (s === "refused" || s === "ask") return true;
  if ((c.permissions?.missing ?? []).length > 0) return true;
  return !!cardProblem(c) && !isWaiting(c);
}

const plural = (n: number, one: string, many = one + "s") => `${n} ${n === 1 ? one : many}`;
const count = (x: unknown): number => (Array.isArray(x) ? x.length : 0);

/** One sentence saying what the output is, with the dry run's own counts where it has them. */
export function outputSentence(c: BuildCard): string {
  const what = kindInfo(c.output)?.what ?? "";
  const a = c.answer;
  if (!a || a.error || c.already_built || needsChoice(c)) return what;
  switch (c.output) {
    case "silver_notebook": {
      const n = count(a.steps);
      return n ? `A notebook that writes a clean copy of ${plural(n, "table")}: one row per key, every link checked.` : what;
    }
    case "gold_views": {
      const n = count(a.views);
      return n ? `A notebook that creates ${plural(n, "wide view")} over the silver tables.` : what;
    }
    case "pipeline":
      return c.jobs?.run_once
        ? "A pipeline that runs silver, then gold, then a check; Create runs it once."
        : "A pipeline that runs silver, then gold, then a check; not run or scheduled.";
    case "semantic_model": {
      const m = (a.summary && typeof a.summary === "object" ? a.summary : {}) as Record<string, any>;
      if (typeof m.tables !== "number") return what;
      const rels = Number(m.relationships_active ?? 0);
      const measures = count(m.measures) + count(m.order_amount?.measures);
      return `A Direct Lake semantic model with ${plural(m.tables, "table")}, ${plural(rels, "relationship")} and ${plural(measures, "measure")}.`;
    }
    case "report": {
      const r = a.report as Parameters<typeof visualCount>[0] & { bound_to?: { semantic_model?: string } };
      const n = visualCount(r);
      const on = r?.bound_to?.semantic_model ? ` on ${r.bound_to.semantic_model}` : " on the semantic model";
      return n ? `A one-page report with ${plural(n, "visual")}${on}.` : what;
    }
    case "graphql":
      return "An API for GraphQL over the tables, with the links as relationships.";
    case "ontology": {
      const s = a.summary as Record<string, any> | undefined;
      return s && typeof s === "object" && typeof s.entity_types === "number"
        ? `A Fabric IQ ontology (preview) with ${plural(s.entity_types, "entity type")} and ${plural(Number(s.relationship_types ?? 0), "relationship type")}.`
        : what;
    }
    case "data_agent": {
      const t = count(a.agent?.tables_to_select);
      const q = count(a.agent?.fewshots);
      const left = c.agent?.publish ? "published by Create" : "left unpublished as a draft";
      return t || q ? `A data agent over ${plural(t, "table")} with ${plural(q, "example question")}, ${left}.` : what;
    }
    default:
      return what;
  }
}

/** The kinds of a dry run, in the build's order. */
const kindsOf = (a: ManyAnswer): string[] => a.outputs.map((c) => c.output);

/** The summary card's first line: "8 outputs · data product shop". */
export function summaryTitle(a: ManyAnswer): string {
  const n = a.outputs.length;
  const product = a.product?.name ? ` · data product ${a.product.name}` : "";
  return `${plural(n, "output")}${product}`;
}

/** Whether the ticked outputs are the suggested set (stepWords.SUGGESTED_SET), in any order. */
export function isSuggestedSet(kinds: readonly string[]): boolean {
  const want = [...SUGGESTED_SET].sort().join(",");
  return [...new Set(kinds)].sort().join(",") === want;
}

/** The summary card's second line: the suggested set or your choice, and what is left out, by its label. */
export function summarySet(a: ManyAnswer): string {
  const kinds = kindsOf(a);
  const out = KINDS.filter((k) => !kinds.includes(k.kind)).map((k) => k.label);
  const head = isSuggestedSet(kinds) ? "The suggested set" : "Your choice";
  return out.length ? `${head}. Left out: ${out.join(", ")}.` : `${head}: every output.`;
}

/** The Create button's count: the outputs Create would write (an output already built from this plan is skipped). */
export function itemsToCreate(a: ManyAnswer | undefined): number {
  return (a?.outputs ?? []).filter((c) => !c.already_built && c.decision?.action !== "skip").length;
}

/** The dry run's Create button: "Create 8 items" (or "Create and update 8 items"), from the editor's createLabel. */
export function createButtonWords(label: string, a: ManyAnswer | undefined): string {
  const n = itemsToCreate(a);
  return n ? `${label} ${plural(n, "item")}` : label;
}
