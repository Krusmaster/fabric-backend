// @vitest-environment jsdom
// U1 (backlog U-01, docs/WORKLOAD-UX-DESIGN.md 4.4): the dry run as summary cards. The words of each card (its state and
// one sentence), when a card opens by itself, the summary card's lines, the Create button's count, and the rendered
// dry run: every output a card with Show details folded, a card that needs you open, Change on the summary card.
// Synthetic shop data only (fabric_backend/seed.py: 7 tables, demo_lh).
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { BuildCard, ManyAnswer } from "./engineClient";
import { KINDS } from "./buildWords";
import { SUGGESTED_SET } from "./stepWords";
import {
  createButtonWords, dryRunState, isSuggestedSet, itemsToCreate, needsYou, outputSentence, summarySet, summaryTitle,
} from "./outputSummary";
import { PreviewView } from "./ModelItemViews";

function card(output: string, over: Partial<BuildCard> = {}): BuildCard {
  return {
    output, label: KINDS.find((k) => k.kind === output)?.label ?? output, type: "x", name: `demo_lh_${output}`, dry_run: true,
    would: "create", updates_in_place: true, permissions: { needs: ["Item.ReadWrite.All"], missing: null, execute: "" }, answer: { dry_run: true },
    ...over,
  } as BuildCard;
}

const SHOP: Record<string, Partial<BuildCard>> = {
  silver_notebook: { answer: { steps: [1, 2, 3, 4, 5, 6, 7] } },
  gold_views: { answer: { views: ["v_orders", "v_order_items"] } },
  pipeline: { answer: { steps: ["Run demo_lh_silver", "Run demo_lh_gold", "Check"] }, jobs: { run_once: true, schedule: null, permission: { granted: true, scope: "Item.Execute.All", or: "Item.ReadWrite.All" }, words: [] } as never },
  semantic_model: { answer: { summary: { tables: 7, relationships_active: 7, measures: [1, 2, 3] } } },
  report: { answer: { report: { visuals: [{ type: "card" }, { type: "tableEx" }, { type: "textbox" }], bound_to: { semantic_model: "demo_lh_model" } } } },
  graphql: { answer: { summary: "7 types, 7 relationships" } },
  ontology: { answer: { summary: { entity_types: 6, relationship_types: 7 } } },
  data_agent: { answer: { agent: { tables_to_select: [1, 2, 3, 4, 5, 6, 7], fewshots: [1, 2, 3] } }, agent: { publish: false } as never },
};

function answer(kinds: readonly string[], over: Partial<ManyAnswer> = {}): ManyAnswer {
  return {
    dry_run: true, outputs: kinds.map((k) => card(k, SHOP[k] ?? {})), order: [...kinds], refused: 0, to_decide: 0, left_out_by_review: [],
    note: "Nothing was created or changed in Fabric.", row_check: { checked: 0 }, product: { name: "shop", items: [], domains: [], owner: null },
    ...over,
  } as unknown as ManyAnswer;
}

describe("U1: each output's state in a word", () => {
  it("says Would be created, Would be updated, Create will ask and Refused", () => {
    expect(dryRunState(card("graphql"))).toBe("create");
    expect(dryRunState(card("graphql", { would: "update" }))).toBe("update");
    expect(dryRunState(card("graphql", { decision: { action: "choose", words: "" } }))).toBe("ask");
    expect(dryRunState(card("graphql", { confirm_update: "c1" }))).toBe("ask");
    expect(dryRunState(card("graphql", { refusal: { error: "taken", kind: "already_exists" } as never }))).toBe("refused");
    expect(dryRunState(card("graphql", { answer: { error: "no access", kind: "no_access" } }))).toBe("refused");
    expect(dryRunState(card("graphql", { already_built: true }))).toBe("skip");
  });

  it("opens a card by itself only when it needs you", () => {
    expect(needsYou(card("graphql"))).toBe(false);
    expect(needsYou(card("graphql", { would: "update" }))).toBe(false);
    expect(needsYou(card("graphql", { refusal: { error: "taken", kind: "already_exists" } as never }))).toBe(true);
    expect(needsYou(card("graphql", { decision: { action: "choose", words: "" } }))).toBe(true);
    expect(needsYou(card("pipeline", { permissions: { needs: [], missing: ["DataPipeline.ReadWrite.All"], execute: "" } }))).toBe(true);
    expect(needsYou(card("pipeline", { consent: { error: "no scope", kind: "consent" } as never }))).toBe(true);
  });
});

describe("U1: one sentence per output, from the dry run's own counts", () => {
  it("counts what the engine counted, in one sentence each", () => {
    const said = Object.fromEntries(SUGGESTED_SET.map((k) => [k, outputSentence(card(k, SHOP[k]))]));
    expect(said.silver_notebook).toBe("A notebook that writes a clean copy of 7 tables: one row per key, every link checked.");
    expect(said.gold_views).toBe("A notebook that creates 2 wide views over the silver tables.");
    expect(said.pipeline).toBe("A pipeline that runs silver, then gold, then a check; Create runs it once.");
    expect(said.semantic_model).toBe("A Direct Lake semantic model with 7 tables, 7 relationships and 3 measures.");
    expect(said.report).toBe("A one-page report with 2 visuals on demo_lh_model.");
    expect(said.ontology).toBe("A Fabric IQ ontology (preview) with 6 entity types and 7 relationship types.");
    expect(said.data_agent).toBe("A data agent over 7 tables with 3 example questions, left unpublished as a draft.");
    for (const s of Object.values(said)) {
      expect(s).toMatch(/^[A-Z].*\.$/);
      expect(s.split(/\. /).length).toBe(1);                     // one sentence
    }
  });

  it("falls back to what the output is when the dry run has no counts or was refused", () => {
    expect(outputSentence(card("ontology", { answer: { error: "no access" } }))).toBe(KINDS.find((k) => k.kind === "ontology")!.what);
    expect(outputSentence(card("silver_notebook", { answer: {} }))).toBe(KINDS.find((k) => k.kind === "silver_notebook")!.what);
    expect(outputSentence(card("pipeline", { jobs: { run_once: false, schedule: null } as never })))
      .toBe("A pipeline that runs silver, then gold, then a check; not run or scheduled.");
  });
});

