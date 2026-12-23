// @vitest-environment jsdom
// 2026-12-23, round UX1: a tester saw items in Fabric "after the Dry run and before Create". The dry run wrote nothing,
// but the real Create button sat on the Dry run step (its foot bar and the ribbon), and a reopened item with an
// interrupted Create sent the rest without a click. With the real editor rendered and the engine mocked (no network):
// (a) the Dry run step's Next: Create and the ribbon's send no Create (no dry_run:false request), (b) the Create step's
// confirm button sends it, once, (c) reopening with an interrupted Create sends nothing until Continue, which resumes as
// before, (d) Not now sends nothing.
import React from "react";
import { createRoot, Root } from "react-dom/client";
import { act } from "react-dom/test-utils";
import { MemoryRouter, Route } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { BuildCard, ManyAnswer, OutputRequest } from "./engineClient";
import { confirmItems, confirmPlace, interruptedCards } from "./createConfirm";
import { banner, lastCreateOf, readLastCreate } from "./createWords";
import { FinishView } from "./ModelItemViews";
import { CreateConfirmView } from "./CreateConfirmView";
import { renderToStaticMarkup } from "react-dom/server";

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

async function toDryRun() {
  await open();
  await act(async () => { button(/^Next: Dry run$/).click(); });
  await flush();
  expect(host.textContent).toMatch(/This is the dry run/);
}

describe("UX1 (a): the Dry run step writes nothing", () => {
  it("its foot bar's Next: Create moves to the Create step and sends no Create", async () => {
    await toDryRun();
    expect(buttons(/^Create\b/).filter((b) => b.closest(".krusgraph-view"))).toEqual([]);   // no Create on the Dry run step
    const next = button(/^Next: Create$/, host.querySelector("[aria-label='Next step']")!);
    await act(async () => { next.click(); });
    await flush();
    expect(writes()).toBe(0);
    expect(calls(engine.buildMany).every((c) => c[4] === true)).toBe(true);
    expect(host.querySelector("[data-ux1='confirm']")).not.toBeNull();
  });

  it("the ribbon's action is Next: Create too, and sends no Create", async () => {
    await toDryRun();
    expect(buttons(/^Create$/)).toEqual([]);                    // the ribbon's Create is gone
    const ribbon = buttons(/^Next: Create$/).filter((b) => !b.closest("[aria-label='Next step']"));
    expect(ribbon.length).toBeGreaterThan(0);
    await act(async () => { ribbon[0].click(); });
    await flush();
    expect(writes()).toBe(0);
    expect(host.querySelector("[data-ux1='confirm']")).not.toBeNull();
  });
});

describe("UX1 (b): the Create step asks, then writes once", () => {
  it("shows what will be written, This writes to Fabric., and its Create 1 item sends the Create exactly once", async () => {
    await toDryRun();
    await act(async () => { button(/^Next: Create$/).click(); });
    await flush();
    const confirm = host.querySelector("[data-ux1='confirm']")!;
    expect(confirm.querySelector("[data-ux1='count']")?.textContent).toBe("1 item");
    expect(confirm.querySelector("[data-ux1='items']")?.textContent).toBe("API for GraphQL: demo_lh_api");
    expect(confirm.querySelector("[data-ux1='place']")?.textContent).toBe("The outputs go in the workspace demo_ws. Create makes the folder Model 1 for them.");
    expect(confirm.querySelector("[data-ux1='writes']")?.textContent).toBe("This writes to Fabric.");
    expect(writes()).toBe(0);
    const create = button(/^Create 1 item$/, confirm);
    await act(async () => { create.click(); });
    await flush();
    for (const b of buttons(/^Create/)) await act(async () => { b.click(); });   // a second click, if any button is left
    await flush();
    expect(calls(engine.buildOne).length).toBe(1);
    expect((calls(engine.buildOne)[0][2] as OutputRequest).kind).toBe("graphql");
    expect(host.querySelector("[data-ux1='confirm']")).toBeNull();   // the result, as before
    expect(host.textContent).toMatch(/Built in Fabric/);
    // the banner says where the items went, from the Create's own folder answer
    expect(host.querySelector("[data-ux1='folder']")?.textContent?.trim()).toBe("Made the folder Model 1; the items are in it.");
  });

  it("Back to Dry run returns to the dry run and sends nothing", async () => {
    await toDryRun();
    await act(async () => { button(/^Next: Create$/).click(); });
    await flush();
    await act(async () => { button(/^Back to Dry run$/).click(); });
    await flush();
    expect(host.textContent).toMatch(/This is the dry run/);
    expect(writes()).toBe(0);
  });

  it("Next: Create on a dry run already created in this opening shows its result, not a second confirmation", async () => {
    await toDryRun();
    await act(async () => { button(/^Next: Create$/).click(); });
    await flush();
    await act(async () => { button(/^Create 1 item$/).click(); });
    await flush();
    await act(async () => { button(/^Back to the dry run$/).click(); });
    await flush();
    await act(async () => { button(/^Next: Create$/).click(); });
    await flush();
    expect(host.querySelector("[data-ux1='confirm']")).toBeNull();
    expect(calls(engine.buildOne).length).toBe(1);
  });
});

