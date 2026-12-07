// @vitest-environment jsdom
// AG2 (seen live, 2 December 2026): in the dry run's Change drawer ("Choose what to build"), ticking the data agent and
// unticking it again switched the drawer to what looked like the advanced settings, and the drawer jumped to the top.
// The cause: the "More outputs" fold's `open` was worked out on every render from the ticks (open whenever the ticked
// set was not the suggested set and something under the fold was ticked). Unticking the data agent left the suggested
// set, so the fold opened with six more cards, the data product and the suggested products; ticking it again returned to
// the suggested set, so the fold closed and the drawer's content shrank under its scroll position. A fold the person had
// opened themselves was also closed by the same return to the suggested set.
// Now the fold is the person's: it opens as before when the view opens (SM3), and later only when an output under it is
// ticked from outside (a next step). A tick or untick here keeps the view, the drawer's scroll position and the focus.
import React from "react";
import { createRoot, Root } from "react-dom/client";
import { act } from "react-dom/test-utils";
import { MemoryRouter, Route } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { BuildCard, ManyAnswer } from "./engineClient";

vi.mock("./engineClient", async (orig) => {
  const real = await orig<typeof import("./engineClient")>();
  const review = { format: "krusgraph-review", version: 1, plan_id: "p1", source: { schema: "sap" }, items: [] as unknown[] };
  const card = (o: { kind: string; name: string }) => ({ output: o.kind, label: o.kind, type: "X", name: o.name, dry_run: true,
    would: "create", updates_in_place: true, permissions: { needs: [], missing: null, execute: "" }, answer: { dry_run: true, summary: {} } } as unknown as BuildCard);
  return {
    ...real,
    access: vi.fn(async () => null),
    schemas: vi.fn(async () => ({ schemas: [{ schema: "sap", tables: 18 }], preselect: "sap", note: "" })),
    review: vi.fn(async () => ({ review, summary: "", attention: [] as string[], note: "",
      counts: { keys: 0, relationships: 0, review: {}, open_questions: 0 } })),
    buildMany: vi.fn(async (_wc: unknown, _s: unknown, outputs: { kind: string; name: string }[]) => ({ dry_run: true,
      outputs: outputs.map(card), order: outputs.map((o) => o.kind), refused: 0, to_decide: 0, left_out_by_review: [],
      note: "Nothing was created or changed in Fabric.", row_check: { checked: 0 } } as unknown as ManyAnswer)),
    finish: vi.fn(async () => ({ outputs: [] as unknown[], flow: null as unknown })),
    itemOperations: vi.fn(async () => ({ operations: [] as unknown[] })),
  };
});

import { ModelItemEditor } from "./ModelItemEditor";
import { EditorErrorBoundary } from "./EditorErrorBoundary";
import { OutputsView } from "./ModelItemViews";
import { encodeJson, OutputChoice } from "./ModelItemDefinition";
import { choicesFor, KINDS } from "./buildWords";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const WS = "11111111-1111-1111-1111-111111111111";
const LH = "22222222-2222-2222-2222-222222222222";
const ITEM = "33333333-3333-3333-3333-333333333333";
const part = (path: string, v: unknown) => ({ path, payload: encodeJson(v), payloadType: "InlineBase64" });

