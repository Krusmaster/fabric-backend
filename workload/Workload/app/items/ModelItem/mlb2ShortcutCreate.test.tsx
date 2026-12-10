// @vitest-environment jsdom
// MLB2 (docs/SMOOTH/MULTI-SOURCE-WORKLOAD.md, round MLB2; the founder's yes of 10 December 2026): Create the shortcuts. When
// the dry run says Create can go ahead (create.ready with a confirm code), Create the shortcuts sends that code back; the
// item then reads the product lakehouse with the shortcuts' schemas as one plan (round MLA) and Find keys runs on it. A
// refusal (consent, naming the scope, with the Entra steps) leaves the item as it was. Create is off while the dry run
// says why.
import React from "react";
import { createRoot, Root } from "react-dom/client";
import { act } from "react-dom/test-utils";
import { MemoryRouter, Route } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const WS = "11111111-1111-1111-1111-111111111111";
const WS2 = "44444444-4444-4444-4444-444444444444";
const SAP = "22222222-2222-2222-2222-222222222222";
const CRM = "55555555-5555-5555-5555-555555555555";
const PRODUCT = "77777777-7777-7777-7777-777777777777";
const ITEM = "33333333-3333-3333-3333-333333333333";
const A = "sap_lh_sap_silver";
const B = "crm_lh_crm_silver";

const LISTS: Record<string, unknown> = {
  [SAP]: { schemas: [{ schema: "sap_silver", tables: 17 }], preselect: "sap_silver", note: "" },
  [CRM]: { schemas: [{ schema: "crm_silver", tables: 21 }], preselect: "crm_silver", note: "", item_type: "Lakehouse", schemas_enabled: true },
  [PRODUCT]: { schemas: [{ schema: "sap_lh_sap_silver", tables: 17 }, { schema: "crm_lh_crm_silver", tables: 21 }], preselect: null, note: "" },
};
const target = (item: string, schema: string, ws = WS) => ({ oneLake: { workspaceId: ws, itemId: item, path: `Tables/${schema}` } });

// the engine's dry run for layout (b) with the scope granted (tests/test_mlb_shortcut_create.py)
const READY = {
  shortcuts: [
    { name: A, path: "Tables", state: "create", target: target(SAP, "sap_silver"), source: { workspace_id: WS, workspace: "ws", lakehouse: "sap_lh", item_id: SAP, schema: "sap_silver", tables: 17 } },
    { name: B, path: "Tables", state: "create", target: target(CRM, "crm_silver", WS2), source: { workspace_id: WS2, workspace: "ws2", lakehouse: "crm_lh", item_id: CRM, schema: "crm_silver", tables: 21 } },
  ],
  refused: [] as unknown[], clashes: [] as unknown[], schema: `${A}+${B}`,
  product: { name: "sales_product_lh", suggested: true, item_id: PRODUCT, workspace_id: WS },
  scope: { needs: "OneLake.ReadWrite.All", granted: true }, conflict_policy: "Abort", deletes: 0,
  create: { ready: true, why: [] as string[] }, plan: { possible: false, why: "" }, dry_run: true, note: "", confirm: "sc-0123456789abcdef",
  lines: [{ kind: "count", text: "2 schema shortcuts in sales_product_lh. Nothing is copied." }],
};
const MADE = {
  product: { workspace_id: WS, item_id: PRODUCT, name: "sales_product_lh", made: false },
  created: [
    { type: "Shortcut", id: `${PRODUCT}/Tables/${A}`, name: A, workspace: WS, output: "shortcut", path: "Tables", target: target(SAP, "sap_silver") },
    { type: "Shortcut", id: `${PRODUCT}/Tables/${B}`, name: B, workspace: WS, output: "shortcut", path: "Tables", target: target(CRM, "crm_silver", WS2) },
  ],
  exists: [A, B], conflict_policy: "Abort", deletes: 0, schema: `${A}+${B}`,
  source: { workspace: WS, source: PRODUCT, source_name: "sales_product_lh", schema: `${A}+${B}` },
  plan: { possible: true, schema: `${A}+${B}`, tables: 38, by_schema: { [A]: 17, [B]: 21 } },
  lines: [{ kind: "created", text: `Made 2 schema shortcuts in sales_product_lh: ${A}, ${B}. Nothing copied, nothing deleted.` },
    { kind: "plan", text: `One plan over ${A}, ${B}: 38 tables. Find keys next.` }],
};
const plans = { next: READY as unknown };

vi.mock("./engineClient", async (orig) => {
  const real = await orig<typeof import("./engineClient")>();
  return {
    ...real,
    access: vi.fn(async () => null),
    schemas: vi.fn(async (_wc: unknown, body: { source: string }) => LISTS[body.source]),
    review: vi.fn(async () => { throw new real.EngineCallError({ error: "stop here", kind: "test" }, 400); }),
    shortcutsPlan: vi.fn(async () => plans.next),
    shortcutsCreate: vi.fn(async () => MADE),
  };
});

