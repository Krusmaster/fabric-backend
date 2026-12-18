// GOLD2 (a tester's run of 18 December 2026): 10 of 10 keys, no link, so no fact table, an empty gold schema, no data
// product suggestion and a green "Done" although the pipeline's requested run had not happened. Each is said now.
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { KINDS, cardFacts, noFactOf } from "./buildWords";
import { banner, cardState, lastCreateOf, nextSteps, reasonOf } from "./createWords";
import { defaultsLine } from "./ed1Words";
import { BuildCard, NoFact, OutputKind, SuggestedProducts } from "./engineClient";
import { questions } from "./modelWords";
import { emptySuggestions, panelLine } from "./productSuggestions";
import { NoFactNote } from "./ModelItemViews";
import { ReviewFile } from "./ModelItemDefinition";

const WS = "11111111-1111-1111-1111-111111111111";
const AT = "2026-12-18T10:00:00Z";

function card(kind: OutputKind, extra: Partial<BuildCard> = {}): BuildCard {
  return {
    output: kind, label: KINDS.find((k) => k.kind === kind)!.label, type: "", name: `lh_${kind}`, dry_run: false, would: "create",
    updates_in_place: true, permissions: { needs: [], missing: null, execute: "" }, status: "done", answer: {},
    created: [{ type: "X", id: `id-${kind}`, name: `lh_${kind}`, workspace: WS, output: kind }], ...extra,
  };
}

const PERMISSION = { granted: true, scope: "DataPipeline.Execute.All", or: "Item.Execute.All" };
const jobs = (extra: Record<string, unknown>) => ({ run_once: true, schedule: null, permission: PERMISSION, words: [], ...extra }) as never;

const NO_FACT: NoFact = {
  kind: "no_fact",
  words: "No links between these tables were found, so no table is a fact table: gold holds no fact view, and there are no data product suggestions. Gold holds 3 entity or dimension view(s) instead, one per table with a key, each table's own columns with nothing joined.",
  why: ["3 of 3 table(s) have a key, and no rule found a column in one table that points at another's key."],
  fix: ["Choose Check against the rows: it counts code and reference columns in the rows (R5, R6) and proposes the links it finds."],
  tables: 3, keyed: 3, links: 0, entity_views: ["a", "b", "c"],
};

describe("GOLD2: a requested run that did not happen is no green Done", () => {
  it("is Created, still to do, with the reason, when the permission to run was missing", () => {
    const c = card("pipeline", { jobs: jobs({ permission: { ...PERMISSION, granted: false, why: "the sign-in lacks DataPipeline.Execute.All" } }) });
    expect(cardState(c)).toBe("todo");
    expect(reasonOf(c)).toBe("Run once was asked for but did not happen: the sign-in lacks DataPipeline.Execute.All. Run it once in Fabric (Run).");
  });

  it("is still to do when Fabric gave no run id, or refused to start it", () => {
    expect(cardState(card("pipeline", { jobs: jobs({ run: { status: "Running" } }) }))).toBe("todo");
    const refused = card("pipeline", { jobs: jobs({ run: { status: "NotStarted", why: "Fabric refused to start the run (HTTP 403)" } }) });
    expect(reasonOf(refused)).toContain("did not start: Fabric refused to start the run (HTTP 403)");
    expect(cardState(card("pipeline", { already_built: true, jobs: jobs({}) }))).toBe("todo");
  });

  it("is Created when the run started (it has a run id), or Run once was off", () => {
    expect(cardState(card("pipeline", { jobs: jobs({ run: { status: "Running", run_id: "r1" } }) }))).toBe("created");
    expect(cardState(card("pipeline", { jobs: jobs({ run_once: false }) }))).toBe("created");
    expect(cardState(card("pipeline"))).toBe("created");
    expect(cardState(card("pipeline", { dry_run: true, jobs: jobs({}) }))).toBeUndefined();
  });

  it("makes the headline amber, not plain green Done, and Next says the run did not start", () => {
    const cards = [card("silver_notebook"), card("gold_views"), card("pipeline", { jobs: jobs({ run: { status: "Running" } }) })];
    const lc = lastCreateOf(cards, "demo", AT);
    const b = banner(lc);
    expect(b.tone).toBe("warning");
    expect(b.title).toBe("Created: 3 of 3 in demo; 1 still needs a step (below)");
    expect(b.title).not.toMatch(/^Done/);
    expect(b.reasons[0]).toMatch(/^Pipeline lh_pipeline: Run once was asked for, but Fabric gave no run id/);
    expect(nextSteps(lc)[0]).toBe("The run of lh_pipeline did not start: see its card for why, then run it once in Fabric (Run).");
    const ok = lastCreateOf([card("silver_notebook"), card("pipeline", { jobs: jobs({ run: { status: "Running", run_id: "r1" } }) })], "demo", AT);
    expect(banner(ok).title).toBe("Done: 2 of 2 created in demo");
  });
});

