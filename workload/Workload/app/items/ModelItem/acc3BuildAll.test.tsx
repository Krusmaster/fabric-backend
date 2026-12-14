// ACC3: Build everything that passed, the screen in the Krusgraph item (BuildAllPanel.tsx, buildAllWords.ts). The engine
// is part of the hosted service; these tests use an invented answer of its shape. The screen is there only when /access
// says build_all; the press is the editor's Create with only_passed on every step of that Create.
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { BuildAllPanel } from "./BuildAllPanel";
import {
  BUTTON, BuildAllAnswer, DEFAULT_MODE, MODES, afterPick, buildAllBody, choicesAfter, cleanBuiltWith, onlyPassedFor, pressOf, sourceAfter,
} from "./buildAllWords";
import { access, buildAll } from "./engineClient";
import { SourceDefinition, emptyDefinition, fromParts, toParts } from "./ModelItemDefinition";

const client = { auth: { acquireFrontendAccessToken: async () => ({ token: "t" }) } } as never;
const SOURCE: SourceDefinition = { version: 1, platform: "fabric", workspaceId: "ws-1", itemId: "lh-1", displayName: "alpha_lh",
  itemType: "Lakehouse", schema: "" };
const ANSWER: BuildAllAnswer = {
  button: BUTTON, mode: "lakehouse",
  source: { state: "chosen", name: "alpha_lh", id: "lh-1", why: "alpha_lh, chosen by you." },
  schema: { state: "chosen", schema: "sales", why: "sales is the one schema with tables." },
  line: "3 items. 1 thing waits for you and is not built.",
  builds: [{ output: "semantic_model", label: "Semantic model", name: "alpha_lh_model", would: "create" },
           { output: "report", label: "Report", name: "alpha_lh_report", would: "create" },
           { output: "pipeline", label: "Pipeline", name: "alpha_lh_pipeline", would: "exists" }],
  waiting_for_you: [{ id: "rel:a.b>c", kind: "relationship", what: "orders.ship_to → addresses", why: "its row check failed" }],
  waiting_title: "Waiting for you",
  accepted: { by_default: 4, by_person: 1 },
  opt_in: [{ output: "ontology", label: "Ontology", ticked: false, words: "Off unless you tick it." },
           { output: "data_agent", label: "Data agent", ticked: false, words: "Off unless you tick it." }],
  runs: { run_once: true, refresh: true, words: ["After the build, the pipeline runs once."], by_hand: [] },
  gate: null,
  precheck: [{ need: "An active capacity", state: "not verified", words: "Fabric answers at the build." }],
  review: { version: 1, items: [] } as never,
  dry_run: { outputs: [] } as never,
  create: { workspace: "ws-1", source: "lh-1", source_name: "alpha_lh", schema: "sales", only_passed: true,
            outputs: [{ kind: "pipeline", name: "alpha_lh_pipeline", jobs: { run_once: true, schedule: null } },
                      { kind: "semantic_model", name: "alpha_lh_model" }, { kind: "report", name: "alpha_lh_report" }] },
  item_type: "Lakehouse",
};

