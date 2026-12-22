// ARCH1 (22 December 2026): Archive between Turn off and Delete from Fabric on the Data product page, shown only when the
// server offers it (KRUSGRAPH_ARCHIVE); receipts kept in outputs.json's archived[], Restore per archived item.
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { DataProductView } from "./DataProductView";
import { ArchiveReceipt } from "./ModelItemDefinition";
import { OUTPUTS, STATUS } from "./productPage.fixture";
import { RECEIPT_KEEP, RetireAnswer, resultWords, withArchived, withRestored } from "./productWords";

const RECEIPT: ArchiveReceipt = {
  action: "archive", receipt_id: "arc-0123456789abcdef",
  item: { id: "00000000-0000-4000-8000-000000000003", type: "Report", name: "demo_lh_report", workspace: "w" },
  folder_before: null, archive_folder: { id: "f", name: "_Archive" }, schedules: [], definition_digest: "sha256:ab",
  definition: { parts: [{ path: "def.json", payload: "e30=" }] }, at: "2026-12-22T10:00:00+00:00", by: "A Person",
};

const render = (props: Record<string, unknown>) =>
  renderToStaticMarkup(React.createElement(DataProductView, { productName: "Shop sales", outputs: OUTPUTS, status: STATUS, ...props }));

describe("Archive on the Data product page", () => {
  it("is not offered when the server does not offer it: Turn off and Delete as before", () => {
    const html = render({});
    expect(html).not.toContain("Archive: see the dry run");
    expect(html).toContain("2. Delete from Fabric: see the dry run");
  });

  it("sits between Turn off and Delete when the server offers it", () => {
    const html = render({ status: { ...STATUS, archive: true } });
    const off = html.indexOf("1. Turn off"), arc = html.indexOf("2. Archive: see the dry run"), del = html.indexOf("3. Delete from Fabric");
    expect(off).toBeGreaterThan(0);
    expect(arc).toBeGreaterThan(off);
    expect(del).toBeGreaterThan(arc);
    expect(html).toContain("Nothing is deleted, and Restore puts it back.");
  });

  it("lists archived items with a Restore dry run", () => {
    const html = render({ status: { ...STATUS, archive: true }, outputs: { ...OUTPUTS, archived: [RECEIPT] } });
    expect(html).toContain("Restore demo_lh_report: see the dry run");
    expect(html).toContain("Archived 2026-12-22 by A Person");
  });

  it("asks for the typed name before Archive runs", () => {
    const r: RetireAnswer = { scope: "archive", leftovers: false, dry_run: true, product: "Shop sales", words: "1 item(s) would be archived",
      keeps: "Archive deletes nothing", confirm: "arc-1", refused: [], preview: "Fabric's folders API is a preview",
      steps: [{ id: RECEIPT.item.id, name: "demo_lh_report", type: "Report", words: "Save the definition, move it into _Archive" }] };
    const html = render({ status: { ...STATUS, archive: true }, retire: r });
    expect(html).toContain("Type the data product&#x27;s name, Shop sales, to archive 1 item(s)");
    expect(html).toMatch(/<button[^>]*disabled=""[^>]*>Archive 1 item\(s\) now/);
    expect(html).toContain("Fabric&#x27;s folders API is a preview");
  });

  it("keeps receipts in archived[], drops a too-large definition, and takes a restored one out", () => {
    const big = { ...RECEIPT, definition: { parts: [{ path: "x", payload: "a".repeat(RECEIPT_KEEP) }] } };
    const o = withArchived(OUTPUTS, [big]);
    expect(o.archived).toHaveLength(1);
    expect(o.archived![0].definition).toBeUndefined();
    expect(o.archived![0].definition_digest).toBe("sha256:ab");
    expect(withArchived(OUTPUTS, [RECEIPT]).archived![0].definition).toBeDefined();
    expect(withRestored(o, [RECEIPT.item.id]).archived).toEqual([]);
    expect(resultWords({ result: "archived" })).toContain("_Archive");
    expect(resultWords({ result: "restored" })).toContain("read back");
  });
});
