/**
 * ACC3: Build everything that passed, the words and the pure helpers of its screen (BuildAllPanel.tsx). The engine that
 * decides what is built is part of the hosted service (fabric_backend/build_all.py is the seam); this editor shows its
 * answer (POST /workload/v1/build-all) and sends the request the answer names on the press. The screen is there only
 * when the engine says so (/access answers `build_all: true`, docs/BUILD-EVERYTHING-THAT-PASSED.md).
 */
import type { ManyAnswer, OutputRequest } from "./engineClient";
import type { OutputChoice, ReviewFile, SourceDefinition } from "./ModelItemDefinition";

export const BUTTON = "Build everything that passed";
export const BUILD_ANYWAY = "Build anyway";
export const STEP_BY_STEP = "Review step by step instead";
export const READING = "Reading and checking the source… Nothing is written.";
export const NOTHING_WRITTEN = "Nothing is written in Fabric until you press the button.";

export type BuildAllMode = "pick" | "lakehouse" | "auto";
/** The three ways to choose the source, in the order shown; "Choose lakehouse" is the default. */
export const MODES: { mode: BuildAllMode; label: string; needs: string }[] = [
  { mode: "pick", label: "Choose lakehouse and schemas", needs: "You choose the lakehouse and tick the schemas above." },
  { mode: "lakehouse", label: "Choose lakehouse", needs: "You choose the lakehouse above; Krusgraph chooses the schemas and says which." },
  { mode: "auto", label: "Find the source for me", needs: "Krusgraph looks in this workspace and says which source it chose, or asks." },
];
export const DEFAULT_MODE: BuildAllMode = "lakehouse";
export const OPT_IN = ["ontology", "data_agent"] as const;
export type OptIn = (typeof OPT_IN)[number];

export interface Candidate { name?: string; id?: string; type?: string; schema?: string; why?: string; tables?: number }
export interface BuildAllGate {
  gate: "source" | "schema" | "blocker" | "little_use";
  said: string;
  ask?: string;
  candidates?: Candidate[];
  kind?: string;
  upgrade_url?: string;
  first?: { step?: string; label?: string; why?: string } | null;
  /** "Build anyway" for little_use; null: the button is held back */
  build: string | null;
}
export interface WaitingRow { id: string; kind: string; what: string; why: string }
export interface PrecheckRow { need: string; state: "ok" | "missing" | "not verified"; words: string }
export interface OptInRow { output: OptIn; label: string; ticked: boolean; words: string }
export interface BuildRow { output: string; label: string; name: string; would?: string; problem?: boolean }

/** The engine's answer, as far as the screen reads it. */
export interface BuildAllAnswer {
  button?: string;
  mode?: BuildAllMode;
  source?: { state: string; name?: string; id?: string; type?: string; rule?: string | null; why?: string; candidates?: Candidate[] };
  schema?: { state: string; schema?: string; rule?: string | null; why?: string; candidates?: Candidate[] };
  line?: string;
  builds?: BuildRow[];
  waiting_for_you?: WaitingRow[];
  waiting_title?: string;
  accepted?: { by_default: number; by_person: number };
  opt_in?: OptInRow[];
  runs?: { run_once: boolean; refresh: boolean; words: string[]; by_hand: string[] };
  gate?: BuildAllGate | null;
  precheck?: PrecheckRow[];
  review?: ReviewFile;
  dry_run?: ManyAnswer;
  create?: { workspace: string; source: string; source_name: string; schema: string; outputs: OutputRequest[]; [k: string]: unknown };
  item_type?: string | null;
  note?: string;
  error?: string;
  kind?: string;
  hint?: string;
}

/** What the screen sends: the mode, the source as far as the mode needs one, the ticks, and the item's review (read
 * again by the engine when it is not a checked review of the same source). */
export function buildAllBody(opts: {
  mode: BuildAllMode;
  workspace: string;
  source?: SourceDefinition;
  review?: ReviewFile;
  optIn: OptIn[];
  created?: unknown[];
  pending?: unknown[];
}): object | null {
  const s = opts.source;
  if (opts.mode !== "auto" && !s) return null;                       // nothing to read until a lakehouse is chosen
  if (opts.mode === "pick" && !s?.schema) return null;               // and, for pick, a schema is ticked
  const where = opts.mode === "auto" || !s ? { workspace: opts.workspace }
    : { workspace: s.workspaceId, source: s.itemId, source_name: s.displayName, ...(opts.mode === "pick" ? { schema: s.schema } : {}) };
  return {
    mode: opts.mode, ...where, review: opts.review ?? null, opt_in: OPT_IN.filter((k) => opts.optIn.includes(k)),
    ...(opts.created?.length ? { created: opts.created } : {}), ...(opts.pending?.length ? { pending: opts.pending } : {}),
  };
}