describe("ACC3: the choice of how the source is chosen", () => {
  it("offers the three choices in plain words, Choose lakehouse by default", () => {
    expect(MODES.map((m) => m.label)).toEqual(["Choose lakehouse and schemas", "Choose lakehouse", "Find the source for me"]);
    expect(DEFAULT_MODE).toBe("lakehouse");
    const html = renderToStaticMarkup(<BuildAllPanel mode={DEFAULT_MODE} optIn={[]} onMode={() => {}} onOptIn={() => {}} onPick={() => {}}
      onPress={() => {}} onStepByStep={() => {}} />);
    for (const m of MODES) expect(html).toContain(m.label);
    expect(html).toContain(BUTTON);
    expect(html).toMatch(/value="lakehouse"[^>]*checked|checked[^>]*value="lakehouse"/);
    expect(html).toContain("Nothing is written in Fabric until you press the button.");
    expect(html).not.toMatch(/<input[^>]*type="checkbox"[^>]*checked/);          // the two ticks are off
  });

  it("reads only what the mode needs, and nothing before a lakehouse is chosen", () => {
    expect(buildAllBody({ mode: "lakehouse", workspace: "ws-1", optIn: [] })).toBeNull();
    expect(buildAllBody({ mode: "pick", workspace: "ws-1", source: SOURCE, optIn: [] })).toBeNull();   // no schema ticked
    expect(buildAllBody({ mode: "auto", workspace: "ws-1", optIn: [] })).toEqual({ mode: "auto", workspace: "ws-1", review: null, opt_in: [] });
    expect(buildAllBody({ mode: "lakehouse", workspace: "ws-x", source: SOURCE, optIn: ["data_agent", "ontology"] })).toEqual(
      { mode: "lakehouse", workspace: "ws-1", source: "lh-1", source_name: "alpha_lh", review: null, opt_in: ["ontology", "data_agent"] });
    expect(buildAllBody({ mode: "pick", workspace: "ws-1", source: { ...SOURCE, schema: "a+b" }, optIn: [] })).toMatchObject({ schema: "a+b" });
  });

  it("asks at a source or schema gate with the candidates, and the button is held back", () => {
    const gated: BuildAllAnswer = { mode: "auto", source: { state: "ask", why: "2 sources in this workspace." },
      gate: { gate: "source", said: "2 sources in this workspace.", ask: "Which source should Krusgraph read?", build: null,
        candidates: [{ id: "lh-1", name: "alpha_lh", type: "Lakehouse" }, { id: "wh-1", name: "beta_wh", type: "Warehouse" }] } };
    expect(pressOf(gated)).toMatchObject({ disabled: true, label: BUTTON });
    const html = renderToStaticMarkup(<BuildAllPanel mode="auto" optIn={[]} answer={gated} onMode={() => {}} onOptIn={() => {}}
      onPick={() => {}} onPress={() => {}} onStepByStep={() => {}} />);
    expect(html).toContain("Which source should Krusgraph read?");
    expect(html).toContain("alpha_lh (Lakehouse)");
    expect(html).toContain("beta_wh (Warehouse)");
    expect(afterPick(gated.gate!, gated.gate!.candidates![1])).toEqual({ mode: "lakehouse", source: { id: "wh-1", name: "beta_wh", type: "Warehouse" } });
    expect(afterPick({ gate: "schema", said: "", build: null }, { schema: "sales", tables: 4 })).toEqual({ mode: "pick", schema: "sales" });
  });
});

describe("ACC3: the summary before the press", () => {
  const html = renderToStaticMarkup(<BuildAllPanel mode="lakehouse" optIn={[]} answer={ANSWER} onMode={() => {}} onOptIn={() => {}}
    onPick={() => {}} onPress={() => {}} onStepByStep={() => {}} />);

  it("says what is built, what waits for you and what runs after the press", () => {
    expect(html).toContain("alpha_lh_model");
    expect(html).toContain("(already built)");
    expect(html).toContain("Waiting for you");
    expect(html).toContain("orders.ship_to → addresses");
    expect(html).toContain("its row check failed");
    expect(html).toContain("After the build, the pipeline runs once.");
    expect(html).toContain("Accepted by default (passed the row check): 4. Accepted by a person: 1.");
    expect(html).toContain("not verified");
    expect(html).toContain("3 items. 1 thing waits for you and is not built.");
    expect(html).toContain("Review step by step instead");
    expect(pressOf(ANSWER)).toEqual({ label: BUTTON, disabled: false, secondary: false });
  });

  it("offers Build anyway second for little use, holds the button for a blocker", () => {
    expect(pressOf({ ...ANSWER, gate: { gate: "little_use", said: "Most tables have no key.", build: "Build anyway" } }))
      .toMatchObject({ label: "Build anyway", disabled: false, secondary: true });
    expect(pressOf({ ...ANSWER, gate: { gate: "blocker", said: "No capacity.", build: null } })).toMatchObject({ disabled: true });
    expect(pressOf({ ...ANSWER, builds: [] })).toMatchObject({ disabled: true });
    expect(pressOf(ANSWER, true)).toMatchObject({ disabled: true });
    expect(pressOf({ error: "no access" })).toMatchObject({ disabled: true, why: "no access" });
  });

  it("uses none of the words the product does not use", () => {
    const words = (html + JSON.stringify(MODES)).toLowerCase();
    for (const w of ["accelerator", "one-click", "one click", "automatic", "seamless", "instantly", "faster", "in minutes", "proven",
      "certified", "partner", "gets smarter", "self-learning"]) expect(words).not.toContain(w);
  });
});