describe("REV1: a known blocker keeps Create off on the Create step too", () => {
  it("the ribbon's Next: Create with a blocker leads to no Create button that writes", async () => {
    state.blocked = true;
    await toDryRun();
    expect(host.textContent).toMatch(/Create is off: /);
    const ribbon = buttons(/^Next: Create$/).filter((b) => !b.closest("[aria-label='Next step']"));
    expect(ribbon.length).toBeGreaterThan(0);
    expect(ribbon.every((b) => b.disabled)).toBe(true);                // off, as the foot bar's Next: Create
    for (const b of ribbon) await act(async () => { b.click(); });
    await flush();
    expect(writes()).toBe(0);
    for (const b of buttons(/^Create\b/)) await act(async () => { b.click(); });
    await flush();
    expect(writes()).toBe(0);
  });

  it("the Create step's own button is off with a blocker and says why", () => {
    const blocked = { dry_run: true, order: [], refused: 0, left_out_by_review: [], note: "",
      outputs: [CARD("graphql", "x_api", { answer: { dry_run: true, error: "The source could not be read." } } as never)] } as unknown as ManyAnswer;
    const html = renderToStaticMarkup(<CreateConfirmView answer={blocked} createLabel="Create" onCreate={() => undefined} onBack={() => undefined} />);
    expect(html).toContain("Create is off: The source could not be read.");
    expect(html).toMatch(/<button[^>]*disabled[^>]*>(?:(?!<\/button>).)*Create 1 item/);
    const ok = { ...blocked, outputs: [CARD("graphql", "x_api")] } as unknown as ManyAnswer;
    const fine = renderToStaticMarkup(<CreateConfirmView answer={ok} createLabel="Create" onCreate={() => undefined} onBack={() => undefined} />);
    expect(fine).not.toContain("data-rev1");
    expect(fine).not.toMatch(/<button[^>]*disabled[^>]*>(?:(?!<\/button>).)*Create 1 item/);
  });
});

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

describe("UX1 (c, d): reopening with an interrupted Create", () => {
  it("shows what was sent and asks; nothing is sent until Continue, which resumes as before", async () => {
    interruptedItem();
    await open();
    expect(calls(engine.itemOperations).length).toBe(1);        // reading what was sent is allowed
    expect(writes()).toBe(0);
    expect(host.querySelector("[data-ux1='resume']")?.textContent).toMatch(/Continue the interrupted Create\?/);
    expect(host.textContent).toMatch(/demo_lh_api/);
    expect(host.textContent).toMatch(/Still running in Fabric/);
    await flush();
    expect(writes()).toBe(0);
    await act(async () => { button(/^Continue$/).click(); });
    await flush();
    const sent = calls(engine.buildOne).map((c) => ({ kind: (c[2] as OutputRequest).kind, resume: (c[8] as { resume?: string } | undefined)?.resume }));
    // the API's answer is reused (never sent again), the running model is read again by its operation, the agent is sent
    expect(sent.find((s) => s.kind === "graphql")).toBeUndefined();
    expect(sent.find((s) => s.kind === "semantic_model")).toEqual({ kind: "semantic_model", resume: "op2" });
    expect(sent.find((s) => s.kind === "data_agent")).toEqual({ kind: "data_agent", resume: undefined });
    expect(host.querySelector("[data-ux1='resume']")).toBeNull();
  });

  it("Not now sends nothing and leaves the cards as they were", async () => {
    interruptedItem();
    await open();
    await act(async () => { button(/^Not now$/).click(); });
    await flush();
    expect(host.querySelector("[data-ux1='resume']")).toBeNull();
    expect(host.textContent).toMatch(/demo_lh_api/);
    expect(writes()).toBe(0);
  });
});

