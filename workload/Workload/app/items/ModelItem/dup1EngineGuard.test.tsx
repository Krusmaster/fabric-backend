// @vitest-environment jsdom
// 2026-12-24, round DUP1: the engine's own check (fabric_backend/create_guard.py, KRUSGRAPH_DUP1). This editor knows no
// earlier Create of the item (another tab started it, so the item's create_run is not this one's), sends the step, and
// the engine refuses it with kind earlier_create_running. The editor shows POL2's prompt for that earlier Create rather
// than an error card: Check reads again, Continue goes on with the earlier Create (its running step read, not sent).
// With the real editor rendered and the engine mocked (no network), as pol2EarlierCreate.test.tsx.
import React from "react";
import { createRoot, Root } from "react-dom/client";
import { act } from "react-dom/test-utils";
import { MemoryRouter, Route } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { BuildCard, ManyAnswer, OutputRequest } from "./engineClient";
import { EARLIER_KIND, earlierRunOf } from "./earlierCreate";

const CARD = (output: string, name: string, extra: Partial<BuildCard> = {}): BuildCard => ({
  output, label: output === "graphql" ? "API for GraphQL" : output === "semantic_model" ? "Semantic model" : output, type: "GraphQLApi", name,
  dry_run: true, would: "create", updates_in_place: true, permissions: { needs: [], missing: null, execute: "" }, answer: { dry_run: true }, ...extra,
} as unknown as BuildCard);

const state: { ops: unknown[]; outputs: unknown; blocked?: boolean; refuse: number } = { ops: [], outputs: undefined, refuse: 0 };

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
    buildOne: vi.fn(async (_wc: unknown, _s: unknown, o: OutputRequest, ..._rest: unknown[]) => {
      if (state.refuse > 0) {
        state.refuse -= 1;
        throw new real.EngineCallError({ error: "An earlier Create of this item is still running: API for GraphQL (started 2026-12-24T09:00:00Z UTC, pending_fabric). Nothing was sent to Fabric, so no second item of the same name is made.",
          kind: "earlier_create_running", hint: "Read how it goes.",
          earlier: { create_id: "tab-a", steps: [{ output: "graphql", operation_id: "op-a", status: "pending_fabric", started: "2026-12-24T09:00:00Z" }] } } as never, 409);
      }
      return { dry_run: false,
      outputs: [{ ...CARD(o.kind, o.name), dry_run: false, created: [{ id: `id-${o.kind}`, type: "GraphQLApi", name: o.name, output: o.kind }] }],
      order: [o.kind], refused: 0, left_out_by_review: [] as unknown[], note: "1 of 1 output(s) built.",
      folder: { name: "Model 1", id: "f1", action: "created", words: "Made the folder Model 1; the items are in it." },
      created: [{ id: `id-${o.kind}`, type: "GraphQLApi", name: o.name, output: o.kind }] };
    }),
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
  state.refuse = 0;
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


async function toCreate() {
  await open();                                                       // a fresh item opens on Decide
  await act(async () => { button(/^Next: Dry run$/).click(); });
  await flush();
  await act(async () => { button(/^Next: Create$/).click(); });
  await flush();
  await act(async () => { button(/^Create 1 item$/).click(); });
  await flush();
}
const sent = () => calls(engine.buildOne).map((c) => ({ kind: (c[2] as OutputRequest).kind, create: (c[7] as { create_id?: string } | undefined)?.create_id,
  resume: (c[8] as { resume?: string } | undefined)?.resume }));
const RUNNING = [{ operation_id: "op-a", id: "op-a", route: "build", status: "pending_fabric", output: "graphql", create: "tab-a" }];

describe("DUP1: the engine refuses a Create while an earlier one still runs", () => {
  it("shows POL2's prompt for the earlier Create, not an error card, and finishes nothing", async () => {
    state.ops = RUNNING;           // what the engine's operations of the item say once the refusal came
    state.refuse = 1;
    await toCreate();
    expect(calls(engine.buildOne).length).toBe(1);                     // the refused step, nothing after it
    expect(calls(engine.finish).length).toBe(0);
    expect(writes()).toBe(1);                                           // the refused step only: no finish, no update
    const prompt = host.querySelector("[data-pol2='earlier']");
    expect(prompt?.textContent).toMatch(/An earlier Create may still be running/);
    expect(prompt?.textContent).toMatch(/API for GraphQL demo_lh_api/);
    expect(buttons(/^Check$/).length).toBe(1);
    expect(buttons(/^Continue$/).length).toBe(1);
  });

  it("Continue goes on with the earlier Create: its running step is read by its operation, never sent again", async () => {
    state.ops = RUNNING;
    state.refuse = 1;
    await toCreate();
    await act(async () => { button(/^Continue$/).click(); });
    await flush();
    expect(sent().slice(1)).toEqual([{ kind: "graphql", create: "tab-a", resume: "op-a" }]);
    expect(host.querySelector("[data-pol2='earlier']")).toBeNull();
  });

  it("Check once the earlier step has ended: Create is offered again and sends as before", async () => {
    state.ops = RUNNING;
    state.refuse = 1;
    await toCreate();
    (state.ops[0] as { status: string }).status = "done";
    await act(async () => { button(/^Check$/).click(); });
    await flush();
    expect(host.querySelector("[data-pol2='earlier']")).toBeNull();
    await act(async () => { button(/^Create 1 item$/).click(); });
    await flush();
    expect(calls(engine.buildOne).length).toBe(2);
  });

  it("earlierRunOf: the earlier Create from the refusal; nothing from any other answer", () => {
    const outputs = [{ kind: "graphql", name: "a" }] as OutputRequest[];
    const answer = { kind: EARLIER_KIND, earlier: { create_id: "c1", steps: [{ output: "graphql", operation_id: "op1", started: "2026-12-24T09:00:00Z" }] } };
    expect(earlierRunOf(answer, outputs)).toEqual({ id: "c1", at: "2026-12-24T09:00:00Z", outputs, ops: { graphql: "op1" }, finished: false });
    expect(earlierRunOf({ kind: "capacity" }, outputs)).toBeUndefined();
    expect(earlierRunOf({ kind: EARLIER_KIND, earlier: { create_id: null } }, outputs)).toBeUndefined();
    expect(earlierRunOf(undefined, outputs)).toBeUndefined();
  });
});