describe("ACC3: the press", () => {
  it("builds the outputs, names and Run once the engine showed, from the source it read", () => {
    expect(choicesAfter(ANSWER)).toEqual([
      { type: "pipeline", name: "alpha_lh_pipeline", enabled: true, jobs: { run_once: true, schedule: null } },
      { type: "semantic_model", name: "alpha_lh_model", enabled: true },
      { type: "report", name: "alpha_lh_report", enabled: true },
    ]);
    expect(sourceAfter(SOURCE, ANSWER)).toEqual({ ...SOURCE, schema: "sales" });
    const two = sourceAfter(SOURCE, { ...ANSWER, create: { ...ANSWER.create!, schema: "sales+crm" } });
    expect(two).toMatchObject({ schema: "sales+crm", schemas: ["sales", "crm"] });
    expect(sourceAfter(undefined, { ...ANSWER, item_type: "Warehouse" })).toEqual({ version: 1, platform: "fabric", workspaceId: "ws-1",
      itemId: "lh-1", displayName: "alpha_lh", itemType: "Warehouse", schema: "sales" });   // auto: the source the engine found
  });

  it("sends only_passed on every step of that Create and of no other", () => {
    const bw = { by: "build_all" as const, mode: "lakehouse" as const, at: "2026-12-14T10:00:00Z", run: "run-1" };
    expect(onlyPassedFor(bw, "run-1")).toBe(true);
    expect(onlyPassedFor(bw, "run-2")).toBe(false);
    expect(onlyPassedFor(undefined, "run-1")).toBe(false);
    expect(cleanBuiltWith({ ...bw, extra: 1 })).toEqual(bw);
    expect(cleanBuiltWith({ ...bw, by: "someone" })).toBeUndefined();
  });

  it("keeps item.json byte for byte for an item never built this way, and the record when it was", () => {
    const d = emptyDefinition();
    const parts = toParts(d);
    expect(JSON.stringify(fromParts(parts).item)).not.toContain("built_with");
    const withIt = { ...d, item: { ...d.item, built_with: { by: "build_all" as const, mode: "auto" as const, at: "t", run: "r" } } };
    expect(fromParts(toParts(withIt)).item.built_with).toEqual({ by: "build_all", mode: "auto", at: "t", run: "r" });
  });
});

describe("ACC3: the engine's signal and route", () => {
  it("reads build_all from /access and posts the screen's request to /build-all", async () => {
    process.env.KRUSGRAPH_ENGINE_SCOPE = "api://x/user_impersonation";
    const seen: string[] = [];
    const fake = async (u: string, init: RequestInit) => {
      seen.push(`${u} ${init.body}`);
      return new Response(JSON.stringify(u.endsWith("/access") ? { state: "off", words: "", build_all: true } : { button: BUTTON }), { status: 200 });
    };
    expect((await access(client, fake))?.build_all).toBe(true);
    expect(await buildAll(client, { mode: "auto", workspace: "ws-1" }, fake)).toEqual({ button: BUTTON });
    expect(seen[1]).toMatch(/\/workload\/v1\/build-all \{"mode":"auto","workspace":"ws-1"\}/);
    const off = async () => new Response(JSON.stringify({ state: "off", words: "" }), { status: 200 });
    expect((await access(client, off))?.build_all).toBeUndefined();
    delete process.env.KRUSGRAPH_ENGINE_SCOPE;
  });
});
