// @vitest-environment jsdom
// 2026-12-23, round POL2: a suspected bug from review, shown and fixed. A reopened item's Create stopped part way: the
// semantic model's step was still running in Fabric (pending_fabric). The person answers Not now (UX1), runs a new dry
// run and clicks Create. That Create started a fresh run, knowing nothing of the earlier one, and sent the model's step
// a second time (no resume). Now Create reads the item's operations first: with a step still running it sends nothing
// and offers Check (reads again) and Continue (the earlier Create goes on, its running step read by its operation).
// With the real editor rendered and the engine mocked (no network), as ux1CreateConfirm.test.tsx.
import React from "react";
import { createRoot, Root } from "react-dom/client";
import { act } from "react-dom/test-utils";
import { MemoryRouter, Route } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { BuildCard, ManyAnswer, OutputRequest } from "./engineClient";
import { earlierLine, earlierRunning, UNREAD_LINE } from "./earlierCreate";

const CARD = (output: string, name: string, extra: Partial<BuildCard> = {}): BuildCard => ({
  output, label: output === "graphql" ? "API for GraphQL" : output === "semantic_model" ? "Semantic model" : output, type: "GraphQLApi", name,
  dry_run: true, would: "create", updates_in_place: true, permissions: { needs: [], missing: null, execute: "" }, answer: { dry_run: true }, ...extra,
} as unknown as BuildCard);

const state: { ops: unknown[]; outputs: unknown; blocked?: boolean } = { ops: [], outputs: undefined };

vi.mock("./engineClient", async (orig) => {
  const real = await orig<typeof import("./engineClient")>();
  const review = { format: "krusgraph-review", version: 1, plan_id: "p1", source: { schema: "dbo" }, items: [] as unknown[] };
  const dry = (): ManyAnswer => ({
    dry_run: true, outputs: [CARD("graphql", "demo_lh_api", state.blocked   // REV1: a known blocker (ED2) on the only card
      ? { answer: { dry_run: true, error: "The source could not be read for this output." } } as never : {})], order: ["graphql"], refused: 0, to_decide: 0, left_out_by_review: [],
    note: "Nothing was created or changed in Fabric.", row_check: { checked: 0 },
    build_in: { workspace_id: "w", name: "demo_ws", where: "item", cross: false, words: "The outputs go in the workspace demo_ws." },
    folder: { name: "Model 1", id: null, action: "create", words: "Create makes the folder Model 1 for them." },
  } as unknown as ManyAnswer);
  return {
    ...real,
    access: vi.fn(async () => null),
    schemas: vi.fn(async () => ({ schemas: [{ schema: "dbo", tables: 3 }], preselect: "dbo", note: "" })),
    review: vi.fn(async () => ({ review, summary: "", attention: [] as string[], note: "",
      counts: { keys: 0, relationships: 0, review: {}, open_questions: 0 } })),
    buildMany: vi.fn(async () => dry()),
    buildOne: vi.fn(async (_wc: unknown, _s: unknown, o: OutputRequest) => ({ dry_run: false,
      outputs: [{ ...CARD(o.kind, o.name), dry_run: false, created: [{ id: `id-${o.kind}`, type: "GraphQLApi", name: o.name, output: o.kind }] }],
      order: [o.kind], refused: 0, left_out_by_review: [] as unknown[], note: "1 of 1 output(s) built.",
      folder: { name: "Model 1", id: "f1", action: "created", words: "Made the folder Model 1; the items are in it." },
      created: [{ id: `id-${o.kind}`, type: "GraphQLApi", name: o.name, output: o.kind }] })),
    finish: vi.fn(async () => ({ outputs: [] as unknown[], flow: null as unknown })),
    updateOne: vi.fn(async () => { throw new Error("not in this test"); }),
    itemOperations: vi.fn(async () => ({ operations: state.ops })),
  };
});

import { ModelItemEditor } from "./ModelItemEditor";
import { EditorErrorBoundary } from "./EditorErrorBoundary";
import { encodeJson } from "./ModelItemDefinition";
import * as engine from "./engineClient";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const WS = "11111111-1111-1111-1111-111111111111";
const LH = "22222222-2222-2222-2222-222222222222";
const ITEM = "33333333-3333-3333-3333-333333333333";
const part = (path: string, v: unknown) => ({ path, payload: encodeJson(v), payloadType: "InlineBase64" });

