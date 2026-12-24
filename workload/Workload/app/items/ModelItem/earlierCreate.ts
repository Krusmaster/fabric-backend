/**
 * 2026-12-23, round POL2: a new Create while an earlier one may still be running. Review found it: a person reopens an
 * item whose Create stopped part way, answers Not now (UX1), runs a new dry run and clicks Create. That Create started a
 * fresh run (a new create id, nothing known), so a step of the earlier run still running in Fabric (its operation
 * running or pending_fabric) was sent a second time: the editor sent it as new (sendStep, nothing known), and the engine
 * starts it like any other step (operations.start does not look at other operations of the item, and an item Fabric has
 * not finished making is not found by _already_built). The new create id also replaces the item's operations index
 * (operations._index), so a later reopen no longer sees the earlier step.
 *
 * Now Create first reads the item's operations when the item keeps an unfinished create_run. With a step of it still
 * running, nothing is sent: the editor says so and offers Check (reads again, sends nothing) and Continue (the earlier
 * Create goes on, its running steps read, never sent again). When the operations cannot be read, nothing is sent either
 * and Check is offered. With nothing running, Create goes on as before. Pure, no React (pol2EarlierCreate.test.tsx).
 */
import { CreateRunRecord, knownOf, Known } from "./createRun";
import type { OperationState, OutputKind, OutputRequest } from "./engineClient";
import { KINDS } from "./buildWords";

export const EARLIER_ASK = "An earlier Create may still be running";
export const CHECK = "Check";
export const UNREAD_LINE =
  "This item has a Create that did not finish, and whether a step of it is still running in Fabric could not be read. Nothing was sent. Check reads it again.";

/** What a new Create must wait for: the steps of the item's unfinished Create that are still running. */
export interface Earlier { run: CreateRunRecord; known: Known; running: OutputKind[]; unread?: boolean }

/** The earlier Create a new one must not run over: undefined when there is none, it finished, or none of its steps runs. */
export function earlierRunning(run: CreateRunRecord | undefined, ops: OperationState[] | undefined): Earlier | undefined {
  if (!run || run.finished) return undefined;
  if (!ops) return { run, known: { answers: {}, running: {}, progress: {} }, running: [], unread: true };
  const known = knownOf(run, ops);
  const running = run.outputs.map((o) => o.kind).filter((k) => !!known.running[k]);
  return running.length ? { run, known, running } : undefined;
}

/** The prompt's line: which steps still run, and what each button does. */
export function earlierLine(e: Earlier): string {
  if (e.unread) return UNREAD_LINE;
  const names = e.running.map((k) => {
    const o = e.run.outputs.find((x) => x.kind === k);
    const label = KINDS.find((x) => x.kind === k)?.label ?? k;
    return o?.name ? `${label} ${o.name}` : label;
  });
  return `A step of this item's earlier Create is still running in Fabric: ${names.join(", ")}. A new Create now could send it a second time, so nothing was sent. Check reads it again and sends nothing; Continue goes on with the earlier Create, where what was sent is read, not sent again.`;
}

/**
 * 2026-12-24, round DUP1: the engine's own check (fabric_backend/create_guard.py, KRUSGRAPH_DUP1). A Create step it
 * refuses because a step of an earlier Create of the item still runs answers kind earlier_create_running with
 * `earlier` (that Create's id and its running steps). The editor keeps that Create as the item's create_run, so POL2's
 * prompt, Check and Continue work on it as on an unfinished Create the item kept itself (another tab's, for example).
 */
export const EARLIER_KIND = "earlier_create_running";

export interface EngineEarlier {
  create_id?: string | null;
  steps?: { output?: string; operation_id?: string | null; status?: string; started?: string }[];
}

/** The earlier Create from the engine's refusal, as the editor keeps a run; undefined for any other answer. */
export function earlierRunOf(answer: { kind?: string; earlier?: EngineEarlier } | undefined, outputs: OutputRequest[]): CreateRunRecord | undefined {
  const e = answer?.kind === EARLIER_KIND ? answer.earlier : undefined;
  if (!e?.create_id) return undefined;
  const ops: CreateRunRecord["ops"] = {};
  for (const s of e.steps ?? []) {
    if (s.output && s.operation_id) ops[s.output as OutputKind] = s.operation_id;
  }
  const at = (e.steps ?? []).map((s) => s.started ?? "").filter(Boolean).sort()[0] ?? "";
  return { id: e.create_id, at, outputs, ops, finished: false };
}
