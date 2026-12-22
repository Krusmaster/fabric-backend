/**
 * TBL1 (22 December 2026): what the editor says when a lakehouse's SQL analytics endpoint shows fewer tables than
 * Fabric lists (fabric_backend/table_gap.py). The sentences are the engine's; this only decides what is shown and
 * whether the Sync SQL endpoint button is offered. The button is pressed by the person; the editor never syncs on its own.
 */
import type { SqlEndpointSync, TableGap } from "./engineClient";

export const SYNC_LABEL = "Sync SQL endpoint";
export const SYNCING_LABEL = "Syncing the SQL analytics endpoint, then reading again…";

export interface GapView {
  state: TableGap["state"] | "none";
  lines: string[];
  /** the sync's outcome, one line; `failed` when it did not sync */
  sync?: { line: string; failed: boolean };
  /** the button, with what it does and needs, or undefined when a sync would not help */
  button?: { label: string; title: string };
}

export function gapView(gap?: TableGap | null, sync?: SqlEndpointSync | null): GapView | null {
  if (!gap && !sync) return null;
  const v: GapView = { state: gap?.state ?? "none", lines: (gap?.words ?? []).filter((w) => !!w) };
  if (sync) {
    const failed = sync.state === "failed";
    v.sync = { line: failed ? [sync.error, sync.hint].filter(Boolean).join(" ") : sync.words ?? "", failed };
  }
  if (gap?.offer && gap.state !== "no_gap") {                // SEE1: whenever something is missing
    v.button = { label: gap.offer.label || SYNC_LABEL,
                 title: `${gap.offer.does} Needs ${gap.offer.delegated_scope} and ${gap.offer.role}.` };
  }
  return v.lines.length || v.sync || v.button ? v : null;
}
