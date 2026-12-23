// DPO1 (23 December 2026): About this data product on the Data product page: purpose, stated refresh and contact kept in
// outputs.json `about` across save and load, sent only when typed, and the section shown only when the server offers it
// (KRUSGRAPH_DPO1) or the item already keeps an About. With neither, the page is the same markup as before.
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { aboutContract, aboutRequest, aboutShown, cleanAbout, refreshWords, withAbout } from "./aboutProduct";
import { DataProductView } from "./DataProductView";
import { OutputsDefinition, ReviewFile, emptyDefinition, fromParts, toParts } from "./ModelItemDefinition";
import { OUTPUTS, STATUS } from "./productPage.fixture";

const REVIEW = {
  format: "krusgraph-review", version: 1, plan_id: "plan-0123abcd", source: { source: "shop_lh", schema: "dbo" },
  snapshot: { tables: { orders: { columns: { order_id: "int", customer_id: "int" } }, customers: { columns: { customer_id: "int", name: "varchar" } } } },
  items: [
    { id: "key:orders", type: "key", rule: "K1", columns: ["order_id"], table: "orders", review: "accepted",
      check: { status: "passed", checked_at: "2026-12-20T10:00:00Z" } },
    { id: "key:customers", type: "key", rule: "K2", columns: ["customer_id"], table: "customers", review: "proposed",
      check: { status: "failed", checked_at: "2026-12-21T09:30:00Z" } },
    { id: "rel:orders.customer_id>customers", type: "relationship", rule: "R1", columns: ["customer_id"], source: "orders",
      target: "customers", review: "accepted" },
  ],
} as unknown as ReviewFile;

const render = (outputs: OutputsDefinition, about?: boolean, review?: ReviewFile) => renderToStaticMarkup(
  React.createElement(DataProductView, { productName: "Shop sales", outputs, status: { ...STATUS, ...(about ? { about } : {}) }, review }));

describe("DPO1: outputs.json about", () => {
  it("is kept by save and load, and dropped when nothing typed is left", () => {
    const def = emptyDefinition();
    const saved = { ...def, outputs: withAbout(def.outputs, { purpose: "  Sales  per order\nfor finance. ", refresh: "daily", contact: "" }, "me", "2026-12-23T08:00:00Z") };
    expect(saved.outputs.about).toEqual({ purpose: "Sales per order for finance.", refresh: "daily", at: "2026-12-23T08:00:00Z", by: "me" });
    expect(fromParts(toParts(saved)).outputs.about).toEqual(saved.outputs.about);
    expect(withAbout(saved.outputs, { purpose: "", refresh: "", contact: "" }, "me", "x").about).toBeUndefined();
    expect("about" in withAbout(saved.outputs, {}, "me", "x")).toBe(false);
  });

  it("a definition without about saves and loads byte for byte as before", () => {
    const def = emptyDefinition();
    expect(toParts(fromParts(toParts(def)))).toEqual(toParts(def));
    expect(fromParts(toParts(def)).outputs.about).toBeUndefined();
  });

  it("reads a hand-edited about safely: text only, within the limits", () => {
    expect(cleanAbout({ purpose: 3, refresh: ["x"], contact: "" })).toBeUndefined();
    expect(cleanAbout({ purpose: "x".repeat(400) })!.purpose!.length).toBe(300);
    expect(cleanAbout("about")).toBeUndefined();
  });

  it("is sent with the owner only when something is typed", () => {
    const outputs = { ...OUTPUTS, product: { ...OUTPUTS.product!, owner: "Alpha Owner" } };
    expect(aboutRequest(outputs)).toBeUndefined();
    expect(aboutRequest({ ...outputs, about: { contact: "data@alpha.example", at: "t" } })).toEqual({ contact: "data@alpha.example", owner: "Alpha Owner" });
  });

  it("says a stated refresh as the owner's words", () => {
    expect(refreshWords("daily")).toBe("daily, as the owner states");
    expect(refreshWords("after month end")).toBe("\u201cafter month end\u201d, as the owner states");
  });
});

describe("DPO1: the contract from review.json", () => {
  it("lists each key with its rule and last check, the latest count, and the tables with their columns", () => {
    const c = aboutContract(REVIEW);
    expect(c.keys).toEqual([
      { table: "orders", columns: ["order_id"], rule: "K1", check: "passed", checkedAt: "2026-12-20T10:00:00Z" },
      { table: "customers", columns: ["customer_id"], rule: "K2", check: "failed", checkedAt: "2026-12-21T09:30:00Z" },
    ]);
    expect(c.checkedOn).toBe("2026-12-21T09:30:00Z");
    expect(c.tables).toEqual([{ table: "customers", columns: ["customer_id", "name"] }, { table: "orders", columns: ["order_id", "customer_id"] }]);
    expect(aboutContract(undefined)).toEqual({ keys: [], tables: [] });
  });
});

describe("DPO1: the section on the Data product page", () => {
  it("is not there with the switch off and nothing saved: the same markup as before", () => {
    expect(aboutShown(undefined, OUTPUTS)).toBe(false);
    const before = renderToStaticMarkup(React.createElement(DataProductView, { productName: "Shop sales", outputs: OUTPUTS, status: STATUS }));
    expect(render(OUTPUTS, undefined, REVIEW)).toBe(before);
    expect(before).not.toContain("About this data product");
  });

  it("shows when the server offers it, with the contract", () => {
    const html = render(OUTPUTS, true, REVIEW);
    expect(html).toContain("About this data product");
    expect(html).toContain("Save About");
    expect(html).toContain("Keys, last counted 2026-12-21T09:30:00Z:");
    expect(html).toContain("<td>order_id</td><td>K1</td><td>holds</td>");
  });

  it("shows what the item keeps even when the server no longer offers it", () => {
    const html = render({ ...OUTPUTS, about: { purpose: "Sales per order.", refresh: "hourly" } }, undefined, REVIEW);
    expect(html).toContain("Sales per order.");
    expect(html).toContain("Refreshed hourly, as the owner states");
  });
});
