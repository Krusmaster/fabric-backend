// @vitest-environment jsdom
// MLB1 (docs/SMOOTH/MULTI-SOURCE-WORKLOAD.md, round MLB; the founder's decision of 1 December 2026): several lakehouses in one
// Model item, the dry run only. Add a lakehouse opens Fabric's picker with several items and workspace navigation; each
// added lakehouse is a row with its schemas and Remove; one without schemas shows its reason; with two or more, Find keys
// waits, one line names where they meet (Change, a new one), and Dry run the shortcuts shows the engine's lines. An item
// with one lakehouse opens, plans and saves exactly as before.
import React from "react";
import { createRoot, Root } from "react-dom/client";
import { act } from "react-dom/test-utils";
import { MemoryRouter, Route } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const WS = "11111111-1111-1111-1111-111111111111";
const WS2 = "44444444-4444-4444-4444-444444444444";
const SAP = "22222222-2222-2222-2222-222222222222";
const CRM = "55555555-5555-5555-5555-555555555555";
const FLAT = "66666666-6666-6666-6666-666666666666";
const GOLD = "77777777-7777-7777-7777-777777777777";
const ITEM = "33333333-3333-3333-3333-333333333333";

const LISTS: Record<string, unknown> = {
  [SAP]: { schemas: [{ schema: "sap_silver", tables: 17 }], preselect: "sap_silver", note: "" },
  [CRM]: { schemas: [{ schema: "crm_silver", tables: 21 }, { schema: "dbo", tables: 0 }], preselect: "crm_silver", note: "",
    item_type: "Lakehouse", schemas_enabled: true },
  [FLAT]: { schemas: [{ schema: "dbo", tables: 4 }], preselect: "dbo", note: "", item_type: "Lakehouse", schemas_enabled: false },
};

// the engine's answer for layout (b) (tests/test_mlb_shortcut_plan.py checks the same lines on the server)
const ANSWER = {
  shortcuts: [] as unknown[], refused: [] as unknown[], clashes: [] as unknown[], schema: "sap_lh_sap_silver+crm_lh_crm_silver",
  product: { name: "sales_product_lh", suggested: true, item_id: "p" },
  scope: { needs: "OneLake.ReadWrite.All", granted: false }, conflict_policy: "Abort", deletes: 0,
  create: { ready: false, why: ["Your sign-in lacks OneLake.ReadWrite.All."] }, plan: { possible: false, why: "" }, dry_run: true, note: "", confirm: null as string | null,
  lines: [
    { kind: "count", text: "2 schema shortcuts in sales_product_lh. Nothing is copied." },
    { kind: "shortcut", text: "sap_lh_sap_silver → mlh_demo / sap_lh / sap_silver (17 tables), new." },
    { kind: "shortcut", text: "crm_lh_crm_silver → crm_ws / crm_lh / crm_silver (21 tables), new." },
    { kind: "scope", text: "Creating them needs the delegated permission OneLake.ReadWrite.All, which your sign-in does not carry; an administrator adds it." },
    { kind: "policy", text: "Conflict policy Abort: a name already taken stops that shortcut. Nothing is overwritten and nothing is deleted." },
    { kind: "wait", text: "New shortcuts can take up to a minute to appear in Fabric before Krusgraph can read them." },
    { kind: "identity", text: "A Direct Lake semantic model reads the shortcuts as the model's owner, not as each person viewing it." },
    { kind: "no_plan", text: "Keys and links are found once the shortcuts exist: then one connection reads every schema. Lakehouses apart cannot share one plan." },
    { kind: "dry_run", text: "Dry run: nothing is created or changed in Fabric. Create the shortcuts makes them, only after you confirm." },
  ],
};

vi.mock("./engineClient", async (orig) => {
  const real = await orig<typeof import("./engineClient")>();
  return {
    ...real,
    access: vi.fn(async () => null),
    schemas: vi.fn(async (_wc: unknown, body: { source: string }) => LISTS[body.source]),
    review: vi.fn(async () => { throw new real.EngineCallError({ error: "stop here", kind: "test" }, 400); }),
    shortcutsPlan: vi.fn(async () => ANSWER),
  };
});

