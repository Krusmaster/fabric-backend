// @vitest-environment jsdom
// SC1: seen live in the Krusgraph item's Choose a source view, right after "Recovered changes from 20:22 UTC that were not
// saved in Fabric yet; they are being saved now. Someone else saved this item at 19:41 UTC.": the Schema radio group showed
// a schema selected, yet Find keys and relationships answered "'schema' is required: a non-empty text of at most 128
// characters" (workload_api.py). The editor kept the schema twice: its own state (the radio group) and the source's
// (`source.schema`, what the review request sends). A draft recovered from this browser is not read through migrate, so
// a source without a schema stayed without one while the radio group showed the editor's fallback.
// Now the recovered draft gets the rule every definition from Fabric gets (a missing schema reads as dbo), the radio group
// shows the source's schema, and Find keys waits, with a plain reason, while there is none.
// MLA (1 December 2026): the radio group became checkboxes (several schemas in one plan); the guarantees are the same.
// Also (same round): the recovery note said "they are being saved now" after the save had finished; it now says when.
import React from "react";
import { createRoot, Root } from "react-dom/client";
import { act } from "react-dom/test-utils";
import { MemoryRouter, Route } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("./engineClient", async (orig) => {
  const real = await orig<typeof import("./engineClient")>();
  return {
    ...real,
    access: vi.fn(async () => null),
    // the live lakehouse: dbo with one table, shop with seven; two schemas with tables, so none is preselected
    schemas: vi.fn(async () => ({ schemas: [{ schema: "dbo", tables: 1 }, { schema: "shop", tables: 7 }], preselect: null, note: "" })),
    review: vi.fn(async () => { throw new real.EngineCallError({ error: "stop here", kind: "test" }, 400); }),
  };
});

import { ModelItemEditor } from "./ModelItemEditor";
import { EmptyView, NO_SCHEMA_LINE } from "./ModelItemViews";
import { AUTOSAVE_DELAY_MS, DRAFT_PREFIX, recover, recoveryNote } from "./autosave";
import * as engine from "./engineClient";
import { ModelDefinition, SourceDefinition, emptyDefinition, fromParts, toParts } from "./ModelItemDefinition";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const WS = "11111111-1111-1111-1111-111111111111";
const LH = "22222222-2222-2222-2222-222222222222";
const ITEM = "33333333-3333-3333-3333-333333333333";

function source(schema?: string): SourceDefinition {
  return { version: 1, platform: "fabric", workspaceId: WS, itemId: LH, itemType: "Lakehouse", displayName: "shop_lh",
    ...(schema === undefined ? {} : { schema }) } as SourceDefinition;
}

/** What Fabric has: another session saved revision 2 at 19:41 UTC. */
function inFabric(): ModelDefinition {
  const d = emptyDefinition();
  return { ...d, item: { ...d.item, view: "empty", saved: { rev: 2, at: "2026-11-30T19:41:00.000Z", session: "other" } }, source: source("dbo") };
}

/** The draft this browser kept (made on revision 1, at 20:22 UTC), its source without a schema. */
function draft(schema?: string) {
  const d = emptyDefinition();
  const def: ModelDefinition = { ...d, item: { ...d.item, view: "empty" }, source: source(schema) };
  return { v: 1 as const, itemId: ITEM, at: "2026-11-30T20:22:00.000Z", baseRev: 1, base: {}, def };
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
  // The drafts below are dated 2026-11-30 20:22 UTC and a draft older than DRAFT_MAX_AGE_MS (7 days) is dropped,
  // so the clock is pinned a few minutes after the draft instead of following the real date.
  vi.setSystemTime(new Date("2026-11-30T20:25:00.000Z"));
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
  for (let i = 0; i < 40 && !el.querySelector("input[type=checkbox]"); i++) await flush(25);   // MLA: checkboxes
  await flush();
}
const checked = () => Array.from(el.querySelectorAll<HTMLInputElement>("input[type=checkbox]")).filter((x) => x.checked).map((x) => x.value);
const findKeys = () => Array.from(el.querySelectorAll("button")).find((b) => b.textContent === "Find keys and relationships") as HTMLButtonElement;
const sentSchema = () => (vi.mocked(engine.review).mock.calls.at(-1)?.[1] as engine.SourceRequest | undefined)?.schema;

