// @vitest-environment jsdom
// 2026-12-23, round PRESCAN1 (round 1): the first screen "Suggested data products" from the names pass
// (PrescanView.tsx, prescanWords.ts, scan.json in ModelItemDefinition.ts). With the real editor rendered and the engine
// mocked (no network): with the engine's switch off (no `prescan` in /access) nothing new is called or shown and an item
// is saved as before; on, an item without a source reads the names with a visible line and a Stop, shows one card per
// suggestion, keeps scan.json, and Plan this hands the card to the existing plan flow without starting the check.
import React from "react";
import { createRoot, Root } from "react-dom/client";
import { act } from "react-dom/test-utils";
import { MemoryRouter, Route } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ScanFile, ScanSuggestion } from "./ModelItemDefinition";

const WS = "11111111-1111-1111-1111-111111111111";
const LH = "22222222-2222-2222-2222-222222222222";
const ITEM = "33333333-3333-3333-3333-333333333333";

const CARD: ScanSuggestion = {
  id: "customers", name: "customers", source: LH, source_name: "sales_lh", source_type: "Lakehouse", schema: "shop",
  tables: ["addresses", "customers", "order_items", "orders"],
  keys: [{ table: "orders", columns: ["order_id"], rule: "K2" }, { table: "order_items", columns: ["order_id", "line_no"], rule: "K5" }],
  links: [{ source: "order_items", columns: ["order_id"], target: "orders", rule: "R1" }],
  open_items: ["audit_log: no key found by the name rules"], catalog: "Sales order",
  reasons: ["by name only, not counted", "some roles of a catalog product are here (Sales order)"],
  rank: { evidence: 2, catalog_fit: 1, summable: true, open: 1 },
};
const SCAN: ScanFile = {
  version: 1, kind: "krusgraph-scan", workspace: WS, read_at: "2026-12-23T09:12:00Z", limits: { sources: 10, tables: 300 },
  sources: [{ id: LH, name: "sales_lh", type: "Lakehouse", read_at: "2026-12-23T09:12:00Z", state: "read",
    schemas: [{ schema: "shop", fingerprint: "sha256:0123456789abcdef", tables: [], links: [], suggestions: [CARD] }] }],
  suggestions: [CARD], rank_rule: "Ordered by fixed rules, no score.", next: { resume_from: 10, left: 2 },
};

let accessAnswer: unknown = null;
let scanImpl: (body: any, opts: any) => Promise<any> = async () => ({ scan: SCAN, hidden: 0, read: 1, tables: 7, sources_listed: 12, note: "" });

vi.mock("./engineClient", async (orig) => {
  const real = await orig<typeof import("./engineClient")>();
  return {
    ...real,
    access: vi.fn(async () => accessAnswer),
    scan: vi.fn(async (_wc: unknown, body: any, opts: any) => scanImpl(body, opts)),
    schemas: vi.fn(async () => ({ schemas: [{ schema: "shop", tables: 7 }], preselect: "shop", note: "" })),
    review: vi.fn(async () => { throw new real.EngineCallError({ error: "stop here", kind: "unexpected" }, 500); }),
    check: vi.fn(async () => { throw new Error("the check never starts by itself"); }),
  };
});

import { ModelItemEditor } from "./ModelItemEditor";
import { EditorErrorBoundary } from "./EditorErrorBoundary";
import * as engine from "./engineClient";
import { DefinitionPart, PARTS, emptyDefinition, encodeJson, fromParts, toParts } from "./ModelItemDefinition";
import { NAMES_ONLY, READING_LINE, cardLines, readAt, sameScan, summaryLine } from "./prescanWords";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

function client(parts: DefinitionPart[] = []) {
  return {
    itemCrud: {
      getItem: vi.fn(async () => ({ item: { id: ITEM, workspaceId: WS, displayName: "Model 1", type: "Org.Krusgraph.Model" } })),
      getItemDefinition: vi.fn(async () => ({ definition: { parts } })),
      updateItemDefinition: vi.fn(async () => ({})),
    },
    datahub: { openDialog: vi.fn(async () => null) },
    notification: { open: vi.fn(async () => ({})) },
    navigation: { navigate: vi.fn() },
  };
}