function client() {
  return {
    itemCrud: {
      getItem: vi.fn(async () => ({ item: { id: ITEM, workspaceId: WS, displayName: "Model 1", type: "Org.Krusgraph.Model" } })),
      getItemDefinition: vi.fn(async () => ({ definition: { parts: [
        part("item.json", { version: 1, format: "krusgraph-model", view: "review" }),
        part("source.json", { version: 1, platform: "fabric", workspaceId: WS, itemId: LH, itemType: "Lakehouse", displayName: "demo_lh", schema: "dbo" }),
        part("outputs.json", state.outputs ?? { version: 1, outputs: [{ type: "graphql", name: "demo_lh_api", enabled: true }], created: [] }),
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
  state.ops = [];
  state.outputs = undefined;
  state.blocked = false;
});
afterEach(() => {
  act(() => root.unmount());
  host.remove();
});

async function flush() {
  for (let i = 0; i < 8; i++) await act(async () => { await new Promise((r) => setTimeout(r, 0)); });
}
function buttons(text: RegExp): HTMLButtonElement[] {
  return Array.from(host.querySelectorAll("button")).filter((x) => text.test((x.textContent ?? "").trim())) as HTMLButtonElement[];
}
function button(text: RegExp, where = host as ParentNode): HTMLButtonElement {
  const b = Array.from(where.querySelectorAll("button")).find((x) => text.test((x.textContent ?? "").trim())) as HTMLButtonElement | undefined;
  if (!b) throw new Error(`no button ${text} in: ${host.textContent}`);
  return b;
}
const calls = (f: unknown) => (f as { mock: { calls: unknown[][] } }).mock.calls;
/** Every engine request that writes: a Create step, the finish of a Create (dry_run:false), an update or a dry_run:false build. */
function writes(): number {
  return calls(engine.buildOne).length + calls(engine.finish).length + calls(engine.updateOne).length
    + calls(engine.buildMany).filter((c) => c[4] === false).length;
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

/** An item whose Create stopped part way: the API answered, the semantic model's operation was still running in Fabric,
 * and the data agent was never sent. */
function interruptedItem() {
  const outputs = [{ kind: "graphql", name: "demo_lh_api" }, { kind: "semantic_model", name: "demo_lh_model" }, { kind: "data_agent", name: "demo_lh_agent" }];
  state.outputs = { version: 1, outputs: [{ type: "graphql", name: "demo_lh_api", enabled: true }, { type: "semantic_model", name: "demo_lh_model", enabled: true },
    { type: "data_agent", name: "demo_lh_agent", enabled: true }], created: [],
    create_run: { id: "c1", at: "2026-12-22T10:00:00.000Z", outputs, ops: { graphql: "op1", semantic_model: "op2" }, finished: false } };
  state.ops = [
    { operation_id: "op1", id: "op1", route: "build", status: "done", output: "graphql", create: "c1", http: 200,
      answer: { dry_run: false, outputs: [{ ...CARD("graphql", "demo_lh_api"), dry_run: false, created: [{ id: "id-graphql", type: "GraphQLApi", name: "demo_lh_api", output: "graphql" }] }],
        order: ["graphql"], refused: 0, left_out_by_review: [], note: "", created: [{ id: "id-graphql", type: "GraphQLApi", name: "demo_lh_api", output: "graphql" }] } },
    { operation_id: "op2", id: "op2", route: "build", status: "pending_fabric", output: "semantic_model", create: "c1", progress: { words: "Still running in Fabric." } },
  ];
}


/** Not now, then a new dry run, then the Create step's own Create. */
async function notNowThenCreate() {
  await open();
  await act(async () => { button(/^Not now$/).click(); });
  await flush();
  await act(async () => { button(/^Decide/).click(); });
  await flush();
  await act(async () => { button(/^Next: Dry run$/).click(); });
  await flush();
  await act(async () => { button(/^Next: Create$/).click(); });
  await flush();
  await act(async () => { button(/^Create 1 item$/).click(); });
  await flush();
}
const sent = () => calls(engine.buildOne).map((c) => ({ kind: (c[2] as OutputRequest).kind, resume: (c[8] as { resume?: string } | undefined)?.resume }));

describe("POL2: a new Create after Not now, while the earlier Create's step still runs in Fabric", () => {
  it("sends nothing: the model's step is never sent a second time, and the prompt says why", async () => {
    interruptedItem();
    await notNowThenCreate();
    expect(sent().filter((s) => s.kind === "semantic_model" && !s.resume)).toEqual([]);   // the duplicate this round found
    expect(writes()).toBe(0);
    const prompt = host.querySelector("[data-pol2='earlier']");
    expect(prompt?.textContent).toMatch(/An earlier Create may still be running/);
    expect(prompt?.textContent).toMatch(/Semantic model demo_lh_model/);
    expect(button(/^Create 1 item$/).disabled).toBe(true);
    expect(button(/^Back to Dry run$/).disabled).toBe(false);
  });

  it("Check reads again and sends nothing; once nothing runs, Create is offered and sends as before", async () => {
    interruptedItem();
    await notNowThenCreate();
    const reads = calls(engine.itemOperations).length;
    await act(async () => { button(/^Check$/).click(); });
    await flush();
    expect(calls(engine.itemOperations).length).toBe(reads + 1);
    expect(writes()).toBe(0);
    expect(host.querySelector("[data-pol2='earlier']")).not.toBeNull();   // still running
    (state.ops[1] as { status: string }).status = "done";              // the model's step ended in Fabric
    await act(async () => { button(/^Check$/).click(); });
    await flush();
    expect(writes()).toBe(0);
    expect(host.querySelector("[data-pol2='earlier']")).toBeNull();
    await act(async () => { button(/^Create 1 item$/).click(); });
    await flush();
    expect(calls(engine.buildOne).length).toBeGreaterThan(0);
  });

  it("Continue goes on with the earlier Create: the running step is read by its operation, never sent again", async () => {
    interruptedItem();
    await notNowThenCreate();
    await act(async () => { button(/^Continue$/).click(); });
    await flush();
    expect(sent().find((s) => s.kind === "semantic_model")).toEqual({ kind: "semantic_model", resume: "op2" });
    expect(sent().find((s) => s.kind === "graphql")).toBeUndefined();   // its answer is reused
    expect(sent().find((s) => s.kind === "data_agent")).toEqual({ kind: "data_agent", resume: undefined });
    expect(host.querySelector("[data-pol2='earlier']")).toBeNull();
  });

  it("operations that cannot be read: nothing is sent, only Check is offered", async () => {
    interruptedItem();
    await open();
    await act(async () => { button(/^Not now$/).click(); });
    await flush();
    vi.mocked(engine.itemOperations).mockRejectedValueOnce(new Error("engine down"));   // the Create's read only
    await act(async () => { button(/^Decide/).click(); });
    await flush();
    await act(async () => { button(/^Next: Dry run$/).click(); });
    await flush();
    await act(async () => { button(/^Next: Create$/).click(); });
    await flush();
    await act(async () => { button(/^Create 1 item$/).click(); });
    await flush();
    expect(writes()).toBe(0);
    expect(host.querySelector("[data-pol2='earlier']")?.textContent).toMatch(/could not be read/);
    expect(buttons(/^Continue$/)).toEqual([]);
    expect(buttons(/^Check$/).length).toBe(1);
  });

  it("an earlier Create with no step running (done or lost): Create goes on as before", async () => {
    interruptedItem();
    (state.ops[1] as { status: string }).status = "lost";
    await notNowThenCreate();
    expect(host.querySelector("[data-pol2='earlier']")).toBeNull();
    expect(calls(engine.buildOne).length).toBeGreaterThan(0);
  });
});

describe("POL2: earlierRunning, the pure rule", () => {
  const run = { id: "c1", at: "", outputs: [{ kind: "graphql", name: "a" }, { kind: "semantic_model", name: "b" }] as OutputRequest[],
    ops: { semantic_model: "op2" }, finished: false };
  const op = (status: string) => [{ operation_id: "op2", id: "op2", route: "build", status, output: "semantic_model", create: "c1" }] as never;
  it("names the running steps; nothing for a finished run, no run, or steps that ended", () => {
    expect(earlierRunning(run, op("pending_fabric"))?.running).toEqual(["semantic_model"]);
    expect(earlierRunning(run, op("waiting_capacity"))?.running).toEqual(["semantic_model"]);
    expect(earlierRunning(run, op("done"))).toBeUndefined();
    expect(earlierRunning(run, op("lost"))).toBeUndefined();
    expect(earlierRunning({ ...run, finished: true }, op("running"))).toBeUndefined();
    expect(earlierRunning(undefined, op("running"))).toBeUndefined();
    expect(earlierRunning(run, undefined)?.unread).toBe(true);
  });
  it("says which step and what each button does", () => {
    const e = earlierRunning(run, op("running"))!;
    expect(earlierLine(e)).toBe("A step of this item's earlier Create is still running in Fabric: Semantic model b. A new Create now could send it a "
      + "second time, so nothing was sent. Check reads it again and sends nothing; Continue goes on with the earlier Create, where what was sent is "
      + "read, not sent again.");
    expect(earlierLine(earlierRunning(run, undefined)!)).toBe(UNREAD_LINE);
  });
});
