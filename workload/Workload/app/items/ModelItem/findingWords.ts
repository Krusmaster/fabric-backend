/**
 * SR6a: the words of the SAP findings on Decide (fabric_backend/sap_review.py writes them into review.json as
 * `findings`). A finding is a rule from SAP's dictionary (D3, D5), customizing (C1, C2, C3-1, C4) or process flow (F3,
 * F4, F7), counted on the rows, for a person to decide on. The choices are the engine's (sap_review.CHOICES):
 * "A rule here" (accepted) and "Not a rule here" (rejected), never Accept and Reject, because Accept on a key means
 * "build on it" and a finding builds nothing. "Accept all that passed" never touches a finding. Pure, no React.
 */
import type { Finding, ReviewFile } from "./ModelItemDefinition";
import { findingsOf } from "./ModelItemDefinition";

export const FINDINGS_TITLE = "SAP rules to decide";
export const A_RULE = "A rule here";
export const NOT_A_RULE = "Not a rule here";
/** The screen says plainly what a decision does, and what it does not. */
export const CHANGES_NOTHING = "Kept in the review; nothing built changes.";
export const FINDINGS_INTRO =
  "Each one is counted on the rows from what SAP's own tables declare. Decide whether it is a rule here. These are apart from the keys and links, and Accept all that passed does not touch them.";
/** sap_review.CHOICES, word for word, for a file written before the choices were in it */
const CHOICES = {
  accepted: "This is a rule here: the rows that do not follow it are to be looked at.",
  rejected: "Not a rule here: the rows are as they should be.",
};
export const CARRIED = "Counted at an earlier check: this check did not count the process flow. Check against the rows again to count it.";

const RULE_KIND: Record<string, string> = { D: "Dictionary", C: "Customizing", F: "Process flow", P: "Rules file" };

/** "Dictionary D3", "Process flow F4", "Customizing C3-1". */
export function ruleLabel(f: Finding): string {
  const kind = RULE_KIND[f.rule.charAt(0)];
  return kind ? `${kind} ${f.rule}` : f.rule;
}

export function isOpen(f: Finding): boolean {
  return f.review === "proposed" || f.review === "open";
}

export function openFindings(review?: ReviewFile | null): number {
  return findingsOf(review).filter(isOpen).length;
}

/** What the person's choice means, in the engine's words; nothing for a finding still to decide. */
export function choiceLine(f: Finding): string | undefined {
  if (f.review === "accepted") return f.choices?.accepted ?? CHOICES.accepted;
  if (f.review === "rejected") return f.choices?.rejected ?? CHOICES.rejected;
  return undefined;
}

/** The line over the cards: "3 SAP findings, 2 still to decide." */
export function findingsLine(review?: ReviewFile | null): string | undefined {
  const found = findingsOf(review);
  if (!found.length) return undefined;
  const open = found.filter(isOpen).length;
  const n = `${found.length} SAP ${found.length === 1 ? "finding" : "findings"}`;
  return open ? `${n}, ${open} still to decide.` : `${n}, each decided.`;
}

/** The foot bar's hint gets this sentence while a finding waits (stepWords.reviewFoot). */
export function findingsHint(open: number): string {
  if (!open) return "";
  return ` ${open} SAP ${open === 1 ? "finding waits" : "findings wait"} for you above; a decision on ${open === 1 ? "it" : "them"} changes nothing that is built.`;
}

