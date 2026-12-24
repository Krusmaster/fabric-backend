/**
 * 2026-12-23, round UX1: the Create step asks before it writes. A tester saw items in Fabric "after the Dry run and
 * before Create": the real Create button sat on the Dry run step, and an item reopened with an interrupted Create sent
 * the rest without a click. Now the Dry run step's button is Next: Create (it writes nothing); the Create step shows
 * what will be written, from the dry run's own cards, with one button that writes; and a reopened item asks before an
 * interrupted Create goes on. Pure, no React, so the words are tested (ux1CreateConfirm.test.tsx).
 */
import { folderWords, pendingCard } from "./buildWords";
import { createButtonWords } from "./outputSummary";
import { inOrder, Known, withProgress } from "./createRun";
import type { BuildCard, ManyAnswer, OutputRequest } from "./engineClient";

/** The Dry run step's primary button and the ribbon's action: they move to the Create step and write nothing. */
export const NEXT_CREATE = "Next: Create";
/** The Dry run step's foot line. */
export const NEXT_CREATE_HINT = "Nothing is written yet. Next shows what Create writes and asks before it writes.";
/** The Create step's plain line before anything is written. */
export const WRITES_LINE = "This writes to Fabric.";
export const BACK_TO_DRY_RUN = "Back to Dry run";
/** A reopened item with a Create that stopped part way. */
export const RESUME_ASK = "Continue the interrupted Create?";
export const RESUME_LINE =
  "Create stopped before it finished. Below is what it sent. Continue sends the rest; what was sent is read, not sent again. Nothing is sent until you choose Continue.";
export const CONTINUE = "Continue";
export const NOT_NOW = "Not now";

/** One line of the confirmation: an item Create writes, as the dry run named it. */
export interface ConfirmItem { output: string; label: string; name: string; update: boolean }

/** What Create writes: the dry run's cards that are not skipped (the same count as the button, itemsToCreate). */
export function confirmItems(a: ManyAnswer): ConfirmItem[] {
  return a.outputs
    .filter((c) => !c.already_built && c.decision?.action !== "skip")
    .map((c) => ({ output: c.output, label: c.label, name: c.name, update: c.would === "update" }));
}

/** Where Create writes: the workspace and the folder, in the dry run's own words. */
export function confirmPlace(a: ManyAnswer): string {
  const ws = a.build_in?.words ? `${a.build_in.words} ` : "";
  const place = (ws + folderWords(a)).trim();
  return place || "The items go in this item's workspace.";
}

/** The Create step's one button: "Create 8 items" (or "Create and update 8 items"), the label the dry run had. */
export function confirmButton(label: string, a: ManyAnswer): string {
  return createButtonWords(label, a);
}

/** The cards a reopened item shows for an interrupted Create, from what the engine says of each step, sending nothing:
 * a finished step's answer, a running step's progress (as last read), and a step never sent as waiting. */
export function interruptedCards(outputs: OutputRequest[], known: Known): BuildCard[] {
  return inOrder(outputs).map((o) => {
    const ans = known.answers[o.kind]?.outputs?.[0] as BuildCard | undefined;
    if (ans) return { ...ans, status: "done" as const };
    const st = known.progress[o.kind];
    if (known.running[o.kind] && st) return withProgress(pendingCard(o, "running"), st);
    return pendingCard(o, "waiting");
  });
}