/** A new item reviewed on demo_lh: outputs.json has no choices yet, so the suggested set is ticked (U1). */
function client() {
  return {
    itemCrud: {
      getItem: vi.fn(async () => ({ item: { id: ITEM, workspaceId: WS, displayName: "Model 1", type: "Org.Krusgraph.Model" } })),
      getItemDefinition: vi.fn(async () => ({ definition: { parts: [
        part("item.json", { version: 1, format: "krusgraph-model", view: "review" }),
        part("source.json", { version: 1, platform: "fabric", workspaceId: WS, itemId: LH, itemType: "Lakehouse", displayName: "demo_lh", schema: "sap" }),
        part("outputs.json", { version: 1, outputs: [], created: [] }),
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
const scrolls: string[] = [];
beforeEach(() => {
  host = document.createElement("div");
  document.body.appendChild(host);
  root = createRoot(host);
  vi.clearAllMocks();
  scrolls.length = 0;
  // nothing may scroll the page or the drawer on a tick
  Element.prototype.scrollIntoView = function () { scrolls.push("scrollIntoView"); };
  Element.prototype.scrollTo = function () { scrolls.push("scrollTo"); } as typeof Element.prototype.scrollTo;
  window.scrollTo = (() => { scrolls.push("window.scrollTo"); }) as typeof window.scrollTo;
  // jsdom has no ResizeObserver; Fluent's fields under Change (e.g. the pipeline's schedule) ask for one
  (window as { ResizeObserver?: unknown }).ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} };
});
afterEach(() => {
  act(() => root.unmount());
  host.remove();
});

async function flush() {
  for (let i = 0; i < 8; i++) await act(async () => { await new Promise((r) => setTimeout(r, 0)); });
}
// the drawer is a portal on document.body
function button(text: RegExp): HTMLButtonElement {
  const b = Array.from(document.querySelectorAll("button")).find((x) => text.test((x.textContent ?? "").trim()));
  if (!b) throw new Error(`no button ${text} in: ${document.body.textContent}`);
  return b as HTMLButtonElement;
}
const drawer = () => document.querySelector(".kg-change-drawer") as HTMLElement | null;
const drawerBody = () => drawer()?.querySelector(".fui-DrawerBody") as HTMLElement;
const fold = () => document.querySelector(".kg-more-outputs") as HTMLDetailsElement;
const box = (label: string) => document.querySelector(`section.krusgraph-output[aria-label="${label}"] input[type="checkbox"]`) as HTMLInputElement;

async function toChangeDrawer() {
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
  await act(async () => { button(/^Next: Dry run$/).click(); });
  await flush();
  await act(async () => { button(/^Change$/).click(); });
  await flush();
  expect(drawer()).not.toBeNull();
  return wc;
}

/** What must not change when a box is ticked or unticked: the view, the fold, the drawer's body and its scroll, the box
 * itself (not mounted again) and the focus on it. */
function where(label: string) {
  return {
    drawerOpen: !!drawer(),
    dryRun: button(/^Change$/).getAttribute("aria-expanded"),
    foldOpen: fold().open,
    body: drawerBody(),
    scroll: drawerBody().scrollTop,
    box: box(label),
    focused: document.activeElement === box(label),
  };
}

async function flip(label: string) {
  const b = box(label);
  await act(async () => { b.focus(); });
  // a person keeps a place in the drawer: its body scrolled down (jsdom keeps no layout, so the value is the element's own)
  Object.defineProperty(drawerBody(), "scrollTop", { value: 240, writable: true, configurable: true });
  const before = where(label);
  expect(before.focused).toBe(true);
  for (let i = 0; i < 2; i++) {
    await act(async () => { box(label).click(); });
    await flush();
    expect(where(label)).toEqual(before);
    expect(scrolls).toEqual([]);
  }
}

describe("AG2: ticking and unticking an output in the Change drawer", () => {
  it("the data agent: untick and tick again keep the drawer, the closed fold, the scroll and the focus", async () => {
    await toChangeDrawer();
    expect(fold().open).toBe(false);
    expect(fold().querySelector("summary")?.textContent).toBe("More outputs (5 ticked)");
    const agent = box("Data agent");
    expect(agent.checked).toBe(true);
    await act(async () => { agent.focus(); });
    Object.defineProperty(drawerBody(), "scrollTop", { value: 240, writable: true, configurable: true });
    const body = drawerBody();

    await act(async () => { agent.click(); });   // the set is no longer the suggested set
    await flush();
    expect(box("Data agent")).toBe(agent);
    expect(agent.checked).toBe(false);
    expect(fold().open).toBe(false);            // was: open, with six more cards (the "advanced" view)
    expect(drawer()).not.toBeNull();
    expect(drawerBody()).toBe(body);
    expect(drawerBody().scrollTop).toBe(240);
    expect(document.activeElement).toBe(agent);

    await act(async () => { agent.click(); });   // back to the suggested set
    await flush();
    expect(agent.checked).toBe(true);
    expect(fold().open).toBe(false);
    expect(drawerBody()).toBe(body);
    expect(drawerBody().scrollTop).toBe(240);
    expect(document.activeElement).toBe(agent);
    expect(fold().querySelector("summary")?.textContent).toBe("More outputs (5 ticked)");
    expect(scrolls).toEqual([]);
  });

  it("each of the three main outputs keeps the view with the fold closed", async () => {
    await toChangeDrawer();
    for (const label of ["Pipeline", "Semantic model", "Data agent"]) await flip(label);
    expect(fold().open).toBe(false);
  });

  it("with the fold opened by the person, every output under it keeps the view, and the fold stays open", async () => {
    await toChangeDrawer();
    await act(async () => { (fold().querySelector("summary") as HTMLElement).click(); });
    await flush();
    expect(fold().open).toBe(true);
    const under = KINDS.filter((k) => !["pipeline", "semantic_model", "data_agent"].includes(k.kind)).map((k) => k.label);
    expect(under.length).toBe(6);
    for (const label of [...under, "Pipeline", "Semantic model", "Data agent"]) await flip(label);
    expect(fold().open).toBe(true);
  });

  it("a fold the person opened is not closed by a return to the suggested set", async () => {
    await toChangeDrawer();
    await act(async () => { (fold().querySelector("summary") as HTMLElement).click(); });
    await flush();
    await act(async () => { box("Data agent").click(); });
    await flush();
    await act(async () => { box("Data agent").click(); });   // was: React removed `open` here, the fold closed
    await flush();
    expect(fold().open).toBe(true);
  });
});

// ------------------------------------------------------------------ the page (no dry run yet) --------------------------

function Page(props: { start: OutputChoice[]; outside?: (set: (c: OutputChoice[]) => void) => void }) {
  const [choices, setChoices] = React.useState(props.start);
  props.outside?.(setChoices);
  return (
    <OutputsView choices={choices} onChange={setChoices} created={[]} product={{ on: false, name: "" }} onProduct={() => undefined}
      onOpen={() => undefined} onPreview={() => undefined} />
  );
}
const suggested = () => choicesFor([], "demo_lh");
const tick = (cs: OutputChoice[], kind: string, on: boolean) => cs.map((c) => (c.type === kind ? { ...c, enabled: on } : c));

describe("AG2: the same on the page Choose what to build, and SM3's fold kept", () => {
  it("unticking and ticking the data agent keeps the fold closed and the focus on the box", async () => {
    await act(async () => { root.render(<Page start={suggested()} />); });
    const agent = box("Data agent");
    await act(async () => { agent.focus(); });
    for (const on of [false, true]) {
      await act(async () => { agent.click(); });
      expect(agent.checked).toBe(on);
      expect(box("Data agent")).toBe(agent);
      expect(document.activeElement).toBe(agent);
      expect(fold().open).toBe(false);
    }
  });

  it("the fold still opens when the view opens with an output under it ticked outside the suggested set", async () => {
    const own = tick(tick(suggested(), "data_agent", false), "graphql", true);
    await act(async () => { root.render(<Page start={own} />); });
    expect(fold().open).toBe(true);
    await act(async () => { root.render(<Page start={suggested()} />); });   // same mount: the person's fold stays
    expect(fold().open).toBe(true);
  });

  it("an output under the fold ticked from outside (a next step) opens it; the suggested set alone does not", async () => {
    let set: (c: OutputChoice[]) => void = () => undefined;
    const start = ["data_agent", "report", "graphql", "ontology"].reduce((cs, k) => tick(cs, k, false), suggested());
    await act(async () => { root.render(<Page start={start} outside={(s) => { set = s; }} />); });
    expect(fold().open).toBe(false);
    await act(async () => { set(tick(start, "rayfin_app", true)); });
    expect(fold().open).toBe(true);
  });
});
