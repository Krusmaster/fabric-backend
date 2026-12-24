// @vitest-environment jsdom
// MLD (docs/SMOOTH/MULTI-SOURCE-WORKLOAD.md, round MLD): the links between the schemas of one plan on Check and Decide.
// Check shows one line (at most 25 words) and the engine's wording; Decide shows MLC's card per link with both schemas,
// the rule and the counts: Accept the link only where the engine's offer is "accept" (95 % or more found and a unique
// key), Leave it out everywhere. A tap is kept in the review file and reloads; Accept on a finding changes nothing. The
// dry run says which accepted links Create builds.
import React from "react";
import { createRoot, Root } from "react-dom/client";
import { act } from "react-dom/test-utils";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { CrossLinksLine, LinkCards, LinkCheckLine, MatchCards } from "./MatchesView";
import { LINK_WORDING, LinkItem, decideLink, linkAcceptedLine, linkCheckLine, linksOf } from "./linkWords";
import { ReviewFile, emptyDefinition, fromParts, toParts } from "./ModelItemDefinition";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

function link(id: string, offer: LinkItem["offer"], from: string, to: string, line: string): LinkItem {
  const [fs, ft, fc] = from.split(".");
  const [ts, tt, tc] = to.split(".");
  return { id, type: "link", rule: offer === "accept" ? "X3" : "X2", rule_name: offer === "accept" ? "verified" : "name and key",
    class: "key", shape: "R1", from: { schema: fs, system: fs, table: `${fs}.${ft}`, column: fc },
    to: { schema: ts, system: ts, table: `${ts}.${tt}`, column: tc }, why: "test", offer, line,
    evidence: ["counted"], warnings: [], review: "proposed", reason: "" };
}

const HOLDS = "xlink:sales.orders.customer_id>crm.customers";
const LOW = "xlink:sales.orders.customer_id>legacy.customers";
const DUP = "xlink:sales.returns.supplier_id>ops.suppliers";

function review(): ReviewFile {
  return { format: "krusgraph-review", version: 1, plan_id: "plan-1", source: { schema: "sales+crm+legacy+ops" }, items: [],
    cross_links: [
      link(HOLDS, "accept", "sales.orders.customer_id", "crm.customers.customer_id",
        "60 of 60 sales.orders values found in crm.customers (100 %), unique key. Accept is offered."),
      link(LOW, "finding", "sales.orders.customer_id", "legacy.customers.customer_id",
        "0 of 10 sales.orders values found in legacy.customers (0 %), unique key. A finding, not a link."),
      link(DUP, "finding", "sales.returns.supplier_id", "ops.suppliers.supplier_id",
        "3 of 3 sales.returns values found in ops.suppliers (100 %), key not unique. A finding, not a link.")] };
}

describe("MLD: the words", () => {
  it("Check says it in one line within 25 words, schemas in the plan's order, with the engine's wording", () => {
    const line = linkCheckLine(review())!;
    expect(line).toBe("Between sales, crm, legacy and ops: 1 link to accept, 2 findings.");
    expect(line.split(" ").length).toBeLessThanOrEqual(25);
    expect(LINK_WORDING).toContain("you decide");
    expect(renderToStaticMarkup(<LinkCheckLine review={review()} />)).toContain(line);
    expect(renderToStaticMarkup(<LinkCheckLine review={{ ...review(), cross_links: [] }} />)).toBe("");
  });

  it("Accept changes only a link that holds; Leave it out and Undo work on every link", () => {
    const r = review();
    expect(decideLink(r, LOW, "accepted")).toEqual(r);
    expect(decideLink(r, DUP, "accepted")).toEqual(r);
    expect(linkAcceptedLine(r)).toBe("No link between schemas is accepted: none is built.");
    const a = decideLink(r, HOLDS, "accepted");
    expect(linksOf(a).find((m) => m.id === HOLDS)!.review).toBe("accepted");
    expect(linkAcceptedLine(a)).toBe("1 accepted link between schemas: Create builds it in the model, the ontology, the views and GraphQL.");
    const k = decideLink(a, LOW, "rejected");
    expect(linksOf(k).find((m) => m.id === LOW)!.review).toBe("rejected");
    expect(linksOf(decideLink(k, HOLDS, "proposed")).find((m) => m.id === HOLDS)!.review).toBe("proposed");
  });

  it("the decision is saved with the review and read back; MLC's matches are not touched", () => {
    const d = { ...emptyDefinition(), review: decideLink(review(), HOLDS, "accepted") };
    const back = fromParts(toParts(d));
    expect(linksOf(back.review).find((m) => m.id === HOLDS)!.review).toBe("accepted");
    expect((back.review as { matches?: unknown }).matches).toBeUndefined();
    expect(renderToStaticMarkup(<MatchCards review={back.review!} onDecide={() => undefined} />)).toBe("");
  });
});

