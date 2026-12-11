// MLF (docs/SMOOTH/MULTI-SOURCE-WORKLOAD.md, round MLB2's "not done"): the schema shortcuts round MLB2 made are sent to
// Verify what was built, which reads each one back (one GET) and compares it with its dry run, and the Data product page
// lists them read-only: source workspace / lakehouse / schema → the schema in the product lakehouse. No button, no
// checkbox: Retire never touches a shortcut.
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { DataProductView } from "./DataProductView";
import { OutputsDefinition, ShortcutRecord, emptyDefinition, withShortcuts } from "./ModelItemDefinition";
import { SHORTCUTS_HEADING, shortcutRows } from "./productWords";
import { VerifyResult, verifyBody } from "./verifyBuilt";

const WS = "11111111-1111-1111-1111-111111111111";
const SAP = "22222222-2222-2222-2222-222222222222";
const CRM = "55555555-5555-5555-5555-555555555555";
const PRODUCT = "77777777-7777-7777-7777-777777777777";
const A = "sap_lh_sap_silver";
const B = "crm_lh_crm_silver";

const rec = (name: string, item: string, schema: string, source?: ShortcutRecord["source"]): ShortcutRecord => ({
  type: "Shortcut", id: `${PRODUCT}/Tables/${name}`, name, workspace: WS, path: "Tables",
  target: { oneLake: { workspaceId: WS, itemId: item, path: `Tables/${schema}` } }, ...(source ? { source } : {}),
});

function outputs(): OutputsDefinition {
  const o = emptyDefinition().outputs;
  return withShortcuts(o, [rec(A, SAP, "sap_silver", { workspace: "ws", lakehouse: "sap_lh", schema: "sap_silver" }), rec(B, CRM, "crm_silver")]);
}

describe("MLF: the shortcuts in Verify and on the Data product page", () => {
  it("keeps the source names with each shortcut, and only whole ones", () => {
    const o = outputs();
    expect(o.shortcuts!.map((s) => s.source)).toEqual([{ workspace: "ws", lakehouse: "sap_lh", schema: "sap_silver" }, undefined]);
    const bad = withShortcuts(o, [{ ...rec(A, SAP, "sap_silver"), source: { workspace: "ws", lakehouse: "", schema: "x" } }]);
    expect(bad.shortcuts!.find((s) => s.name === A)!.source).toBeUndefined();
  });

  it("says where each shortcut points: names when kept, ids for an older record", () => {
    expect(shortcutRows(outputs())).toEqual([
      { key: `${PRODUCT}/Tables/${A}`, name: A, from: "ws / sap_lh / sap_silver", to: `schema ${A}` },
      { key: `${PRODUCT}/Tables/${B}`, name: B, from: `workspace ${WS} / item ${CRM} / crm_silver`, to: `schema ${B}` },
    ]);
    expect(shortcutRows(emptyDefinition().outputs)).toEqual([]);
  });

  it("lists them on the Data product page with no action, and leaves the page as before without them", () => {
    const html = renderToStaticMarkup(<DataProductView productName="sales" outputs={outputs()} />);
    const section = html.slice(html.indexOf("data-shortcuts"), html.indexOf("kg-dp-update"));
    expect(section).toContain(SHORTCUTS_HEADING);
    expect(section).toContain("ws / sap_lh / sap_silver");
    expect(section).toContain(`schema ${A}`);
    expect(section).toContain(`item ${CRM} / crm_silver`);
    expect(section).toContain("never deletes a shortcut");
    expect(section).not.toMatch(/<button|<input/);
    const none = renderToStaticMarkup(<DataProductView productName="sales" outputs={emptyDefinition().outputs} />);
    expect(none).not.toContain("data-shortcuts");
  });

  it("sends the shortcuts to Verify what was built beside the created items", () => {
    const o = outputs();
    const body = verifyBody({ workspace: WS, source: PRODUCT }, { format: "krusgraph-review" }, o, "item-1") as Record<string, unknown>;
    expect(body.shortcuts).toEqual(o.shortcuts);
    expect(body.created).toEqual([]);
    expect(body.item_id).toBe("item-1");
    expect((verifyBody({}, null, { created: [] }) as Record<string, unknown>).shortcuts).toEqual([]);
  });

  it("shows a shortcut's line as the engine said it", () => {
    const html = renderToStaticMarkup(<VerifyResult answer={{ label: "A check by rules", summary: "2 item(s)", counts: { items: 2 }, lines: [
      { item: A, kind: "shortcut", state: "verified", said: `${A} (schema shortcut): verified. Present, pointing at ws / sap_lh / sap_silver as the dry run said.` },
      { item: B, kind: "shortcut", state: "differs", said: `${B} (schema shortcut): differs. Missing: Fabric has no shortcut Tables/${B}.` },
    ] }} />);
    expect(html.indexOf(B)).toBeLessThan(html.indexOf(`${A} (schema shortcut)`));   // what differs first
    expect(html).toContain("Missing: Fabric has no shortcut");
  });
});
