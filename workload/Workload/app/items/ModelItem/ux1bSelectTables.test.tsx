// @vitest-environment jsdom
// 2026-12-23, round UX1b: opening an item never writes without a click. Before, reopening an item whose pipeline run
// succeeded while it was closed, with the data agent's tables not all selected, sent the agent's step again with
// select_tables (a dry_run:false request) by itself. With the real editor rendered and the engine mocked (no network):
// reopening sends no request that writes; the Data product page it lands on and the agent's card show Select tables now
// as the primary button with one line saying why; a click sends select_tables exactly once.
import React from "react";
import { createRoot, Root } from "react-dom/client";
import { act } from "react-dom/test-utils";
import { MemoryRouter, Route } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { BuildCard, OutputRequest } from "./engineClient";

const WS = "11111111-1111-1111-1111-111111111111";
const LH = "22222222-2222-2222-2222-222222222222";
const ITEM = "33333333-3333-3333-3333-333333333333";
const AGENT = "44444444-4444-4444-4444-444444444444";
const PIPE = "55555555-5555-5555-5555-555555555555";
const SEVEN = ["addresses", "audit_log", "categories", "customers", "order_items", "orders", "products"];

function agentCard(selected: number): BuildCard {
  return {
    output: "data_agent", label: "Data agent", type: "DataAgent", name: "demo_lh_agent", dry_run: false, would: "create",
    updates_in_place: true, permissions: { needs: [], missing: null, execute: "" },
    created: [{ type: "DataAgent", id: AGENT, name: "demo_lh_agent", workspace: WS, output: "data_agent" }],
    agent: { layer: "silver", publish: false, copilot: false, where_examples: "",
      selection: { layer: "silver", schema: "silver", selected, deselected: 0, one_layer: false, words: "", total: 7,
        missing: selected ? [] : SEVEN } },
  } as unknown as BuildCard;
}
function pipelineCard(): BuildCard {
  return {
    output: "pipeline", label: "Pipeline", type: "DataPipeline", name: "demo_lh_pipeline", dry_run: false, would: "create",
    updates_in_place: true, permissions: { needs: [], missing: null, execute: "" },
    created: [{ type: "DataPipeline", id: PIPE, name: "demo_lh_pipeline", workspace: WS, output: "pipeline" }],
  } as unknown as BuildCard;
}

vi.mock("./engineClient", async (orig) => {
  const real = await orig<typeof import("./engineClient")>();
  return {
    ...real,
    access: vi.fn(async () => null),
    schemas: vi.fn(async () => ({ schemas: [{ schema: "dbo", tables: 3 }], preselect: "dbo", note: "" })),
    review: vi.fn(async () => ({ review: { format: "krusgraph-review", version: 1, plan_id: "p1", source: { schema: "dbo" }, items: [] },
      summary: "", attention: [] as string[], note: "", counts: { keys: 0, relationships: 0, review: {}, open_questions: 0 } })),
    buildMany: vi.fn(async () => { throw new Error("not in this test"); }),
    buildOne: vi.fn(async (_wc: unknown, _s: unknown, o: OutputRequest) => ({ dry_run: false, outputs: [agentCard(7)], order: [o.kind],
      refused: 0, left_out_by_review: [] as unknown[], note: "1 of 1 output(s) built.", created: agentCard(7).created })),
    // the reopened item's cards from what it built: no tool runs (workload_api, finish)
    finish: vi.fn(async () => ({ dry_run: false, outputs: [pipelineCard(), agentCard(0)], order: ["pipeline", "data_agent"], refused: 0,
      left_out_by_review: [] as unknown[], note: "2 of 2 output(s) are in Fabric.", flow: null })),
    updateOne: vi.fn(async () => { throw new Error("not in this test"); }),
    itemOperations: vi.fn(async () => ({ operations: [] as unknown[] })),
  };
});

import { ModelItemEditor } from "./ModelItemEditor";
import { EditorErrorBoundary } from "./EditorErrorBoundary";
import { encodeJson } from "./ModelItemDefinition";
import { SELECT_AFTER_RUN_LINE } from "./afterRun";
import * as engine from "./engineClient";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const part = (path: string, v: unknown) => ({ path, payload: encodeJson(v), payloadType: "InlineBase64" });
const state: { tries?: number } = {};

function outputsJson() {
  const outputs = [{ kind: "pipeline", name: "demo_lh_pipeline" }, { kind: "data_agent", name: "demo_lh_agent" }];
  return {
    version: 1,
    outputs: [{ type: "pipeline", name: "demo_lh_pipeline", enabled: true }, { type: "data_agent", name: "demo_lh_agent", enabled: true }],
    created: [...pipelineCard().created!, ...agentCard(0).created!],
    create_run: { id: "c1", at: "2026-12-22T10:00:00.000Z", outputs, ops: {}, finished: true },
    // the run succeeded while the item was closed
    pipeline_jobs: { runs: [{ run_id: "r1", pipeline_id: PIPE, pipeline: "demo_lh_pipeline", workspace: WS, status: "Succeeded",
      at: "2026-12-22T10:06:00.000Z" }], schedules: [] as unknown[] },
    ...(state.tries !== undefined ? { agent_tables: { tries: state.tries, at: "2026-12-22T10:07:00.000Z" } } : {}),
  };
}

