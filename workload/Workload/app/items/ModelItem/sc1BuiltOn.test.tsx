// @vitest-environment jsdom
// SC1: one dry run named two different sources for the semantic model. Change ("Choose what to build") said "Built on:
// the silver tables this build writes", while the dry run's diagram drew shop_lh_model as "Built on gold: reads the gold
// views …". The engine builds the model on the gold views when the build has the gold views or the pipeline
// (workload_api.model_on_gold, DPM1), and the diagram draws that; Change guessed from the silver tick. Now Change reads the
// same value as the diagram: the diagram's lines from gold views into the semantic model's box (flow.fixture.json is what
// data_flow.py sends today, tests/test_workload_build.py), and before any dry run the engine's own rule.
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { OutputsView } from "./ModelItemViews";
import { choicesFor } from "./buildWords";
import { builtOn, modelGoldEdges, modelOnGold } from "./ed1Words";
import type { DataFlow } from "./engineClient";
import type { OutputChoice, SourceDefinition } from "./ModelItemDefinition";
import fixture from "./flow.fixture.json";

const FLOW = fixture as unknown as DataFlow;
const SRC: SourceDefinition = { version: 1, platform: "fabric", workspaceId: "ws-src", itemId: "lh-1", itemType: "Lakehouse", displayName: "shop_lh", schema: "shop" };
const tick = (choices: OutputChoice[], kind: string, enabled: boolean) => choices.map((c) => (c.type === kind ? { ...c, enabled } : c));
/** The live build: silver, gold views, the pipeline, the semantic model and the data agent. */
const BUILD = ["silver_notebook", "gold_views", "pipeline", "semantic_model", "data_agent"]
  .reduce((cs, k) => tick(cs, k, true), choicesFor([], "shop_lh", { displayName: "shop_model", created: [] }));

function change(flow?: DataFlow | null, choices = BUILD): string {
  return renderToStaticMarkup(
    <OutputsView choices={choices} onChange={() => {}} created={[]} product={{ on: false, name: "" }} onProduct={() => {}}
      onOpen={() => {}} onPreview={() => {}} source={SRC} itemWorkspaceId="ws-item" onBuildIn={() => {}}
      onChooseTarget={() => {}} onPickModel={() => {}} changeOpen flow={flow} />
  );
}
/** How many "Built on" lines of Change say silver (the data agent's, the ontology's and, before SC1, the model's). */
const silverLines = (html: string) => (html.match(/Built on: the silver tables this build writes/g) ?? []).length;

describe("SC1: Change and the dry run's diagram say the same for the semantic model", () => {
  it("the diagram draws the model on gold, and Change says gold views from that same value", () => {
    const box = FLOW.nodes.find((n) => n.id === "item:semantic_model")!;
    expect(box.lines[0]).toMatch(/^Built on gold: reads the gold views/);
    expect(modelGoldEdges(FLOW).length).toBeGreaterThan(0);              // the value both read
    expect(modelOnGold(BUILD, FLOW)).toBe(true);
    const gold = BUILD.find((c) => c.type === "gold_views")!.name;
    expect(builtOn("semantic_model", BUILD, [], "shop_lh", FLOW)!.text).toBe(`Built on: the gold views this build writes (${gold})`);
    expect(change(FLOW)).toContain(`Built on: the gold views this build writes (${gold})`);
    const noGold: DataFlow = { ...FLOW, edges: FLOW.edges.filter((e) => !(e.to === "item:semantic_model" && e.from.startsWith("gold:"))) };
    expect(silverLines(change(FLOW))).toBe(silverLines(change(noGold)) - 1);   // the model's line is no longer one of them
  });

  it("before a dry run: the engine's rule (gold views or the pipeline in the build: gold)", () => {
    expect(builtOn("semantic_model", BUILD, [], "shop_lh")!.text).toMatch(/^Built on: the gold views this build writes/);
    const pipelineOnly = tick(BUILD, "gold_views", false);
    expect(modelOnGold(pipelineOnly)).toBe(true);
    const silverOnly = tick(tick(BUILD, "gold_views", false), "pipeline", false);
    expect(builtOn("semantic_model", silverOnly, [])!.text).toBe("Built on: the silver tables this build writes");
  });

  it("a diagram without gold lines into the model (a lakehouse without schemas): Change does not say gold either", () => {
    const noGold: DataFlow = { ...FLOW, edges: FLOW.edges.filter((e) => !(e.to === "item:semantic_model" && e.from.startsWith("gold:"))) };
    expect(modelOnGold(BUILD, noGold)).toBe(false);
    expect(builtOn("semantic_model", BUILD, [], "shop_lh", noGold)!.text).toBe("Built on: the silver tables this build writes");
  });

  it("gold views and the pipeline unticked after the dry run: the old diagram does not make Change say gold", () => {
    const silverOnly = tick(tick(BUILD, "gold_views", false), "pipeline", false);
    expect(modelOnGold(silverOnly, FLOW)).toBe(false);
  });

  it("the data agent keeps its own line (silver by default), as the diagram draws it", () => {
    expect(builtOn("data_agent", BUILD, [], "shop_lh", FLOW)!.text).toBe("Built on: the silver tables this build writes");
  });
});