import { ModelItemEditor } from "./ModelItemEditor";
import * as engine from "./engineClient";
import { AUTOSAVE_DELAY_MS } from "./autosave";
import { CREATE_OFF, CREATE_SHORTCUTS, combinedLine } from "./lakehouseWords";
import { ModelDefinition, SourceDefinition, combinedSource, emptyDefinition, fromParts, toParts, withShortcuts } from "./ModelItemDefinition";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

function source(extra: Partial<SourceDefinition> = {}): SourceDefinition {
  return { version: 1, platform: "fabric", workspaceId: WS, itemId: SAP, itemType: "Lakehouse", displayName: "sap_lh", schema: "sap_silver", ...extra };
}

function saved(extra: Partial<SourceDefinition> = {}): ModelDefinition {
  const d = emptyDefinition();
  return { ...d, item: { ...d.item, view: "empty" }, source: source(extra) };
}

const pick = (id: string, name: string, ws = WS) => ({ itemObjectId: id, workspaceObjectId: ws, datahubItemUI: { displayName: name, fabricItemType: "Lakehouse" } });

function host(initial: ModelDefinition, dialogs: unknown[]) {
  const fabric = { parts: toParts(initial) };
  const openDialog = vi.fn(async () => dialogs.shift() ?? {});
  const wc = {
    itemCrud: {
      getItem: vi.fn(async () => ({ item: { id: ITEM, workspaceId: WS, displayName: "Sales model", type: "Org.Krusgraph.Model" } })),
      getItemDefinition: vi.fn(async () => ({ definition: { parts: fabric.parts } })),
      updateItemDefinition: vi.fn(async (p: { payload?: { definition?: { parts?: typeof fabric.parts } } }) => {
        fabric.parts = p?.payload?.definition?.parts ?? [];
        return {};
      }),
    },
    datahub: { openDialog },
    notification: { open: vi.fn(async () => ({})) },
    navigation: { navigate: vi.fn() },
  };
  return { wc, openDialog, saved: () => fromParts(fabric.parts), parts: () => fabric.parts };
}

let el: HTMLDivElement;
let root: Root;
beforeEach(() => {
  // jsdom has no ResizeObserver; Fluent's MessageBar asks for one (as in ag2OutputTicks.test.tsx)
  (window as { ResizeObserver?: unknown }).ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} };
  vi.useFakeTimers();
  vi.mocked(engine.shortcutsPlan).mockClear();
  vi.mocked(engine.shortcutsCreate).mockClear();
  plans.next = READY;
  vi.mocked(engine.review).mockClear();
  localStorage.clear();
  el = document.createElement("div");
  document.body.appendChild(el);
  root = createRoot(el);
});
afterEach(() => {
  act(() => root.unmount());
  el.remove();
  vi.clearAllTimers();
  vi.useRealTimers();
});

async function flush(ms = 0) {
  for (let i = 0; i < 5; i++) await act(async () => { await vi.advanceTimersByTimeAsync(i === 0 ? ms : 0); });
}
async function open(wc: unknown) {
  await act(async () => {
    root.render(
      <MemoryRouter initialEntries={[`/ModelItem-editor/${ITEM}`]}>
        <Route path="/ModelItem-editor/:itemObjectId"><ModelItemEditor workloadClient={wc as never} /></Route>
      </MemoryRouter>
    );
  });
  for (let i = 0; i < 40 && !el.querySelector("[data-mlb=add]"); i++) await flush(25);
  await flush();
}
const mlb = (k: string) => el.querySelector<HTMLButtonElement>(`[data-mlb=${k}]`)!;
const click = async (x: HTMLElement) => { await act(async () => { x.click(); }); await flush(); };
const lastPlan = () => vi.mocked(engine.shortcutsPlan).mock.calls.at(-1)?.[1];