function client() {
  return {
    itemCrud: {
      getItem: vi.fn(async () => ({ item: { id: ITEM, workspaceId: WS, displayName: "Model 1", type: "Org.Krusgraph.Model" } })),
      getItemDefinition: vi.fn(async () => ({ definition: { parts: [
        part("item.json", { version: 1, format: "krusgraph-model", view: "result" }),
        part("source.json", { version: 1, platform: "fabric", workspaceId: WS, itemId: LH, itemType: "Lakehouse", displayName: "demo_lh", schema: "dbo" }),
        part("outputs.json", outputsJson()),
        part("review.json", { format: "krusgraph-review", version: 1, plan_id: "p1", source: {}, items: [] }),
      ] } })),
      updateItemDefinition: vi.fn(async () => ({})),
    },
    datahub: { openDialog: vi.fn() },
    notification: { open: vi.fn(async () => ({})) },
    navigation: { navigate: vi.fn() },
  };
}

let host: HTMLDivElement;
let root: Root;
beforeEach(() => {
  host = document.createElement("div");
  document.body.appendChild(host);
  root = createRoot(host);
  vi.clearAllMocks();
  delete state.tries;
});
afterEach(() => {
  act(() => root.unmount());
  host.remove();
});

async function flush() {
  for (let i = 0; i < 8; i++) await act(async () => { await new Promise((r) => setTimeout(r, 0)); });
}
const calls = (f: unknown) => (f as { mock: { calls: unknown[][] } }).mock.calls;
/** Every engine request that writes in Fabric: a build step (dry_run:false; select_tables is one), an update, a Create. */
function writes(): number {
  return calls(engine.buildOne).length + calls(engine.updateOne).length + calls(engine.buildMany).filter((c) => c[4] === false).length;
}
function selectButtons(): HTMLButtonElement[] {
  return Array.from(host.querySelectorAll("button")).filter((b) => (b.textContent ?? "").trim() === "Select tables now") as HTMLButtonElement[];
}
function button(text: RegExp): HTMLButtonElement {
  const b = Array.from(host.querySelectorAll("button")).find((x) => text.test((x.textContent ?? "").trim())) as HTMLButtonElement | undefined;
  if (!b) throw new Error(`no button ${text} in: ${host.textContent}`);
  return b;
}

async function open() {
  const wc = client();
  await act(async () => {
    root.render(
      <MemoryRouter initialEntries={[`/ModelItem-editor/${ITEM}`]}>
        <Route path="/ModelItem-editor/:itemObjectId">
          <EditorErrorBoundary><ModelItemEditor workloadClient={wc as never} /></EditorErrorBoundary>
        </Route>
      </MemoryRouter>
    );
  });
  await flush();
  return wc;
}

describe("UX1b: reopening after a run that succeeded sends nothing; Select tables now waits for a click", () => {
  it("reopening sends no request that writes: no dry_run:false step, no select_tables", async () => {
    await open();
    expect(calls(engine.finish).length).toBe(1);                // the cards are read again, as before
    await flush();
    expect(writes()).toBe(0);
    expect(calls(engine.buildOne)).toEqual([]);
    expect(calls(engine.buildMany).filter((c) => c[4] === false)).toEqual([]);
  });

  it("the Data product page it lands on shows Select tables now as the primary button, with the line saying why", async () => {
    await open();
    const box = host.querySelector("[data-ux1b='select-tables-notice']");
    expect(box, host.textContent ?? "").not.toBeNull();
    expect(box!.textContent).toContain(SELECT_AFTER_RUN_LINE);
    expect(SELECT_AFTER_RUN_LINE).toBe("The pipeline has finished; the data agent's tables can be selected now.");
    const b = selectButtons();
    expect(b.length).toBe(1);
    expect(box!.contains(b[0])).toBe(true);
    expect(b[0].getAttribute("data-appearance")).toBe("primary");
    expect(writes()).toBe(0);
  });

  it("the agent's card on the result shows it too, as its primary button with the line, and still sends nothing", async () => {
    await open();
    await act(async () => { button(/^Back to the result$/).click(); });
    await flush();
    const box = host.querySelector("[data-ux1b='select-tables']");
    expect(box, host.textContent ?? "").not.toBeNull();
    expect(box!.textContent).toContain(SELECT_AFTER_RUN_LINE);
    const b = Array.from(box!.querySelectorAll("button")).filter((x) => (x.textContent ?? "").trim() === "Select tables now");
    expect(b.length).toBe(1);
    expect(b[0].getAttribute("data-appearance")).toBe("primary");
    expect(writes()).toBe(0);
    await act(async () => { b[0].click(); });
    await flush();
    expect(calls(engine.buildOne).length).toBe(1);
    expect(calls(engine.buildOne)[0][7]).toMatchObject({ select_tables: true, after_run: { status: "Succeeded" } });
  });

  it("a click sends select_tables exactly once, as before, and shows the agent's card", async () => {
    await open();
    await act(async () => { selectButtons()[0].click(); });
    await flush();
    for (const b of selectButtons()) await act(async () => { b.click(); });   // a second click, if any button is left
    await flush();
    expect(calls(engine.buildOne).length).toBe(1);
    const c = calls(engine.buildOne)[0];
    expect((c[2] as OutputRequest).kind).toBe("data_agent");
    expect(c[7]).toMatchObject({ select_tables: true, after_run: { status: "Succeeded" } });
    expect(selectButtons()).toEqual([]);                        // all 7 selected now: the button is gone
    expect(host.textContent).toContain("demo_lh_agent");
  });

  it("after MAX_SELECT_TRIES clicks, reopening shows the way in Fabric and sends nothing", async () => {
    state.tries = 3;
    await open();
    await act(async () => { button(/^Back to the result$/).click(); });
    await flush();
    expect(writes()).toBe(0);
    expect(selectButtons()).toEqual([]);
    expect(host.textContent).toContain("select the tables in the agent in Fabric");
  });
});
