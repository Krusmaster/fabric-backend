/**
 * W13: where you are in the Model item, shown at the top of the canvas (FlowSteps.tsx), as docs/WORKLOAD-UX-DESIGN.md
 * section 3 designed it: each step done, now or ahead, the current one marked for screen readers. Ribbon tabs never
 * switch the view (Learn, publishing requirements for items, 3.1), so this lives in the canvas. Pure, no React.
 */
import type { ModelView } from "./ModelItemDefinition";
import { findingsHint } from "./findingWords";

export interface FlowStep {
  view: ModelView;
  /** U2: the review's two screens: "map" (step 2, Check) and "decide" (step 3, Decide) */
  part?: ReviewPart;
  label: string;
  state: "done" | "now" | "ahead";
  /** a done step can be gone back to */
  canGo: boolean;
}

/**
 * SM3 (docs/SMOOTH/PLAN.md row 2): the same five steps and words as the Start Krusgraph card in the chat
 * (fabric_backend/start_flow.py, SHORT). tests/test_sm3_same_path.py reads both and fails when they differ.
 * U2 (backlog U-04, docs/WORKLOAD-UX-DESIGN.md 4.2, 4.3 and 10 D): the review is two screens, as the chat's steps 2 and 3
 * mean them: Check is the map, with the row check that runs on its own after Find keys (the chat's "the map, the rows and
 * the totals, counted for you"); Decide is the evidence, item by item, with Accept next to it (the chat's "accept or
 * reject what needs a person"). What to build is the dry run's Change drawer (U1), so Decide no longer names it: the
 * drawer ("outputs") is part of Dry run. Create is the result and, after it, the data product.
 */
export const STEP_WORDS = ["Your data", "Check", "Decide", "Dry run", "Create"] as const;

/** U2: the review view's two screens. Not saved: an item reopened with a review lands on Decide, where its decisions are. */
export type ReviewPart = "map" | "decide";

const ORDER: { view: ModelView; label: string; part?: ReviewPart; also?: ModelView[] }[] = [
  { view: "empty", label: STEP_WORDS[0] },
  { view: "review", label: STEP_WORDS[1], part: "map" },
  { view: "review", label: STEP_WORDS[2], part: "decide" },
  { view: "preview", label: STEP_WORDS[3], also: ["outputs"] },
  { view: "result", label: STEP_WORDS[4], also: ["product", "lifecycle"] },
];

/**
 * SM3: the default build, the same as the chat's (start_flow.SUGGESTED: create_pipeline, create_semantic_model,
 * create_data_agent). The chat's pipeline includes the silver and gold notebooks it runs, so they are ticked with it.
 */
export const DEFAULT_BUILD = ["pipeline", "semantic_model", "data_agent"] as const;
export const PIPELINE_PARTS = ["silver_notebook", "gold_views"] as const;

/**
 * U1 (backlog U-01, docs/WORKLOAD-UX-DESIGN.md 4.4): THE SUGGESTED SET, the outputs a new Model item starts with ticked,
 * so a first user goes from the review straight to a dry run of everything and Create. The design's set: every output
 * but the App (Rayfin, preview). The founder decides which outputs are in it; this one list is the place to change it
 * (buildWords.choicesFor reads it, and the dry run's summary card says "The suggested set" when the ticks equal it).
 * The safety defaults are not part of it and stay as they are: nothing is scheduled or published unless ticked (Schedule
 * off, the agent an unpublished draft: jobsWords.DEFAULT_JOBS, NO_AGENT), and the pipeline's Run once is on, as ED2 set it.
 * The chat's Start card keeps its own three (DEFAULT_BUILD above, start_flow.SUGGESTED), which come first in Change.
 */
export const SUGGESTED_SET = [
  "silver_notebook", "gold_views", "pipeline", "semantic_model", "report", "graphql", "ontology", "data_agent",
] as const;

/** The steps for the current view; `reached` says how far the item got (a review exists, something was built). U2: on
 * the review, `part` says which of its two screens is shown (the map by default). */