describe("MLB2: Create the shortcuts", () => {
  async function dryRun(h: ReturnType<typeof host>) {
    await open(h.wc);
    await click(mlb("add"));
    await click(mlb("dry-run"));
  }

  it("sends the dry run's confirm code, then the item reads the product with both schemas and Find keys plans them", async () => {
    const h = host(saved(), [{ selectedDatahubItem: [pick(CRM, "crm_lh", WS2)] }]);
    await dryRun(h);
    expect(mlb("create").textContent).toBe(CREATE_SHORTCUTS);
    await click(mlb("create"));
    expect(vi.mocked(engine.shortcutsCreate)).toHaveBeenCalledTimes(1);
    expect(vi.mocked(engine.shortcutsCreate).mock.calls[0][1]).toEqual({ ...lastPlan(), confirm: READY.confirm });
    // Find keys runs at once on the product, one plan over a+b (round MLA)
    expect(vi.mocked(engine.review)).toHaveBeenCalled();
    expect(vi.mocked(engine.review).mock.calls.at(-1)?.[1]).toMatchObject({ workspace: WS, source: PRODUCT, source_name: "sales_product_lh", schema: `${A}+${B}` });
    expect(mlb("combined").textContent).toBe(combinedLine("sales_product_lh", 2));
    expect(vi.mocked(engine.schemas).mock.calls.at(-1)?.[1]).toMatchObject({ source: PRODUCT });
    await flush(AUTOSAVE_DELAY_MS + 200);
    const s = h.saved();
    expect(s.source).toMatchObject({ workspaceId: WS, itemId: PRODUCT, displayName: "sales_product_lh", itemType: "Lakehouse", schema: `${A}+${B}`, schemas: [A, B] });
    expect("sources" in s.source! || "product" in s.source!).toBe(false);
    expect(s.outputs.shortcuts?.map((x) => [x.type, x.name, x.target.oneLake.path])).toEqual([["Shortcut", A, "Tables/sap_silver"], ["Shortcut", B, "Tables/crm_silver"]]);
    expect(s.outputs.created).toEqual([]);                                       // a shortcut is not an output
    expect(JSON.stringify(s.outputs.shortcuts).toLowerCase()).not.toContain("token");
  });

  it("consent: the refusal names the scope with the Entra steps, and the item stays as it was", async () => {
    vi.mocked(engine.shortcutsCreate).mockImplementationOnce(async () => {
      throw new engine.EngineCallError({ error: "Your sign-in does not carry OneLake.ReadWrite.All, which creating schema shortcuts needs; nothing was created.",
        kind: "consent", scope: "OneLake.ReadWrite.All", entra_steps: ["Tick OneLake.ReadWrite.All → Add permissions."] } as never, 403);
    });
    const h = host(saved(), [{ selectedDatahubItem: [pick(CRM, "crm_lh", WS2)] }]);
    await dryRun(h);
    await click(mlb("create"));
    expect(el.textContent).toContain("Your sign-in does not carry OneLake.ReadWrite.All");
    expect(mlb("entra-steps").textContent).toContain("Tick OneLake.ReadWrite.All");
    expect(vi.mocked(engine.review)).not.toHaveBeenCalled();
    await flush(AUTOSAVE_DELAY_MS + 200);
    expect(h.saved().source?.itemId).toBe(SAP);
    expect(h.saved().outputs.shortcuts).toBeUndefined();
  });

  it("off while the dry run says why: no Create button, the reasons in one line", async () => {
    plans.next = { ...READY, confirm: null, create: { ready: false, why: ["Your sign-in lacks OneLake.ReadWrite.All."] } };
    const h = host(saved(), [{ selectedDatahubItem: [pick(CRM, "crm_lh", WS2)] }]);
    await dryRun(h);
    expect(el.querySelector("[data-mlb=create]")).toBeNull();
    expect(mlb("create-off").textContent).toBe(`${CREATE_OFF} Your sign-in lacks OneLake.ReadWrite.All.`);
  });
});

describe("MLB2: the item definition", () => {
  it("combinedSource: the product with the schemas, sources and product gone; shortcuts kept once each", () => {
    const s = combinedSource({ ...source(), sources: [], product: { workspaceId: WS, itemId: PRODUCT, displayName: "p" } } as SourceDefinition,
      { workspace: WS, source: PRODUCT, source_name: "p", schema: `${A}+${B}` });
    expect(s).toEqual({ version: 1, platform: "fabric", workspaceId: WS, itemId: PRODUCT, itemType: "Lakehouse", displayName: "p", schema: `${A}+${B}`, schemas: [A, B] });
    const o = withShortcuts(withShortcuts(emptyDefinition().outputs, MADE.created as never), MADE.created.slice(0, 1) as never);
    expect(o.shortcuts?.map((x) => x.name)).toEqual([B, A]);
    const back = fromParts(toParts({ ...emptyDefinition(), outputs: o }));
    expect(back.outputs.shortcuts).toEqual(o.shortcuts);
    expect("shortcuts" in fromParts(toParts(emptyDefinition())).outputs).toBe(false);   // an item without them: unchanged
  });

  it("the words: at most 25 each", () => {
    for (const t of [CREATE_SHORTCUTS, CREATE_OFF, combinedLine("sales_product_lh", 2), ...MADE.lines.map((l) => l.text)]) {
      expect(t.split(/\s+/).length).toBeLessThanOrEqual(25);
    }
  });
});
