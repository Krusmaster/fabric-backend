// @vitest-environment jsdom
// MLA (docs/SMOOTH/MULTI-SOURCE-WORKLOAD.md, round MLA; the founder's decision of 1 December 2026): several schemas of one
// lakehouse in one Model item. Choose a source lists the schemas as checkboxes; the ticked ones are one plan, sent as
// `sap+crm` (the engine already plans that, SM5). SC1's guarantees stay: the schemas shown ticked are the ones sent, and
// Find keys waits with a plain reason while none is ticked. An item saved with one schema opens and plans as before.
import React from "react";
import { createRoot, Root } from "react-dom/client";
import { act } from "react-dom/test-utils";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter, Route } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const LIST = {
  schemas: [{ schema: "sap", tables: 17 }, { schema: "crm", tables: 21 }, { schema: "sap_silver", tables: 17 }, { schema: "dbo", tables: 0 }],
  preselect: null as string | null,
  note: "",
};

vi.mock("./engineClient", async (orig) => {
  const real = await orig<typeof import("./engineClient")>();
  return {
    ...real,
    access: vi.fn(async () => null),
    schemas: vi.fn(async () => LIST),
    review: vi.fn(async () => { throw new real.EngineCallError({ error: "stop here", kind: "test" }, 400); }),
  };
});

import { ModelItemEditor } from "./ModelItemEditor";
import { EmptyView, NO_SCHEMA_LINE, SchemaChoice } from "./ModelItemViews";
import * as engine from "./engineClient";
import { schemaToUse } from "./buildWords";
import { itemsOf } from "./createRun";
import { schemaChoiceLines, schemaOptions, tickedSchemas } from "./sourceWords";
import { reviewLabel } from "./waitWords";
import { AUTOSAVE_DELAY_MS } from "./autosave";
import {
  MAX_SCHEMAS, ModelDefinition, SourceDefinition, chooseSchemas, emptyDefinition, fromParts, schemaSlug, schemasOf, toParts, withSchema,
} from "./ModelItemDefinition";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const WS = "11111111-1111-1111-1111-111111111111";
const LH = "22222222-2222-2222-2222-222222222222";
const ITEM = "33333333-3333-3333-3333-333333333333";

function source(extra: Partial<SourceDefinition>): SourceDefinition {
  return { version: 1, platform: "fabric", workspaceId: WS, itemId: LH, itemType: "Lakehouse", displayName: "sales_product_lh", schema: "sap", ...extra };
}

function saved(extra: Partial<SourceDefinition>): ModelDefinition {
  const d = emptyDefinition();
  return { ...d, item: { ...d.item, view: "empty" }, source: source(extra) };
}

function host(initial: ModelDefinition) {
  const fabric = { parts: toParts(initial) };
  const wc = {
    itemCrud: {
      getItem: vi.fn(async () => ({ item: { id: ITEM, workspaceId: WS, displayName: "Model 1", type: "Org.Krusgraph.Model" } })),
      getItemDefinition: vi.fn(async () => ({ definition: { parts: fabric.parts } })),
      updateItemDefinition: vi.fn(async (p: { payload?: { definition?: { parts?: typeof fabric.parts } } }) => {
        fabric.parts = p?.payload?.definition?.parts ?? [];
        return {};
      }),
    },
    datahub: { openDialog: vi.fn(async () => ({})) },
    notification: { open: vi.fn(async () => ({})) },
    navigation: { navigate: vi.fn() },
  };
  return { wc, saved: () => fromParts(fabric.parts) };
}

