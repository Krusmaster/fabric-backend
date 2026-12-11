// CS1: "what has changed since last time" on the Data product page (sinceLast.ts, SinceLastPanel.tsx). The comparison is
// the engine's (fabric_backend/since_last.py); the answers below are its shape for the synthetic shop, as
// tests/test_cs1_since_last.py checks it. Names and counts, no row value.
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { DataProductView } from "./DataProductView";
import { OUTPUTS, STATUS } from "./productPage.fixture";
import { NOT_CHECKED } from "./productWords";
import { SinceLast, sinceShown } from "./sinceLast";

const OPENED: SinceLast = {
  state: "compared", changed: true,
  say: "Since the plan saved in this Krusgraph item (2026-12-01T08:00Z): 1 table removed, 1 new column.",
  lines: ["Tables removed: returns.", "New columns: orders.channel."],
  not_compared: ["The checks were not counted against the rows again here: each check is as the file last recorded it."],
};
const CHECKED: SinceLast = {
  state: "compared", changed: false, say: "Since the plan saved in this Krusgraph item: no table, column or key changed.",
  lines: [], not_compared: [],
  checks_now_failing: [{ id: "rel:orders.customer_id>customers", what: "link orders.customer_id -> customers", before: "passed" }],
};

describe("the words", () => {
  it("says the changes on opening and that the checks were not counted again", () => {
    const s = sinceShown(OPENED)!;
    expect(s.say).toBe(OPENED.say);
    expect(s.lines).toEqual(OPENED.lines);
    expect(s.notes[0]).toMatch(/not counted against the rows again/);
    expect(s.offerUpdate).toBe(true);
  });

  it("adds the checks that now fail once the rows are counted, and drops the not-counted note", () => {
    const s = sinceShown(OPENED, CHECKED)!;
    expect(s.say).toBe("Since the plan saved in this Krusgraph item (2026-12-01T08:00Z): 1 table removed, 1 new column; 1 check now fails.");
    expect(s.lines).toContain("Checks that now fail: link orders.customer_id -> customers.");
    expect(s.notes).toEqual([]);
  });

  it("shows nothing without a saved plan and says plainly what could not be compared", () => {
    expect(sinceShown(undefined)).toBeUndefined();
    expect(sinceShown({ state: "no_saved_plan", changed: false, say: "No saved review.", lines: [], not_compared: [] })).toBeUndefined();
    const n = sinceShown({ state: "not_compared", changed: false, say: "Not compared: the saved plan is for another schema (crm).", lines: [], not_compared: [] })!;
    expect(n.say).toMatch(/^Not compared:/);
    expect(n.offerUpdate).toBe(false);
  });

  it("offers no update when nothing changed", () => {
    expect(sinceShown({ ...CHECKED, checks_now_failing: [] })!.offerUpdate).toBe(false);
  });
});

describe("the Data product page", () => {
  it("shows the panel with one button, a dry run of the update, before Update", () => {
    const html = renderToStaticMarkup(React.createElement(DataProductView,
      { productName: "Shop sales", outputs: OUTPUTS, status: STATUS, health: NOT_CHECKED, sinceLast: sinceShown(OPENED), onCheckUpdates: () => undefined }));
    expect(html).toContain('<h3 id="kg-dp-since">Since last time</h3>');
    expect(html).toContain("Tables removed: returns.");
    expect(html.match(/Dry run the update/g)).toHaveLength(1);
    expect(html.indexOf("Dry run the update")).toBeLessThan(html.indexOf('id="kg-dp-update"'));
    expect(html).toContain("The dry run changes nothing in Fabric");
  });

  it("is absent without a saved plan", () => {
    const html = renderToStaticMarkup(React.createElement(DataProductView,
      { productName: "Shop sales", outputs: OUTPUTS, status: STATUS, health: NOT_CHECKED }));
    expect(html).not.toContain("Since last time");
  });
});
