// SD1: the Update's dry run of a semantic model shows the diff against the model in Fabric (modelDiff.ts, ModelDiffList.tsx),
// grouped added / changed / removed, with what the live model has outside the plan marked in words and with a mark.
// The diff itself is the engine's (verify_build.semantic_model_diff); the fixture is its answer for the same case as
// tests/test_sd1_model_diff.py. Synthetic shop names only.
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { DataProductView } from "./DataProductView";
import { ModelDiffList } from "./ModelDiffList";
import { ModelDiff, diffShown } from "./modelDiff";
import { MODEL_DIFF, OUTPUTS, STATUS, UPDATES_DIFF, UPDATE_DIFF_CARDS } from "./productPage.fixture";
import { NOT_CHECKED, outOfDate } from "./productWords";

describe("the diff's words", () => {
  it("groups added, changed and removed, and marks what was added outside Krusgraph", () => {
    const d = diffShown({ diff_state: "compared", diff_summary: MODEL_DIFF.summary, diff: MODEL_DIFF })!;
    expect(d.summary).toBe("Update would add 2 measures, change 1 relationship, and remove 1 measure added outside the plan: [Margin %].");
    expect(d.groups.map((g) => g.title)).toEqual(["Added (2)", "Changed (1)", "Removed by the update (1)"]);
    expect(d.groups[0].lines.map((l) => l.text)).toEqual(["Measure [Average order] on orders", "Measure [Order count] on orders"]);
    expect(d.groups[1].lines[0].text).toBe("Relationship order_items.product_id → products.product_id: active → inactive");
    expect(d.groups[2].lines).toEqual([{ text: "Measure [Margin %] on orders (added outside Krusgraph)", outside: true }]);
    expect(d.outsideNote).toContain("the update removes these");
  });

  it("says new item, not compared and nothing to change in one line, with no lists", () => {
    expect(diffShown({ diff_state: "new_item", diff: null, diff_summary: "New item: no semantic model named 'x' is in the workspace, so there is nothing to compare." }))
      .toMatchObject({ state: "new_item", groups: [] });
    const refused = diffShown({ diff_state: "not_compared", diff: null, diff_summary: "Not compared: reading its definition (getDefinition) was refused (HTTP 403)." })!;
    expect(refused.state).toBe("not_compared");
    expect(refused.summary).toMatch(/^Not compared:/);
    const same: ModelDiff = { ...MODEL_DIFF, added: { tables: [], columns: [], relationships: [], measures: [] }, changed: { tables: [], columns: [], relationships: [], measures: [] },
      removed: { tables: [], columns: [], relationships: [], measures: [] }, outside_plan: { ...MODEL_DIFF.outside_plan, items: [] }, changes_nothing: true,
      summary: "Update would change nothing: the live model already has this definition's tables, columns, relationships and measures." };
    const none = diffShown({ diff_state: "compared", diff_summary: same.summary, diff: same })!;
    expect(none.changesNothing).toBe(true);
    expect(none.groups).toEqual([]);
    expect(none.outsideNote).toBeUndefined();
  });

  it("is absent for an answer without it (another output, an older engine)", () => {
    expect(diffShown(undefined)).toBeUndefined();
    expect(diffShown({ parts: {} })).toBeUndefined();
  });
});

describe("the Data product page's Update", () => {
  it("carries the diff on the model's row after its dry run", () => {
    const [model, silver] = outOfDate(UPDATE_DIFF_CARDS);
    expect(model.kind).toBe("differs");
    expect(model.actions).toEqual(["confirm_update"]);
    expect(model.words).toContain("compared with the model in Fabric, is below; nothing was written yet");
    expect(model.diff?.groups).toHaveLength(3);
    expect(silver.diff).toBeUndefined();
  });

  it("lists the diff above Update in Fabric, the removed hand-made measure marked", () => {
    const html = renderToStaticMarkup(React.createElement(DataProductView,
      { productName: "Shop sales", outputs: OUTPUTS, status: STATUS, health: NOT_CHECKED, updates: UPDATES_DIFF }));
    const at = (s: string) => html.indexOf(s);
    expect(at('data-model-diff="compared"')).toBeGreaterThan(-1);
    expect(at("Added (2)")).toBeLessThan(at("Changed (1)"));
    expect(at("Changed (1)")).toBeLessThan(at("Removed by the update (1)"));
    expect(at("Removed by the update (1)")).toBeLessThan(at("Update demo_lh_model in Fabric"));
    expect(html).toMatch(/<li data-outside="">[^]*?aria-hidden="true">!<\/span><strong>Measure \[Margin %\] on orders \(added outside Krusgraph\)<\/strong><\/li>/);
  });

  it("renders on its own for an output card, the same words", () => {
    const html = renderToStaticMarkup(React.createElement(ModelDiffList, { diff: diffShown({ diff_state: "compared", diff_summary: MODEL_DIFF.summary, diff: MODEL_DIFF })!, name: "demo_lh_model" }));
    expect(html).toContain("Update would add 2 measures");
    expect(html).toContain('aria-label="Removed by the update (1): demo_lh_model"');
  });
});