describe("UX1: the words", () => {
  const a = (outputs: BuildCard[], extra: Partial<ManyAnswer> = {}) =>
    ({ dry_run: true, outputs, order: [], refused: 0, left_out_by_review: [], note: "", ...extra }) as unknown as ManyAnswer;

  it("lists what Create writes, the same set as the button's count (an item already built from this plan is skipped)", () => {
    const items = confirmItems(a([CARD("graphql", "x_api"), CARD("semantic_model", "x_model", { would: "update" }),
      CARD("report", "x_report", { already_built: true } as never)]));
    expect(items).toEqual([
      { output: "graphql", label: "API for GraphQL", name: "x_api", update: false },
      { output: "semantic_model", label: "Semantic model", name: "x_model", update: true },
    ]);
  });

  it("says where, in the dry run's own words, or this item's workspace", () => {
    expect(confirmPlace(a([]))).toBe("The items go in this item's workspace.");
    expect(confirmPlace(a([], { folder: { name: "M", id: null, action: "root", words: "The items go to the top of the workspace.", hint: "Ask an admin." } }))).toBe(
      "The items go to the top of the workspace. Ask an admin.");
  });

  it("shows an interrupted Create's steps without sending: answered, running, waiting", () => {
    const outputs = [{ kind: "graphql", name: "a" }, { kind: "semantic_model", name: "b" }, { kind: "data_agent", name: "c" }] as OutputRequest[];
    const cards = interruptedCards(outputs, {
      answers: { graphql: { outputs: [CARD("graphql", "a")] } },
      running: { semantic_model: "op2" },
      progress: { semantic_model: { operation_id: "op2", id: "op2", route: "build", status: "running" } },
    });
    expect(cards.map((c) => [c.output, c.status])).toEqual([["semantic_model", "running"], ["graphql", "done"], ["data_agent", "waiting"]]);   // the engine's order
  });
});

describe("UX1: the Create banner says where the items went (FOLDER1's folder line)", () => {
  const AT = "2026-12-23T09:00:00.000Z";
  const done = CARD("graphql", "demo_lh_api", { dry_run: false, status: "done", created: [{ id: "x", type: "GraphQLApi", name: "demo_lh_api" }] } as never);
  const failed = CARD("semantic_model", "demo_lh_model", { dry_run: false, status: "done",
    refusal: { error: "Fabric refused it.", kind: "fabric_refused" } } as never);
  const folder = (action: string, words: string, hint?: string) => ({ name: "krusgraph_cert", id: action === "root" ? null : "f1", action, words, ...(hint ? { hint } : {}) });

  it("a folder made: Done carries the line, and it survives outputs.json (a reopen)", () => {
    const lc = lastCreateOf([done], "demo", AT, folder("created", "Made the folder krusgraph_cert; the items are in it."));
    const b = banner(lc);
    expect(b.title).toBe("Done: 1 of 1 created in demo");
    expect(b.folder).toBe("Made the folder krusgraph_cert; the items are in it.");
    expect(banner(readLastCreate(JSON.parse(JSON.stringify(lc)))!).folder).toBe(b.folder);
  });

  it("a folder reused: Done with problems carries the line too", () => {
    const b = banner(lastCreateOf([done, failed], "demo", AT, folder("reused", "The items are in the folder krusgraph_cert.")));
    expect(b.title).toMatch(/^Done with problems: /);
    expect(b.folder).toBe("The items are in the folder krusgraph_cert.");
  });

  it("the top of the workspace: the words and the hint saying why", () => {
    const b = banner(lastCreateOf([done, failed], "demo", AT, folder("root",
      "The items go to the top of the workspace, not to a folder krusgraph_cert: Your sign-in does not include Workspace.ReadWrite.All.",
      "Ask your admin to consent again.")));
    expect(b.folder).toBe("The items go to the top of the workspace, not to a folder krusgraph_cert: Your sign-in does not include Workspace.ReadWrite.All. Ask your admin to consent again.");
    const html = renderToStaticMarkup(<FinishView last={lastCreateOf([done], "demo", AT, folder("root", "The items go to the top of the workspace.", "Why."))} mascotsOn={false} />);
    expect(html).toContain("The items go to the top of the workspace. Why.");
  });

  it("no folder field: the banner is as before", () => {
    const lc = lastCreateOf([done], "demo", AT);
    expect(lc).not.toHaveProperty("folder");
    expect(banner(lc)).not.toHaveProperty("folder");
    expect(banner(lc).title).toBe("Done: 1 of 1 created in demo");
    expect(readLastCreate({ ...lc, folder: { action: "root" } })).not.toHaveProperty("folder");   // a broken record is left out
  });
});
