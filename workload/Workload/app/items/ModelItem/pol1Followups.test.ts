// POL1: two follow-ups of rounds merged on 22 December 2026. BIN2's image columns said on the dry run's cards (only when
// the engine's answer carries them, so with KRUSGRAPH_BIN2 off nothing changes), and Onto's cheer memory kept on reopen.
import { describe, expect, it } from "vitest";
import { KINDS, cardFacts, modelFacts } from "./buildWords";
import { readCheered, cheeredBefore } from "./cheer";
import { BuildCard, OutputKind } from "./engineClient";
import { emptyDefinition, fromParts, toParts } from "./ModelItemDefinition";

function card(kind: OutputKind, answer: Record<string, unknown>): BuildCard {
  return {
    output: kind, label: KINDS.find((k) => k.kind === kind)!.label, type: "", name: `lh_${kind}`, dry_run: true, would: "create",
    updates_in_place: true, permissions: { needs: [], missing: null, execute: "" }, status: "done", answer,
  };
}

const GOLD_SAID = "Gold views gain a picture column next to each binary column: gold_stock_item.photo_image.";
const MODEL_SAID = "Pictures are shown from text columns with Data category Image URL: gold_stock_item.photo_image.";

describe("POL1: BIN2's image columns on the dry run's cards", () => {
  it("the gold views' card says the image columns, after the view count", () => {
    const facts = cardFacts(card("gold_views", { views: [{}, {}], image_columns: { columns: [{}], said: GOLD_SAID } }));
    expect(facts).toEqual(["2 gold view(s)", GOLD_SAID]);
  });
  it("the gold views' card is as before without image_columns, or with only clashes (said empty)", () => {
    expect(cardFacts(card("gold_views", { views: [{}, {}] }))).toEqual(["2 gold view(s)"]);
    expect(cardFacts(card("gold_views", { views: [{}], image_columns: { columns: [], said: "", clashes: [{}] } }))).toEqual(["1 gold view(s)"]);
  });
  it("the model's card says which columns show pictures, and nothing when there are none", () => {
    const base = { tables: 2, relationships_active: 1, measures: [] as unknown[], date_table: null as unknown };
    expect(modelFacts({ ...base, image_columns: { columns: [{}], said: MODEL_SAID } })).toContain(MODEL_SAID);
    expect(modelFacts(base)).toEqual(modelFacts({ ...base, image_columns: undefined }));
    expect(modelFacts(base).join(" ")).not.toContain("Image URL");
  });
});

describe("POL1: Onto's cheer memory survives a reopen", () => {
  it("outputs.cheered is kept by save and load, so a milestone does not cheer twice in one Create", () => {
    const def = emptyDefinition();
    const saved = { ...def, outputs: { ...def.outputs, cheered: { create: "c1", said: ["pipeline_succeeded", "agent_ready"] } } };
    const back = fromParts(toParts(saved));
    expect(back.outputs.cheered).toEqual({ create: "c1", said: ["pipeline_succeeded", "agent_ready"] });
    expect(cheeredBefore(readCheered(back.outputs.cheered), "c1", "pipeline_succeeded")).toBe(true);
  });
  it("a malformed record is dropped, and non-text milestones are left out", () => {
    const def = emptyDefinition();
    const bad = { ...def, outputs: { ...def.outputs, cheered: { said: ["agent_ready"] } as never } };
    expect(fromParts(toParts(bad)).outputs.cheered).toBeUndefined();
    const mixed = { ...def, outputs: { ...def.outputs, cheered: { create: "c2", said: ["agent_ready", 3] as never } } };
    expect(fromParts(toParts(mixed)).outputs.cheered).toEqual({ create: "c2", said: ["agent_ready"] });
    expect(fromParts(toParts(def)).outputs.cheered).toBeUndefined();
  });
});