describe("MLD: Decide's cards and the dry run", () => {
  let el: HTMLDivElement;
  let root: Root;
  beforeEach(() => {
    (window as { ResizeObserver?: unknown }).ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} };
    el = document.createElement("div"); document.body.appendChild(el); root = createRoot(el);
  });
  afterEach(() => { act(() => root.unmount()); el.remove(); });

  it("shows both schemas and the rule, offers Accept the link only where it holds, Leave it out on every card", () => {
    let r = review();
    const render = () => act(() => root.render(<LinkCards review={r} onDecide={(id, s) => { r = decideLink(r, id, s); render(); }} />));
    render();
    const card = (id: string) => el.querySelector(`[data-mld-link="${id}"]`)!;
    const buttons = (id: string) => Array.from(card(id).querySelectorAll("button")).map((b) => b.textContent);
    expect(card(HOLDS).textContent).toContain("sales.orders → crm.customers (X3)");
    expect(card(HOLDS).textContent).toContain("60 of 60 sales.orders values found in crm.customers (100 %)");
    expect(card(DUP).textContent).toContain("key not unique");
    expect(buttons(HOLDS)).toEqual(["Accept the link", "Leave it out"]);
    expect(buttons(LOW)).toEqual(["Leave it out"]);
    expect(buttons(DUP)).toEqual(["Leave it out"]);
    const accept = Array.from(card(HOLDS).querySelectorAll("button")).find((b) => b.textContent === "Accept the link")!;
    act(() => accept.click());
    expect(linksOf(r).find((m) => m.id === HOLDS)!.review).toBe("accepted");
    expect(el.textContent).toContain("1 accepted link between schemas");
    expect(buttons(HOLDS)).toContain("Undo");
  });

  it("MLE: a weaker-name link (X4) is shown with its rule; Accept only where it holds", () => {
    const weak: LinkItem = { ...link("xlink:sales.invoices.kund_nr>crm.customers", "accept", "sales.invoices.kund_nr",
      "crm.customers.customer_id", "10 of 10 distinct sales.invoices.kund_nr values found in crm.customers (100 %), unique key. Accept is offered."),
      rule: "X4", rule_name: "weaker name, counted", shape: "R4" };
    const few: LinkItem = { ...link("xlink:sales.tickets.ticket_status_id>ops.status", "finding", "sales.tickets.ticket_status_id",
      "ops.status.status_id", "4 of 4 distinct sales.tickets.ticket_status_id values found in ops.status (100 %), unique key. A finding, not a link."),
      rule: "X4", rule_name: "weaker name, counted", shape: "R4" };
    let r: ReviewFile = { ...review(), cross_links: [weak, few] };
    const render = () => act(() => root.render(<LinkCards review={r} onDecide={(id, s) => { r = decideLink(r, id, s); render(); }} />));
    render();
    const card = (id: string) => el.querySelector(`[data-mld-link="${id}"]`)!;
    expect(card(weak.id).textContent).toContain("sales.invoices → crm.customers (X4)");
    expect(Array.from(card(weak.id).querySelectorAll("button")).map((b) => b.textContent)).toEqual(["Accept the link", "Leave it out"]);
    expect(Array.from(card(few.id).querySelectorAll("button")).map((b) => b.textContent)).toEqual(["Leave it out"]);
    expect(decideLink(r, few.id, "accepted")).toEqual(r);
    expect(LINK_WORDING).toContain("A weaker name also needs 10 or more values.");
  });

  it("the dry run names the accepted links Create builds", () => {
    const html = renderToStaticMarkup(<CrossLinksLine links={{ built: [HOLDS], links: ["sales_orders.customer_id -> crm_customers"],
      line: "1 accepted link between schemas built as rule X3: the semantic model's and the ontology's relationships, the views' and gold's joins, GraphQL." }} />);
    expect(html).toContain("built as rule X3");
    expect(html).toContain("sales_orders.customer_id -&gt; crm_customers");
  });
});