describe("SC1: Find keys sends the schema the radio group shows", () => {
  for (const [what, schema] of [["an empty schema", ""], ["no schema", undefined]] as const) {
    it(`recovered draft with ${what}, two schemas listed: the selected radio is the schema sent`, async () => {
      localStorage.setItem(DRAFT_PREFIX + ITEM, JSON.stringify(draft(schema)));
      const h = host(inFabric());
      await open(h.wc);
      expect(el.textContent).toMatch(/Recovered changes from 20:22 UTC/);
      expect(el.textContent).toMatch(/Someone else saved this item at 19:41 UTC/);
      expect(checked()).toHaveLength(1);
      const shown = checked()[0];
      expect(findKeys().disabled).toBe(false);
      await act(async () => { findKeys().click(); });
      await flush();
      expect(sentSchema()).toBe(shown);                       // was undefined: "'schema' is required"
      expect(el.textContent).not.toMatch(/'schema' is required/);
    });
  }

  it("recovered draft: choosing shop sends shop", async () => {
    localStorage.setItem(DRAFT_PREFIX + ITEM, JSON.stringify(draft("")));
    const h = host(inFabric());
    await open(h.wc);
    // MLA: the list is checkboxes: dbo (the recovered draft's) is ticked; untick it and tick shop
    const box = (v: string) => Array.from(el.querySelectorAll<HTMLInputElement>("input[type=checkbox]")).find((x) => x.value === v)!;
    await act(async () => { box("dbo").click(); });
    await flush();
    await act(async () => { box("shop").click(); });
    await flush();
    expect(checked()).toEqual(["shop"]);
    await act(async () => { findKeys().click(); });
    await flush();
    expect(sentSchema()).toBe("shop");
  });

  it("recover gives a draft's source without a schema the rule a definition from Fabric gets", () => {
    const fabric = { ...inFabric(), source: source("shop") };   // differs from the draft, so there is something to recover
    for (const s of ["", undefined, "  "]) {
      const r = recover(draft(s), fabric);
      expect(r?.def.source?.schema).toBe("dbo");
    }
    expect(recover(draft("shop"), inFabric())?.def.source?.schema).toBe("shop");
  });

  it("a source without a schema: Find keys waits and says why", () => {
    act(() => {
      root.render(<EmptyView source={source("")} schema="" onSchemaChange={() => undefined} onChooseLakehouse={() => undefined}
        onReview={() => { throw new Error("must not be called"); }}
        schemas={{ loading: false, list: { schemas: [{ schema: "dbo", tables: 1 }, { schema: "shop", tables: 7 }], preselect: null, note: "" } as never }} />);
    });
    expect(findKeys().disabled).toBe(true);
    expect(el.textContent).toContain(NO_SCHEMA_LINE);
  });
});

describe("SC1: the recovery note after the save", () => {
  it("says the recovered changes were saved, and when, once Fabric has confirmed the save", async () => {
    localStorage.setItem(DRAFT_PREFIX + ITEM, JSON.stringify(draft("shop")));
    const h = host(inFabric());
    await open(h.wc);
    const note = () => el.querySelector(".kg-autosave-note")?.textContent ?? "";
    expect(note()).toMatch(/they are being saved now/);
    await flush(AUTOSAVE_DELAY_MS + 200);
    expect(h.saved().source?.schema).toBe("shop");
    expect(el.querySelector(".kg-autosave-line")?.textContent).toMatch(/✓ Saved \d\d:\d\d UTC/);
    expect(note()).not.toMatch(/being saved now/);
    expect(note()).toMatch(/^Recovered changes from 20:22 UTC were saved in Fabric at \d\d:\d\d UTC\. Someone else saved this item at 19:41 UTC\./);
  });

  it("recoveryNote: present tense before the save, past tense with the time after it", () => {
    const r = { def: emptyDefinition(), baseRev: 2, at: "2026-11-30T20:22:00.000Z", conflict: { at: "2026-11-30T19:41:00.000Z", kept: 0, overwritten: 0 } };
    expect(recoveryNote(r)).toBe("Recovered changes from 20:22 UTC that were not saved in Fabric yet; they are being saved now. "
      + "Someone else saved this item at 19:41 UTC. None of your decisions differ from theirs.");
    expect(recoveryNote(r, "2026-11-30T20:27:05.000Z")).toBe("Recovered changes from 20:22 UTC were saved in Fabric at 20:27 UTC. "
      + "Someone else saved this item at 19:41 UTC. None of your decisions differ from theirs.");
  });
});