/** The button under the summary: its words, whether it may be pressed, and why not. */
export function pressOf(a: BuildAllAnswer | undefined, busy = false): { label: string; disabled: boolean; why?: string; secondary: boolean } {
  if (!a || busy) return { label: BUTTON, disabled: true, why: busy ? READING : undefined, secondary: false };
  if (a.error) return { label: BUTTON, disabled: true, why: a.error, secondary: false };
  const g = a.gate;
  if (g && g.build === null) return { label: BUTTON, disabled: true, why: g.ask ?? g.said, secondary: false };
  if (!a.create || !(a.builds ?? []).length) return { label: BUTTON, disabled: true, why: "There is nothing to build.", secondary: false };
  if (g && g.build) return { label: g.build, disabled: false, why: g.said, secondary: true };
  return { label: BUTTON, disabled: false, secondary: false };
}

/** The candidate a person picks at a source or schema gate: what the next reading sends. */
export function afterPick(gate: BuildAllGate, c: Candidate): { mode: BuildAllMode; source?: { id: string; name: string; type?: string }; schema?: string } {
  if (gate.gate === "schema" && c.schema) return { mode: "pick", schema: c.schema };
  return { mode: "lakehouse", source: { id: c.id ?? c.name ?? "", name: c.name ?? c.id ?? "", type: c.type } };
}

export function candidateLabel(c: Candidate): string {
  const name = c.schema ?? c.name ?? c.id ?? "";
  const extra = [c.type, typeof c.tables === "number" ? `${c.tables} ${c.tables === 1 ? "table" : "tables"}` : undefined].filter(Boolean).join(", ");
  return extra ? `${name} (${extra})` : name;
}

/** The source the press builds from, as the item keeps it: the engine's choice (auto, or the schemas it chose) on the
 * item's source, the rest of the item's source kept. */
export function sourceAfter(prev: SourceDefinition | undefined, a: BuildAllAnswer): SourceDefinition | undefined {
  const c = a.create;
  if (!c) return prev;
  const same = prev && prev.itemId.toLowerCase() === c.source.toLowerCase();
  const base: SourceDefinition = same ? prev! : {
    version: 1, platform: "fabric", workspaceId: c.workspace, itemId: c.source, displayName: c.source_name,
    itemType: a.item_type ?? a.source?.type ?? "Lakehouse", schema: c.schema,
  };
  const parts = c.schema.split("+").filter(Boolean);
  const { schemas: _old, ...rest } = base;
  return { ...rest, workspaceId: same ? base.workspaceId : c.workspace, schema: c.schema, ...(parts.length > 1 ? { schemas: parts } : {}) };
}

/** The output choices of the press, from the engine's `create.outputs` (the names and the pipeline's Run once as shown). */
export function choicesAfter(a: BuildAllAnswer): OutputChoice[] {
  return (a.create?.outputs ?? []).map((o) => ({
    type: o.kind, name: o.name, enabled: true,
    ...(o.jobs ? { jobs: { run_once: !!o.jobs.run_once, schedule: null } } : {}),
    ...(o.agent ? { agent: o.agent as OutputChoice["agent"] } : {}),
  }));
}

/** item.json's record of the press (ACC3): by this button, in which mode, when, and the Create it started. */
export interface BuiltWith { by: "build_all"; mode: BuildAllMode; at: string; run: string }

export function cleanBuiltWith(x: unknown): BuiltWith | undefined {
  const b = x as BuiltWith;
  return b && typeof b === "object" && b.by === "build_all" && MODES.some((m) => m.mode === b.mode) && typeof b.at === "string"
    && typeof b.run === "string" ? { by: "build_all", mode: b.mode, at: b.at, run: b.run } : undefined;
}

/** Every step of the Create the press started (a resumed one, Fix and finish, the steps after the run) sends
 * `only_passed`; a later Create from the step-by-step path is its own run and does not. */
export function onlyPassedFor(builtWith: BuiltWith | undefined, runId: string | undefined): boolean {
  return !!builtWith && !!runId && builtWith.run === runId;
}

export function waitingLine(n: number): string {
  return n === 0 ? "Nothing waits for you." : n === 1 ? "1 thing waits for you and is not built." : `${n} things wait for you and are not built.`;
}

export function acceptedLine(a: BuildAllAnswer["accepted"]): string {
  if (!a) return "";
  const d = a.by_default, p = a.by_person;
  return `Accepted by default (passed the row check): ${d}. Accepted by a person: ${p}.`;
}