let host: HTMLDivElement;
let root: Root;
beforeEach(() => {
  localStorage.clear();
  vi.mocked(engine.scan).mockClear();
  vi.mocked(engine.review).mockClear();
  vi.mocked(engine.check).mockClear();
  host = document.createElement("div");
  document.body.appendChild(host);
  root = createRoot(host);
});
afterEach(() => {
  act(() => root.unmount());
  host.remove();
  accessAnswer = null;
});

async function flush() {
  for (let i = 0; i < 6; i++) await act(async () => { await new Promise((r) => setTimeout(r, 0)); });
}
const button = (text: RegExp) => Array.from(host.querySelectorAll("button")).find((x) => text.test(x.textContent ?? "")) as HTMLButtonElement | undefined;

async function open(wc = client()) {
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

describe("scan.json in the item definition", () => {
  it("is absent until a pass ran, so an item is saved exactly as before", () => {
    const d = emptyDefinition();
    expect(toParts(d).map((p) => p.path)).toEqual([PARTS.item, PARTS.outputs]);
    expect(fromParts(toParts(d))).toEqual(fromParts(toParts(d)));
    expect("scan" in fromParts(toParts(d))).toBe(false);
  });

  it("round-trips, and a broken or foreign scan.json reads as none", () => {
    const d = { ...emptyDefinition(), scan: SCAN };
    const parts = toParts(d);
    expect(parts.map((p) => p.path)).toEqual([PARTS.item, PARTS.outputs, PARTS.scan]);
    expect(fromParts(parts).scan).toEqual(SCAN);
    const broken = [...toParts(emptyDefinition()), { path: PARTS.scan, payload: "not base64 json", payloadType: "InlineBase64" }];
    expect(fromParts(broken).scan).toBeUndefined();
    const foreign = [...toParts(emptyDefinition()), { path: PARTS.scan, payload: encodeJson({ kind: "other", sources: [] }), payloadType: "InlineBase64" }];
    expect(fromParts(foreign).scan).toBeUndefined();
  });
});

describe("prescanWords", () => {
  it("says where the tables are, the keys by name rules and that nothing was counted", () => {
    const l = cardLines(CARD);
    expect(l.where).toBe("4 tables in sales_lh, schema shop · Sales order");
    expect(l.keys).toBe("Keys found by name rules: orders.order_id (K2), order_items.order_id+line_no (K5).");
    expect(l.open).toEqual(["audit_log: no key found by the name rules"]);
    expect(NAMES_ONLY).toMatch(/not counted/);
    expect(summaryLine(SCAN, 1)).toBe("1 suggestion from 1 source; 2 more sources not read yet; 1 saved source left out because your sign-in cannot open it.");
    expect(readAt("2026-12-23T09:12:00Z")).toMatch(/^Read /);
    expect(readAt("nonsense")).toBe("");
    expect(sameScan(SCAN, { ...SCAN, read_at: "2026-12-24T00:00:00Z" })).toBe(true);
    expect(sameScan(SCAN, { ...SCAN, suggestions: [] })).toBe(false);
  });
});

describe("the first screen", () => {
  it("off (no prescan in /access): no names pass, the Choose source screen as before", async () => {
    accessAnswer = { state: "off", words: "" };
    await open();
    expect(engine.scan).not.toHaveBeenCalled();
    expect(host.textContent).not.toContain("Suggested data products");
    expect(host.textContent).not.toContain(READING_LINE);
    expect(button(/^Choose a source$|Choose a source/)).toBeTruthy();
  });

  it("on, without a source: reads the names with a line and Stop, then one card per suggestion, and writes nothing by itself", async () => {
    accessAnswer = { state: "off", words: "", prescan: { max_sources: 10, max_tables: 300 } };
    let release!: () => void;
    scanImpl = (body) => new Promise((ok) => { release = () => ok({ scan: SCAN, hidden: 0, read: 1, tables: 7, sources_listed: 12, note: "" }); });
    const wc = await open();
    expect(host.textContent).toContain(READING_LINE);
    expect(button(/^Stop$/)).toBeTruthy();
    expect(vi.mocked(engine.scan).mock.calls[0][1]).toEqual({ workspace: WS, item_id: ITEM, read: true, previous: null });
    await act(async () => { release(); });
    await flush();
    const text = host.textContent ?? "";
    expect(text).toContain("Suggested data products");
    expect(text).toContain("4 tables in sales_lh, schema shop");
    expect(text).toContain("Keys found by name rules: orders.order_id (K2)");
    expect(text).toContain("Open items (1)");
    expect(text).not.toContain(READING_LINE);
    expect(host.querySelectorAll("[data-suggestion]").length).toBe(1);
    expect(button(/^Read more$/)).toBeTruthy();
    expect(engine.check).not.toHaveBeenCalled();
    expect(engine.review).not.toHaveBeenCalled();
    // UX1b: opening never writes without a click; the pass read on open is not saved by itself
    await act(async () => { await new Promise((r) => setTimeout(r, 1500)); });
    expect(wc.itemCrud.updateItemDefinition).not.toHaveBeenCalled();
  });

  it("Stop stops waiting and says nothing in Fabric changed", async () => {
    accessAnswer = { state: "off", words: "", prescan: { max_sources: 10, max_tables: 300 } };
    scanImpl = (_b, opts) => new Promise((_ok, no) => {
      opts.signal.addEventListener("abort", () => no(new engine.EngineCallError({ error: "cancelled", kind: "cancelled" }, 0)));
    });
    await open();
    await act(async () => { button(/^Stop$/)!.click(); });
    await flush();
    expect(host.textContent).toContain("Stopped. Nothing in Fabric changed");
    expect(button(/^Stop$/)).toBeUndefined();
  });

  it("Plan this: the card's source and schema, the suggestion ticked, the review read, no check started", async () => {
    accessAnswer = { state: "off", words: "", prescan: { max_sources: 10, max_tables: 300 } };
    scanImpl = async () => ({ scan: SCAN, hidden: 0, read: 1, tables: 7, sources_listed: 12, note: "" });
    const wc = await open();
    await act(async () => { button(/^Plan this$/)!.click(); });
    await flush();
    expect(engine.review).toHaveBeenCalledTimes(1);
    for (let i = 0; i < 30 && !wc.itemCrud.updateItemDefinition.mock.calls.length; i++) {
      await act(async () => { await new Promise((r) => setTimeout(r, 100)); });
    }
    const sent = JSON.stringify(wc.itemCrud.updateItemDefinition.mock.calls.at(-1));
    expect(sent).toContain("scan.json");                     // kept with the click, with the source and the tick
    expect(sent).toContain("source.json");
    const parts = JSON.parse(sent)[0].payload.definition.parts;
    const saved = fromParts(parts);
    expect(saved.outputs.products).toEqual([{ id: "customers", name: "customers" }]);
    expect(saved.source).toMatchObject({ itemId: LH, schema: "shop", displayName: "sales_lh" });
    expect(saved.scan?.suggestions[0].id).toBe("customers");
    const req = vi.mocked(engine.review).mock.calls[0][1];
    expect(req).toMatchObject({ workspace: WS, source: LH, source_name: "sales_lh", schema: "shop" });
    expect(engine.check).not.toHaveBeenCalled();
  });

  it("on, with a saved scan: first shown again for the sources this sign-in can list, then read again", async () => {
    accessAnswer = { state: "off", words: "", prescan: { max_sources: 10, max_tables: 300 } };
    scanImpl = async () => ({ scan: SCAN, hidden: 0, read: 1, tables: 7, sources_listed: 12, note: "" });
    const saved = [...toParts({ ...emptyDefinition(), scan: SCAN })];
    await open(client(saved));
    const bodies = vi.mocked(engine.scan).mock.calls.map((c) => c[1]);
    expect(bodies[0]).toMatchObject({ read: false, previous: SCAN });
    expect(bodies[1]).toMatchObject({ read: true });
  });

  it("on, with a source already chosen: the editor is as before", async () => {
    accessAnswer = { state: "off", words: "", prescan: { max_sources: 10, max_tables: 300 } };
    const source = { version: 1, platform: "fabric", workspaceId: WS, itemId: LH, itemType: "Lakehouse", displayName: "sales_lh", schema: "shop" };
    await open(client([...toParts(emptyDefinition()), { path: PARTS.source, payload: encodeJson(source), payloadType: "InlineBase64" }]));
    expect(engine.scan).not.toHaveBeenCalled();
    expect(host.textContent).not.toContain("Suggested data products");
  });
});
