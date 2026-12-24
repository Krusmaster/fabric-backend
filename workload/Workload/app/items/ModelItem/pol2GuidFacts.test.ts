// 2026-12-23, round POL2: GUID1 (#549) said its uniqueidentifier columns in the semantic model's dry run summary
// (guid_columns_left_out, and guid_columns_as_text with KRUSGRAPH_GUID1 on), but the editor's dry-run card did not show
// them. The lines are the engine's own `said` (fabric_backend/guid_columns.py), shown only when the summary carries them.
import { describe, expect, it } from "vitest";
import { modelFacts } from "./buildWords";

const LEFT_OUT = "GUID (uniqueidentifier) columns are not allowed in a Direct Lake table; Krusgraph left out: customer.row_guid.";
const AS_TEXT = "GUID (uniqueidentifier) columns stay in the model as text: the silver notebook writes each as its 36-character text "
  + "(KRUSGRAPH_GUID1), so Direct Lake reads a string: customer.row_guid.";
const base = { tables: 2, relationships_active: 1, measures: [] as unknown[], date_table: null as unknown };

describe("POL2: GUID1's columns on the semantic model's dry-run card", () => {
  it("says which GUID columns were left out, after the binary columns' line", () => {
    const binary = "Binary columns are not allowed in a Direct Lake table; Krusgraph left out: customer.photo.";
    const facts = modelFacts({ ...base, binary_columns_left_out: { columns: [{}], said: binary },
      guid_columns_left_out: { columns: [{ table: "customer", column: "row_guid" }], keys: [], relationships: [], said: LEFT_OUT } });
    expect(facts).toContain(LEFT_OUT);
    expect(facts.indexOf(LEFT_OUT)).toBe(facts.indexOf(binary) + 1);
  });

  it("says the GUID columns stay as text when the engine kept them (KRUSGRAPH_GUID1 on, a model on silver or gold)", () => {
    const facts = modelFacts({ ...base, guid_columns_as_text: { columns: [{ table: "customer", column: "row_guid" }], said: AS_TEXT } });
    expect(facts).toContain(AS_TEXT);
    expect(facts).not.toContain(LEFT_OUT);
  });

  it("is as before without them, or with an empty or missing said", () => {
    const before = modelFacts(base);
    expect(modelFacts({ ...base, guid_columns_left_out: undefined, guid_columns_as_text: undefined })).toEqual(before);
    expect(modelFacts({ ...base, guid_columns_left_out: { columns: [], said: "" }, guid_columns_as_text: { columns: [] } })).toEqual(before);
    expect(before.join(" ")).not.toContain("GUID");
  });
});