import { ModelItemEditor } from "./ModelItemEditor";
import * as engine from "./engineClient";
import { AUTOSAVE_DELAY_MS } from "./autosave";
import { FLAT_SOURCE, SEVERAL_LINE, countLine, newProductName, productLine } from "./lakehouseWords";
import {
  ModelDefinition, SourceDefinition, addedLakehouses, emptyDefinition, fromParts, lakehousesOf, toParts, withLakehouses,
} from "./ModelItemDefinition";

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
const button = (text: string) => Array.from(el.querySelectorAll("button")).find((b) => b.textContent === text) as HTMLButtonElement;
const click = async (x: HTMLElement) => { await act(async () => { x.click(); }); await flush(); };
const rows = () => Array.from(el.querySelectorAll("[data-mlb=row]"));
const lastPlan = () => vi.mocked(engine.shortcutsPlan).mock.calls.at(-1)?.[1];

describe("MLB1: several lakehouses on Choose a source", () => {
  it("one lakehouse: Find keys as before, Add a lakehouse offered, nothing about several", async () => {
    const h = host(saved(), []);
    await open(h.wc);
    expect(button("Find keys and relationships").disabled).toBe(false);
    expect(mlb("add").textContent).toBe("Add a lakehouse");
    expect(el.textContent).not.toContain(SEVERAL_LINE);
    expect(el.querySelector("[data-mlb=dry-run]")).toBeNull();
  });

  it("Add a lakehouse: several picked from any workspace; rows, the reason for one without schemas, the dry run's lines", async () => {
    const h = host(saved(), [{ selectedDatahubItem: [pick(CRM, "crm_lh", WS2), pick(FLAT, "flat_lh")] }]);
    await open(h.wc);
    await click(mlb("add"));
    expect(h.openDialog).toHaveBeenCalledWith(expect.objectContaining({ multiSelectionEnabled: true, workspaceNavigationEnabled: true, supportedTypes: ["Lakehouse"] }));
    expect(rows().map((r) => r.querySelector("h3")?.textContent)).toEqual(["crm_lh", "flat_lh"]);
    // crm_lh: its only schema with tables is ticked; flat_lh: no schemas, the plain reason and nothing to tick
    const crm = rows()[0];
    expect(Array.from(crm.querySelectorAll<HTMLInputElement>("input[type=checkbox]")).filter((b) => b.checked).map((b) => b.value)).toEqual(["crm_silver"]);
    expect(rows()[1].querySelector("[data-mlb=refused]")?.textContent).toBe(FLAT_SOURCE);
    expect(rows()[1].querySelectorAll("input[type=checkbox]")).toHaveLength(0);
    // several: Find keys waits with one line, the count and where they meet
    expect(button("Find keys and relationships").disabled).toBe(true);
    expect(el.textContent).toContain(SEVERAL_LINE);
    expect(mlb("count").textContent).toBe(countLine(3, 2));
    expect(mlb("product").textContent).toContain("Combined in a lakehouse named as a product, if there is one; else in a new one.");
    // the dry run: the lakehouses with schemas and their ticks, the product left to the engine's suggestion
    await click(mlb("dry-run"));
    expect(lastPlan()).toEqual({
      workspace: WS, source: SAP, source_name: "sap_lh", item_name: "Sales model", product: null,
      sources: [{ workspace: WS, source: SAP, source_name: "sap_lh", schemas: ["sap_silver"] },
        { workspace: WS2, source: CRM, source_name: "crm_lh", schemas: ["crm_silver"] }],
    });
    const lines = Array.from(el.querySelectorAll("[data-mlb=answer] p")).map((p) => p.textContent ?? "");
    expect(lines).toEqual(ANSWER.lines.map((l) => l.text));
    for (const l of lines) expect(l.split(/\s+/).length).toBeLessThanOrEqual(25);
    expect(mlb("product").textContent).toContain("Combined in sales_product_lh, suggested by its name.");
    expect(vi.mocked(engine.review)).not.toHaveBeenCalled();
    // the item keeps every lakehouse, the first its own
    await flush(AUTOSAVE_DELAY_MS + 200);
    expect(lakehousesOf(h.saved().source).map((l) => [l.displayName, l.schemas])).toEqual([
      ["sap_lh", ["sap_silver"]], ["crm_lh", ["crm_silver"]], ["flat_lh", []]]);
  });

  it("Change picks the product; Use a new lakehouse sends new; Remove back to one saves the item exactly as before", async () => {
    const h = host(saved(), [{ selectedDatahubItem: [pick(CRM, "crm_lh")] }, { selectedDatahubItem: [pick(GOLD, "gold_lh")] }]);
    const before = JSON.stringify(h.saved().source);
    await open(h.wc);
    await click(mlb("add"));
    await click(mlb("change"));
    expect(mlb("product").textContent).toContain("Combined in gold_lh.");
    await click(mlb("dry-run"));
    expect(lastPlan()?.product).toEqual({ workspace: WS, source: GOLD, source_name: "gold_lh" });
    await click(mlb("new"));
    expect(mlb("product").textContent).toContain(`Combined in a new lakehouse, ${newProductName("Sales model")}, made on Create.`);
    expect(el.querySelector("[data-mlb=answer]")).toBeNull();                     // the last dry run was for another product
    await click(mlb("dry-run"));
    expect(lastPlan()?.product).toBe("new");
    await click(rows()[0].querySelector<HTMLButtonElement>("[data-mlb=remove]")!);
    expect(rows()).toHaveLength(0);
    expect(button("Find keys and relationships").disabled).toBe(false);
    await flush(AUTOSAVE_DELAY_MS + 200);
    expect(JSON.stringify(h.saved().source)).toBe(before);
  });

  it("at most 10 lakehouses: Add a lakehouse is off when full", async () => {
    const nine = Array.from({ length: 9 }, (_, i) => ({ workspaceId: WS, itemId: `l${i}`, displayName: `l${i}`, schemas: [] as string[] }));
    const h = host({ ...saved(), source: withLakehouses(source(), nine) }, []);
    await open(h.wc);
    expect(mlb("add").disabled).toBe(true);
  });
});