export function flowSteps(view: ModelView, reached: { review: boolean; preview: boolean; built: boolean }, part: ReviewPart = "map"): FlowStep[] {
  const at = ORDER.findIndex((s) => (s.view === view && (s.part === undefined || s.part === part)) || (s.also ?? []).includes(view));
  const open = (v: ModelView) =>
    v === "empty" || (v === "review" ? reached.review : v === "preview" ? reached.preview : reached.built);
  return ORDER.map((s, i) => ({
    view: s.view,
    ...(s.part ? { part: s.part } : {}),
    label: s.label,
    state: i < at ? "done" : i === at ? "now" : "ahead",
    canGo: i !== at && open(s.view),
  }));
}

/** The one line a phone shows instead of the row: "Step 2 of 5 · Check · Next: Decide". */
export function stepLine(steps: FlowStep[]): string {
  const i = steps.findIndex((s) => s.state === "now");
  if (i < 0) return "";
  const next = steps[i + 1];
  return `Step ${i + 1} of ${steps.length} · ${steps[i].label}` + (next ? ` · Next: ${next.label}` : "");
}

/** The empty state's one sentence, in the mascots' voice (Onto). */
/** WB6 (F7): Onto's one plain sentence on the first screen, in place of the kit's check-mark picture. */
export const ONTO_EMPTY = "I'm Onto. Show me a lakehouse and I'll find how its tables fit together, count it on the real rows, and build nothing until you say so.";
export const FIRST_LINE = "Pick a lakehouse: I find its keys and links, prove them on the rows, and build only what you choose.";

// ------------------------------------------------------------------ U2: the foot bar's one primary action ------------

/** U2 (backlog U-02, docs/WORKLOAD-UX-DESIGN.md section 3): what a button in the foot bar does on the review's screens. */
export type FootAct = "check" | "decide" | "accept" | "failed" | "dry_run";
export interface FootChoice { act: FootAct; label: string }
/** One primary action, the secondary ones beside it, and one line saying what happens. */
export interface Foot { primary: FootChoice; secondary: FootChoice[]; hint: string }

/** "Accept all 13 that passed": the primary on Decide, which also starts the dry run (docs/WORKLOAD-UX-DESIGN.md 4.3). */
export function acceptLabel(n: number): string {
  return n === 1 ? "Accept the one that passed" : `Accept all ${n} that passed`;
}

/**
 * U2 (backlog U-02 and U-04): the foot bar on the review's two screens. `checked` is how many items the row check
 * counted, `toAccept` how many passed and still wait for a person, `failedOpen` how many failed and still wait.
 * Check (the map): the check runs on its own after Find keys, so the primary is Next: Decide; without a check, the check.
 * Decide: Accept all that passed, which also starts the dry run, so the default path is no longer than before (Find keys,
 * Next: Decide, Accept, Create); when something failed and waits, Review the ones that failed comes first.
 */
export function reviewFoot(part: ReviewPart, r: { checked: number; toAccept: number; failedOpen: number; findingsOpen?: number }): Foot {
  const foot = reviewFootOf(part, r);
  // SR6a: on Decide, the SAP findings still to decide are named in the hint; they never change the primary
  return part === "decide" && r.findingsOpen ? { ...foot, hint: foot.hint + findingsHint(r.findingsOpen) } : foot;
}

function reviewFootOf(part: ReviewPart, r: { checked: number; toAccept: number; failedOpen: number }): Foot {
  const check: FootChoice = { act: "check", label: "Check against the rows" };
  const dryRun: FootChoice = { act: "dry_run", label: "Next: Dry run" };
  const accept: FootChoice = { act: "accept", label: acceptLabel(r.toAccept) };
  if (part === "map") {
    return r.checked
      ? { primary: { act: "decide", label: "Next: Decide" }, secondary: [], hint: "Next, accept what the rows proved, item by item. Nothing in Fabric changes." }
      : { primary: check, secondary: [{ act: "decide", label: "Next: Decide" }], hint: "I count the rows; I never show a value, and nothing in Fabric changes." };
  }
  if (!r.checked) return { primary: check, secondary: [dryRun], hint: "You can go on without the check: the dry run then says what was not checked." };
  if (r.failedOpen) {
    return { primary: { act: "failed", label: `Review the ${r.failedOpen} that failed` }, secondary: [r.toAccept ? accept : dryRun],
      hint: "Reject what failed, or fix the data and check again; nothing in Fabric changes." };
  }
  if (r.toAccept) return { primary: accept, secondary: [], hint: "Accepts them and shows the dry run; nothing is created until you choose Create." };
  return { primary: dryRun, secondary: [], hint: "A dry run comes before anything is created." };
}