describe("GOLD2: zero facts and zero suggestions are said", () => {
  it("a gold views notebook with no view is still to do, with the plan's reason", () => {
    const empty = card("gold_views", { answer: { views: [], no_fact: { ...NO_FACT, entity_views: [], words: "No keys. Gold will hold 0 views." } } });
    expect(cardState(empty)).toBe("todo");
    expect(reasonOf(empty)).toBe("No keys. Gold will hold 0 views.");
    expect(banner(lastCreateOf([empty], "demo", AT)).tone).toBe("warning");
    expect(cardState(card("gold_views", { answer: { views: [{ name: "gold.a" }] } }))).toBe("created");
    expect(cardState(card("gold_views", { answer: {} }))).toBe("created");        // no list of views: nothing is claimed
  });

  it("the gold card counts the entity views and the dry run finds the reason", () => {
    const gold = card("gold_views", { dry_run: true, answer: { views: [{}, {}, {}], no_fact: NO_FACT } });
    expect(cardFacts(gold)).toEqual(["3 gold view(s), 3 of them entity views (no fact table found)"]);
    expect(noFactOf([card("silver_notebook"), gold])).toBe(NO_FACT);
    expect(noFactOf([card("pipeline", { answer: { no_fact: NO_FACT } })])).toBe(NO_FACT);
    expect(noFactOf([card("gold_views", { answer: { error: "x", no_fact: NO_FACT } })])).toBeUndefined();
  });

  it("the note says the words, why and what changes it, as a warning", () => {
    const html = renderToStaticMarkup(React.createElement(NoFactNote, { noFact: NO_FACT, place: "summary" }));
    expect(html).toContain("No links between these tables were found, so no table is a fact table");
    expect(html).toContain('aria-label="Why"');
    expect(html).toContain('aria-label="What changes it"');
    expect(html).toContain('data-gold2="summary"');
    expect(renderToStaticMarkup(React.createElement(NoFactNote, { place: "x" }))).toBe("");
  });

  it("an empty suggestion list gives the engine's reason, outside the fold, and a failed one says so", () => {
    const none: SuggestedProducts = { products: [], unassigned: [], checked: false, from: "f", note: "n",
      why_none: "No links between these tables were found, so there is no data product suggestion: 10 of 10 table(s) have a key, with 0 link(s) between them." };
    expect(panelLine(none)).toBe(none.why_none);
    expect(emptySuggestions(none)).toBe(none.why_none);
    expect(emptySuggestions({ ...none, why_none: undefined })).toMatch(/^No data product to suggest/);
    expect(emptySuggestions(null)).toMatch(/could not be made/);
    expect(emptySuggestions(undefined)).toBeUndefined();
    expect(emptySuggestions({ ...none, products: [{ id: "x", name: "X", tables: ["a", "b"] } as never] })).toBeUndefined();
  });
});

describe("GOLD2: a link the rows proposed is a question with its counts", () => {
  it("becomes the same choice of tables as an ambiguous column, with the counts shown", () => {
    const rv = {
      snapshot: { tables: { orders: { columns: { id: "int", cust: "int" }, key: ["id"] }, customers: { columns: { id: "int" }, key: ["id"] } } },
      open_questions: [{ about: "orders.cust", question: "Which table does orders.cust refer to: customers? Proposed from the rows, not applied: "
        + "customers (R6): every value is in customers.id (120 of 120 rows, 0.98 of the keys). Add it with confirmed, or leave it unlinked." }],
    } as unknown as ReviewFile;
    const [q] = questions(rv);
    expect(q.text).toBe("orders.cust could point to customers. Which one? Proposed from the rows, not applied: customers (R6): every value is in "
      + "customers.id (120 of 120 rows, 0.98 of the keys).");
    expect(q.choices[0].action).toEqual({ kind: "link", source: "orders", column: "cust", target: "customers", targetColumns: ["id"] });
  });
});

describe("GOLD2: the words match what Create does", () => {
  it("the pipeline says Create runs it once, and a choice with nothing ticked says it is not run", () => {
    const pipe = KINDS.find((k) => k.kind === "pipeline")!.what;
    expect(pipe).not.toContain("It is not run or scheduled");
    expect(pipe).toContain("Create runs it once unless you untick Run once");
    const choice = { type: "pipeline", name: "p", enabled: true };
    expect(defaultsLine("pipeline", choice as never)).toBe("It runs once after Create; it is not scheduled.");
    expect(defaultsLine("pipeline", { ...choice, jobs: { run_once: false, schedule: null } } as never)).toBe("It is not run or scheduled.");
  });
});