describe("MLB1: the item definition", () => {
  it("an item with sources and product round-trips; the first entry follows the source's own schemas", () => {
    const two = withLakehouses(source(), [{ workspaceId: WS2, itemId: CRM, displayName: "crm_lh", schemas: ["crm_silver"] }]);
    const d = { ...saved(), source: { ...two, product: { workspaceId: WS, itemId: GOLD, displayName: "gold_lh" } } };
    const back = fromParts(toParts(d)).source!;
    expect(back.sources).toEqual([{ workspaceId: WS, itemId: SAP, displayName: "sap_lh", schemas: ["sap_silver"] },
      { workspaceId: WS2, itemId: CRM, displayName: "crm_lh", schemas: ["crm_silver"] }]);
    expect(back.product).toEqual({ workspaceId: WS, itemId: GOLD, displayName: "gold_lh" });
    const moved = fromParts(toParts({ ...d, source: { ...d.source, schema: "sap" } })).source!;
    expect(moved.sources?.[0].schemas).toEqual(["sap"]);
    expect(fromParts(toParts({ ...d, source: { ...d.source, product: { workspaceId: WS, displayName: "x_product", create: true } } })).source!.product)
      .toEqual({ workspaceId: WS, displayName: "x_product", create: true });
  });

  it("an item without them is unchanged; one left, or a broken list, reads as one lakehouse", () => {
    const one = saved();
    expect(fromParts(toParts(one)).source).toEqual({ ...one.source });
    expect("sources" in fromParts(toParts(one)).source!).toBe(false);
    const broken = fromParts(toParts({ ...one, source: { ...source(), sources: [{ bad: 1 } as never, { workspaceId: WS, itemId: SAP, displayName: "sap_lh", schemas: [] }],
      product: { workspaceId: WS, itemId: GOLD, displayName: "gold_lh" } } })).source!;
    expect("sources" in broken || "product" in broken).toBe(false);
    expect(addedLakehouses(withLakehouses(source(), []))).toEqual([]);
  });

  it("the words: at most 25 each, and a product name never holds +", () => {
    expect(newProductName("Sales model 1")).toBe("Sales_model_1_product");
    expect(newProductName("1+2")).toBe("lh_1_2_product");
    for (const t of [SEVERAL_LINE, FLAT_SOURCE, productLine(source()), countLine(3, 4)]) expect(t.split(/\s+/).length).toBeLessThanOrEqual(25);
  });
});
