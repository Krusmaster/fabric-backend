import React from "react";
import { describe, expect, it, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { gapView, SYNC_LABEL } from "./tableGap";
import { TableGapNotice } from "./TableGapNotice";
import type { TableGap } from "./engineClient";

const offer = { label: "Sync SQL endpoint", does: "Asks Fabric once to sync.", delegated_scope: "Item.ReadWrite.All",
  role: "Contributor or higher on the workspace" };
const gap: TableGap = { state: "gap", missing: ["a", "b", "c"], offer,
  words: ["3 tables in the lakehouse are not yet visible through its SQL analytics endpoint: a, b, c. Sync the endpoint, then read again."] };

describe("TBL1 tables the SQL analytics endpoint does not show yet", () => {
  it("says the engine's sentence and offers the button on a gap", () => {
    const v = gapView(gap)!;
    expect(v.lines[0]).toContain("a, b, c");
    expect(v.button?.label).toBe(SYNC_LABEL);
    expect(v.button?.title).toContain("Item.ReadWrite.All");
  });
  it("offers the button whenever something is missing, and only with the engine's offer", () => {
    expect(gapView({ state: "skipped", words: ["This lakehouse has schemas"], offer })?.button).toBeDefined();
    expect(gapView({ state: "not_tables", words: ["Not a table (no Delta log): sub"], offer })?.button).toBeDefined();
    expect(gapView({ state: "not_tables", words: ["Not a table (no Delta log): sub"] })?.button).toBeUndefined();
    expect(gapView({ state: "no_gap", words: [], offer })).toBeNull();
    expect(gapView(undefined, undefined)).toBeNull();
  });
  it("says a failed sync plainly, with its hint", () => {
    const v = gapView(undefined, { state: "failed", kind: "consent", error: "Your sign-in does not carry Item.ReadWrite.All.", hint: "An administrator grants it." })!;
    expect(v.sync).toEqual({ line: "Your sign-in does not carry Item.ReadWrite.All. An administrator grants it.", failed: true });
    expect(gapView(undefined, { state: "synced", words: "Fabric synced the SQL analytics endpoint's metadata." })!.sync?.failed).toBe(false);
  });
  it("draws the note and the button, and only the click asks for a sync", () => {
    const onSync = vi.fn();
    const html = renderToStaticMarkup(<TableGapNotice gap={gap} onSync={onSync} />);
    expect(html).toContain("not yet visible through its SQL analytics endpoint");
    expect(html).toContain("Sync SQL endpoint");
    expect(onSync).not.toHaveBeenCalled();
    expect(renderToStaticMarkup(<TableGapNotice gap={null} onSync={onSync} />)).toBe("");
  });
});