let el: HTMLDivElement;
let root: Root;
beforeEach(() => {
  vi.useFakeTimers();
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
  for (let i = 0; i < 40 && !el.querySelector("input[type=checkbox]"); i++) await flush(25);
  await flush();
}
const boxes = () => Array.from(el.querySelectorAll<HTMLInputElement>("input[type=checkbox]"));
const box = (v: string) => boxes().find((x) => x.value === v)!;
const ticked = () => boxes().filter((x) => x.checked).map((x) => x.value);
const findKeys = () => Array.from(el.querySelectorAll("button")).find((b) => b.textContent === "Find keys and relationships") as HTMLButtonElement;
const sent = () => (vi.mocked(engine.review).mock.calls.at(-1)?.[1] as engine.SourceRequest | undefined)?.schema;
const click = async (x: HTMLElement) => { await act(async () => { x.click(); }); await flush(); };

describe("MLA: the schemas are checkboxes and the ticked ones are one plan", () => {
  it("an item saved with sap: sap is ticked and nothing else; tick crm, Find keys sends sap+crm and the item keeps both", async () => {
    const h = host(saved({ schema: "sap" }));
    await open(h.wc);
    expect(boxes().map((b) => b.value)).toEqual(["sap", "crm", "dbo", "sap_silver"]);   // source schemas first, own ones last
    expect(ticked()).toEqual(["sap"]);
    expect(box("dbo").disabled).toBe(true);                                    // no tables
    expect(el.textContent).not.toMatch(/one plan\./);                          // one schema: no count line, as before
    await click(box("crm"));
    expect(ticked()).toEqual(["sap", "crm"]);
    expect(el.textContent).toContain("2 schemas, 38 tables, one plan.");
    await click(findKeys());
    expect(sent()).toBe("sap+crm");
    await flush(AUTOSAVE_DELAY_MS + 200);
    expect(h.saved().source?.schema).toBe("sap+crm");
    expect(h.saved().source?.schemas).toEqual(["sap", "crm"]);
  });

  it("nothing ticked: Find keys waits and says why; the shown ticks are always what is sent", async () => {
    const h = host(saved({ schema: "sap+crm", schemas: ["sap", "crm"] }));
    await open(h.wc);
    expect(ticked()).toEqual(["sap", "crm"]);
    await click(box("sap"));
    await click(findKeys());
    expect(sent()).toBe("crm");
    await click(box("crm"));
    expect(ticked()).toEqual([]);
    expect(findKeys().disabled).toBe(true);
    expect(el.textContent).toContain(NO_SCHEMA_LINE);
  });

  it("a Krusgraph output schema ticked with a source schema: one line asks", async () => {
    const h = host(saved({ schema: "sap" }));
    await open(h.wc);
    await click(box("sap_silver"));
    expect(el.textContent).toContain("sap_silver is Krusgraph output; plan it with its source?");
  });
});

describe("MLA: the list, pure", () => {
  const many = { schemas: Array.from({ length: 11 }, (_, i) => ({ schema: `s${i}`, tables: 1 })), preselect: null as string | null, note: "" };

  it("at most 10 ticked: the others are disabled and one line says so", () => {
    const ten = many.schemas.slice(0, MAX_SCHEMAS).map((x) => x.schema).join("+");
    const doc = new DOMParser().parseFromString(renderToStaticMarkup(
      <SchemaChoice schema={ten} schemas={{ loading: false, list: many }} onSchemaChange={() => undefined} />), "text/html");
    const all = Array.from(doc.querySelectorAll<HTMLInputElement>("input[type=checkbox]"));
    expect(all.filter((x) => x.checked)).toHaveLength(10);
    expect(all.filter((x) => x.disabled).map((x) => x.value)).toEqual(["s10"]);
    expect(doc.body.textContent).toContain("At most 10 schemas in one plan.");
  });

  it("each line is at most 25 words", () => {
    const options = schemaOptions(LIST);
    for (const l of schemaChoiceLines(["sap", "crm", "sap_silver"], options)) expect(l.text.split(/\s+/).length).toBeLessThanOrEqual(25);
  });

  it("the ticks follow the list's spelling and leave out a schema the list does not hold", () => {
    expect(tickedSchemas("SAP+crm+gone", schemaOptions(LIST))).toEqual(["sap", "crm"]);
    expect(tickedSchemas("", schemaOptions(LIST))).toEqual([]);
  });

  it("the preselection is today's rule: the only schema with tables, nothing else", () => {
    const one = { schemas: [{ schema: "dbo", tables: 0 }, { schema: "shop", tables: 7 }], preselect: "shop" };
    expect(schemaToUse(one)).toBe("shop");
    expect(schemaToUse(LIST)).toBeUndefined();                                 // two with tables: the person ticks
    expect(schemaToUse(LIST, "SAP+crm")).toBe("sap+crm");                       // each as the list spells it
    expect(schemaToUse(LIST, "sap+gone")).toBe("sap");                         // one no longer there is left out
    expect(schemaToUse(LIST, "gone+lost")).toBeUndefined();
  });

  it("the typed schema (the list could not be read) takes sap+crm as before", () => {
    let got = "";
    act(() => {
      root.render(<EmptyView source={source({ schema: "sap" })} schema="sap" onSchemaChange={(s) => { got = s; }} onChooseLakehouse={() => undefined}
        onReview={() => undefined} schemas={{ loading: false, error: { error: "not listed", kind: "unexpected" } }} />);
    });
    const input = el.querySelector("input:not([type])") as HTMLInputElement ?? el.querySelector("input[type=text]") as HTMLInputElement;
    expect(input).toBeTruthy();
    const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!;
    act(() => { setter.call(input, "sap+crm"); input.dispatchEvent(new Event("input", { bubbles: true })); });
    expect(got).toBe("sap+crm");
  });

  it("default names and the wait line never show +", () => {
    expect(schemaSlug("sap+crm")).toBe("sap_crm");
    expect(schemaSlug("dbo")).toBe("dbo");
    const items = itemsOf({ kind: "pipeline", name: "p" } as never, [{ kind: "pipeline", name: "p" }] as never, "sap+crm");
    expect(items.map((i) => i.name)).toEqual(["p", "silver_sap_crm", "gold_sap_crm", "p_check"]);
    expect(reviewLabel("sap+crm")).toBe("Reading the tables in sap and crm and finding keys and links…");
    expect(reviewLabel("shop")).toBe("Reading the tables in shop and finding keys and links…");
  });
});

describe("MLA: the item definition", () => {
  const roundTrip = (s: Partial<SourceDefinition>) => fromParts(toParts(saved(s))).source!;

  it("an item saved as dbo, sap or sap+crm loads with its schemas and saves back the same schema", () => {
    for (const [schema, list] of [["dbo", ["dbo"]], ["sap", ["sap"]], ["sap+crm", ["sap", "crm"]]] as const) {
      const loaded = roundTrip({ schema });
      expect(schemasOf(loaded)).toEqual(list);
      expect(loaded.schema).toBe(schema);
      expect(fromParts(toParts({ ...saved({}), source: loaded })).source!.schema).toBe(schema);
    }
    const one = roundTrip({ schema: "sap" });
    expect("schemas" in one).toBe(false);                                     // one schema: the item is as before MLA
    expect(roundTrip({ schema: "sap+crm" }).schemas).toEqual(["sap", "crm"]);
  });

  it("schemas wins when the two differ; empty and broken names go; nothing left reads as dbo", () => {
    expect(roundTrip({ schema: "sap", schemas: ["crm", "sap"] })).toMatchObject({ schema: "crm+sap", schemas: ["crm", "sap"] });
    expect(roundTrip({ schema: "sap+crm", schemas: ["", " ", "a+b", 7 as never, "crm", "CRM"] })).toMatchObject({ schema: "crm" });
    expect(roundTrip({ schema: "", schemas: [] }).schema).toBe("dbo");
    expect(roundTrip({ schema: undefined as never }).schema).toBe("dbo");
  });

  it("SC1's rule: a recovered draft and a migrated item agree", () => {
    for (const s of [{ schema: "sap+crm" }, { schema: "sap", schemas: ["sap", "crm"] }, { schema: "" }, { schema: "shop" }]) {
      expect(withSchema(source(s as Partial<SourceDefinition>))).toEqual(roundTrip(s as Partial<SourceDefinition>));
    }
  });

  it("choosing schemas keeps the list only for two or more", () => {
    expect(chooseSchemas(source({}), ["sap", "crm"])).toMatchObject({ schema: "sap+crm", schemas: ["sap", "crm"] });
    expect("schemas" in chooseSchemas(source({ schemas: ["sap", "crm"] }), ["crm"])).toBe(false);
    expect(chooseSchemas(source({}), []).schema).toBe("");
  });
});
