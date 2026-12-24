// @vitest-environment jsdom
// FIX1 (14 December 2026, the founder's test): a lakehouse added from another workspace than the item showed "The schemas
// could not be listed: no lakehouse/warehouse/SQL database named or with id '<id>' in workspace '<id>' Type the schema
// as the lakehouse spells it." Now the picker's workspace name goes to the engine, which looks where the lakehouse is
// (fabric_backend/workload_api._locate); the row says it is in another workspace and that it joins only through a
// schema shortcut; ids the engine found elsewhere are kept for the dry run; a lakehouse not found is said in plain words,
// with no id and no Schema box. Synthetic ids and names only.
import React from "react";
import { createRoot, Root } from "react-dom/client";
import { act } from "react-dom/test-utils";
import { MemoryRouter, Route } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const WS = "11111111-1111-1111-1111-111111111111";
const WS2 = "44444444-4444-4444-4444-444444444444";
const SAP = "22222222-2222-2222-2222-222222222222";
const CRM = "55555555-5555-5555-5555-555555555555";
const ENDPOINT = "88888888-8888-8888-8888-888888888888";
const GONE = "99999999-9999-9999-9999-999999999999";
const ITEM = "33333333-3333-3333-3333-333333333333";
const GUID = /[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/i;

const LISTS: Record<string, unknown> = {
  [SAP]: { schemas: [{ schema: "sap_silver", tables: 17 }], preselect: "sap_silver", note: "" },
  [CRM]: { schemas: [{ schema: "crm_silver", tables: 21 }], preselect: "crm_silver", note: "", item_type: "Lakehouse",
    schemas_enabled: true, workspace_id: WS2 },
  // the picker gave a SQL endpoint's id in the item's workspace; the engine found the lakehouse in WS2
  [ENDPOINT]: { schemas: [{ schema: "crm_silver", tables: 21 }], preselect: "crm_silver", note: "", item_type: "Lakehouse",
    schemas_enabled: true, workspace_id: WS2,
    located: { workspace_id: WS2, item_id: CRM, name: "crm_lh", how: ["other_workspace", "sql_endpoint"],
      words: "found in another workspace than the one the picker named; the picker gave the id of its SQL analytics endpoint; the lakehouse of that endpoint is used." } },
};

const ANSWER = {
  shortcuts: [] as unknown[], refused: [] as unknown[], clashes: [] as unknown[], schema: "a+b", product: { name: "p", item_id: "p" },
  scope: { needs: "OneLake.ReadWrite.All", granted: false }, conflict_policy: "Abort", deletes: 0,
  create: { ready: false, why: [] as string[] }, plan: { possible: false, why: "" }, dry_run: true, note: "", confirm: null as string | null,
  lines: [] as { kind: string; text: string }[],
};

vi.mock("./engineClient", async (orig) => {
  const real = await orig<typeof import("./engineClient")>();
  return {
    ...real,
    access: vi.fn(async () => null),
    schemas: vi.fn(async (_wc: unknown, body: { source: string }) => {
      if (body.source === GONE) {
        throw new real.EngineCallError({ error: `schemas: no lakehouse/warehouse/SQL database named or with id '${GONE}' in workspace ${WS}`, kind: "not_found" }, 404);
      }
      return LISTS[body.source];
    }),
    review: vi.fn(async () => { throw new real.EngineCallError({ error: "stop here", kind: "test" }, 400); }),
    shortcutsPlan: vi.fn(async () => ANSWER),
  };
});

import { ModelItemEditor } from "./ModelItemEditor";
import * as engine from "./engineClient";
import { AUTOSAVE_DELAY_MS } from "./autosave";
import { locatedLine, otherWorkspaceLine } from "./lakehouseWords";
import { schemaProblem, withoutIds } from "./sourceWords";
import { ModelDefinition, SourceDefinition, emptyDefinition, fromParts, lakehousesOf, toParts } from "./ModelItemDefinition";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

function source(extra: Partial<SourceDefinition> = {}): SourceDefinition {
  return { version: 1, platform: "fabric", workspaceId: WS, itemId: SAP, itemType: "Lakehouse", displayName: "sap_lh", schema: "sap_silver", ...extra };
}

function saved(extra: Partial<SourceDefinition> = {}): ModelDefinition {
  const d = emptyDefinition();
  return { ...d, item: { ...d.item, view: "empty" }, source: source(extra) };
}

const pick = (id: string, name: string, ws = WS, workspaceName?: string) => ({ itemObjectId: id, workspaceObjectId: ws,
  datahubItemUI: { displayName: name, fabricItemType: "Lakehouse", workspaceName } });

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
const click = async (x: HTMLElement) => { await act(async () => { x.click(); }); await flush(); };
const rows = () => Array.from(el.querySelectorAll("[data-mlb=row]"));
const lastPlan = () => vi.mocked(engine.shortcutsPlan).mock.calls.at(-1)?.[1];
const lastSchemas = () => vi.mocked(engine.schemas).mock.calls.at(-1)?.[1];

describe("FIX1: a lakehouse added from another workspace", () => {
  it("its schemas are asked where it is, with the workspace's name; the row says how it joins", async () => {
    const h = host(saved(), [{ selectedDatahubItem: [pick(CRM, "crm_lh", WS2, "Alpha data")] }]);
    await open(h.wc);
    await click(mlb("add"));
    expect(lastSchemas()).toEqual({ workspace: WS2, source: CRM, source_name: "crm_lh", with_kind: true, workspace_name: "Alpha data" });
    const row = rows()[0];
    expect(row.querySelector("[data-mlb=other-workspace]")?.textContent).toBe(otherWorkspaceLine("Alpha data"));
    expect(otherWorkspaceLine("Alpha data").split(/\s+/).length).toBeLessThanOrEqual(25);
    expect(Array.from(row.querySelectorAll<HTMLInputElement>("input[type=checkbox]")).filter((b) => b.checked).map((b) => b.value)).toEqual(["crm_silver"]);
    expect(row.textContent).not.toMatch(GUID);
    await click(mlb("dry-run"));
    expect(lastPlan()?.sources[1]).toEqual({ workspace: WS2, source: CRM, source_name: "crm_lh", schemas: ["crm_silver"], workspace_name: "Alpha data" });
    await flush(AUTOSAVE_DELAY_MS + 200);
    expect(lakehousesOf(h.saved().source)[1]).toEqual({ workspaceId: WS2, itemId: CRM, displayName: "crm_lh", schemas: ["crm_silver"], workspaceName: "Alpha data" });
  });

  it("a lakehouse in the item's own workspace gets no such line", async () => {
    const h = host(saved(), [{ selectedDatahubItem: [pick(CRM, "crm_lh", WS)] }]);
    await open(h.wc);
    await click(mlb("add"));
    expect(el.querySelector("[data-mlb=other-workspace]")).toBeNull();
  });

  it("ids the engine found elsewhere are kept, and said", async () => {
    const h = host(saved(), [{ selectedDatahubItem: [pick(ENDPOINT, "crm_lh", WS)] }]);
    await open(h.wc);
    await click(mlb("add"));
    await flush();
    const row = rows()[0];
    expect(row.getAttribute("data-item")).toBe(CRM);
    expect(row.querySelector("[data-mlb=located]")?.textContent).toBe(locatedLine("crm_lh", (LISTS[ENDPOINT] as { located: { words: string } }).located.words));
    expect(row.querySelector("[data-mlb=other-workspace]")?.textContent).toBe(otherWorkspaceLine(undefined));
    await click(mlb("dry-run"));
    expect(lastPlan()?.sources[1]).toEqual({ workspace: WS2, source: CRM, source_name: "crm_lh", schemas: ["crm_silver"] });
  });

  it("not found: plain words, no id, no Schema box", async () => {
    const h = host(saved(), [{ selectedDatahubItem: [pick(GONE, "gone_lh", WS2)] }]);
    await open(h.wc);
    await click(mlb("add"));
    const row = rows()[0];
    expect(row.textContent).toContain("gone_lh could not be found with your sign-in. Choose it again, or ask for Viewer on its workspace.");
    expect(row.textContent).not.toMatch(GUID);
    expect(row.querySelector("input:not([type=checkbox])")).toBeNull();
  });
});

describe("FIX1: an engine sentence without ids", () => {
  it("not_found is said in plain words and offers no typing", () => {
    expect(schemaProblem({ error: `no lakehouse named or with id '${GONE}' in workspace ${WS}`, kind: "not_found" }, "shop_lh"))
      .toEqual({ line: "shop_lh could not be found with your sign-in. Choose it again, or ask for Viewer on its workspace.", typeIt: false });
  });
  it("any other sentence loses its ids and keeps the way on", () => {
    const p = schemaProblem({ error: `The SQL endpoint of workspace '${WS}' did not answer.`, kind: "sql_timeout" }, "shop_lh");
    expect(p.line).toBe("The schemas could not be listed: The SQL endpoint of workspace did not answer. Type the schema as the lakehouse spells it.");
    expect(p.typeIt).toBe(true);
    expect(withoutIds(`item with id ${SAP}, in ${WS}.`)).toBe("item, in.");
  });
});