describe("U1: the summary card and the Create button", () => {
  it("says how many outputs, the data product, the suggested set and what is left out", () => {
    const a = answer(SUGGESTED_SET);
    expect(summaryTitle(a)).toBe("8 outputs · data product shop");
    expect(summarySet(a)).toBe("The suggested set. Left out: App (Rayfin, preview).");
    const mine = answer(["semantic_model", "report"], { product: undefined });
    expect(summaryTitle(mine)).toBe("2 outputs");
    expect(summarySet(mine)).toMatch(/^Your choice\. Left out: Silver notebook, Gold views, Pipeline, API for GraphQL, Ontology, Data agent, App/);
    expect(isSuggestedSet([...SUGGESTED_SET].reverse())).toBe(true);
    expect(isSuggestedSet([...SUGGESTED_SET, "rayfin_app"])).toBe(false);
  });

  it("counts the items Create would write: Create 8 items; one already built is skipped", () => {
    const a = answer(SUGGESTED_SET);
    expect(itemsToCreate(a)).toBe(8);
    expect(createButtonWords("Create", a)).toBe("Create 8 items");
    expect(createButtonWords("Create and update", answer(["graphql"]))).toBe("Create and update 1 item");
    const skip = { ...a, outputs: a.outputs.map((c) => (c.output === "report" ? { ...c, already_built: true } : c)) };
    expect(createButtonWords("Create", skip)).toBe("Create 7 items");
    expect(createButtonWords("Create", answer([]))).toBe("Create");
  });
});

describe("U1: the dry run, rendered", () => {
  const html = (a: ManyAnswer, change = true) => renderToStaticMarkup(
    <PreviewView answer={a} onNext={() => undefined} mascotsOn={false} onChange={change ? () => undefined : undefined} />);
  const doc = (h: string) => new DOMParser().parseFromString(h, "text/html");

  it("shows one summary card with Change, and each output as a summary card with its details folded", () => {
    const d = doc(html(answer(SUGGESTED_SET)));
    const summary = d.querySelector("[aria-label='What Create would make']")!;
    expect(summary.textContent).toContain("8 outputs · data product shop");
    expect(summary.textContent).toContain("The suggested set. Left out: App (Rayfin, preview).");
    expect(Array.from(summary.querySelectorAll("button")).map((b) => b.textContent)).toEqual(["Change"]);
    const cards = Array.from(d.querySelectorAll("section.kg-summary-card"));
    expect(cards.map((c) => c.getAttribute("data-output"))).toEqual([...SUGGESTED_SET]);
    for (const c of cards) {
      expect(c.querySelector("[data-u1='state']")?.textContent).toBe("Would be created");
      expect(c.querySelector("[data-u1='name']")?.textContent).toBe(`demo_lh_${c.getAttribute("data-output")}`);
      expect(c.querySelector("[data-u1='sentence']")?.textContent).toMatch(/\.$/);
      const details = c.querySelector("details.kg-card-details")!;
      expect(details.hasAttribute("open")).toBe(false);
      expect(details.querySelector("summary")?.textContent).toBe("Show details");
      expect(details.textContent).toContain("Permissions");           // today's full card, one Show away
    }
    // UX1: the dry run's button moves to the Create step; "Create 8 items" is the Create step's, after it says what it writes
    const create = Array.from(d.querySelectorAll("button")).filter((b) => /Create/.test(b.textContent ?? ""));
    expect(create.map((b) => b.textContent)).toEqual(["Next: Create"]);
  });

  it("opens a card that needs you, with its problem above Show details", () => {
    const a = answer(["semantic_model", "graphql"]);
    a.outputs[1] = card("graphql", { refusal: { error: "An item named demo_lh_graphql was built from another plan.", kind: "already_exists" } as never });
    const d = doc(html(a));
    const [model, api] = Array.from(d.querySelectorAll("section.kg-summary-card"));
    expect(model.querySelector("details")!.hasAttribute("open")).toBe(false);
    expect(api.querySelector("details")!.hasAttribute("open")).toBe(true);
    expect(api.querySelector("[data-u1='state']")?.textContent).toBe("Refused");
    const problem = api.querySelector(".fui-MessageBar")!;
    expect(problem.textContent).toContain("built from another plan");
    expect(problem.closest("details")).toBeNull();
  });

  it("puts the data product's list and what the review left out behind Show", () => {
    const a = answer(["graphql"], {
      product: { name: "shop", items: [{ type: "GraphQLApi", name: "demo_lh_graphql", would: "create", output: "graphql" }], domains: [], owner: null } as never,
      left_out_by_review: [{ id: "r1", what: "audit_log", because: "no key" }] as never,
    });
    const d = doc(html(a, false));
    expect(d.querySelector("details.kg-dry-product > summary")?.textContent).toBe("Show the data product shop");
    expect(d.querySelector("details.kg-left-out > summary")?.textContent).toBe("Left out by your review (1)");
    expect(d.querySelector("[data-u1='change']")).toBeNull();      // no Change without the drawer
  });
});
