// @vitest-environment jsdom
// DEC1: the links between two systems' documents (document_links.py, rounds DL1, DL2, XL2) on Check and Decide. The
// fixture is what the engine writes into the review file (workload/scripts/build_dlink_fixture.py, on synthetic rows;
// tests/test_dec1_document_link_card.py keeps it current). Decide shows MLC's card per link: the rule, the two documents,
// the engine's line, the bridge Accept builds or why Accept is not offered, and the lines per company (by rank, counts
// only). Accept the link only where the engine's offer is "accept"; Leave it out everywhere. The dry run names the bridges.
import React from "react";
import { createRoot, Root } from "react-dom/client";
import { act } from "react-dom/test-utils";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { DocumentLinkCards, DocumentLinkCheckLine, DocumentLinksLine, LinkCards, MatchCards } from "./MatchesView";
import { DOCUMENT_LINK_WORDING, DocumentLinkItem, decideDocumentLink, documentLinkAcceptedLine, documentLinkCheckLine,
  documentLinksOf } from "./documentLinkWords";
import { ReviewFile, emptyDefinition, fromParts, toParts } from "./ModelItemDefinition";
import fixture from "./dec1DocumentLinks.fixture.json";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const HOLDS = "dlink:sfdc.Order.OrderReferenceNumber>m3.OOHEAD.ORNO";
const FEW = "dlink:sfdc.Opportunity.M3_Order_No__c>m3.OOHEAD.ORNO";
const CUOR = "dlink:m3.OOHEAD.CUOR>sfdc.Order.OrderNumber";
const BELOW = "dlink:below";
const SMALL = "dlink:few";

function review(links: DocumentLinkItem[] = fixture.demo as DocumentLinkItem[]): ReviewFile {
  return { format: "krusgraph-review", version: 1, plan_id: "plan-1", source: { schema: "sfdc+m3+ebs" }, items: [],
    document_links: JSON.parse(JSON.stringify(links)) };
}

/** The XL2 cards, given ids of their own so they sit beside the demo's in one review. */
const below = { ...(fixture.below as DocumentLinkItem), id: BELOW };
const small = { ...(fixture.few as DocumentLinkItem), id: SMALL };

describe("DEC1: the words", () => {
  it("Check says the engine's summary line and wording; nothing without document links", () => {
    expect(documentLinkCheckLine(review())).toBe(fixture.summary_line);
    expect(DOCUMENT_LINK_WORDING).toBe(fixture.wording);
    const html = renderToStaticMarkup(<DocumentLinkCheckLine review={review()} />);
    expect(html).toContain("Between documents: 1 link to accept, 5 findings.");
    expect(renderToStaticMarkup(<DocumentLinkCheckLine review={review([])} />)).toBe("");
  });

  it("Accept changes only a link the engine offers; Leave it out and Undo work on every link", () => {
    const r = review([...(fixture.demo as DocumentLinkItem[]), below]);
    expect(decideDocumentLink(r, FEW, "accepted")).toEqual(r);
    expect(decideDocumentLink(r, BELOW, "accepted")).toEqual(r);
    expect(documentLinkAcceptedLine(r)).toBe("No document link is accepted: no bridge is built (1 can be accepted in Decide).");
    const a = decideDocumentLink(r, HOLDS, "accepted");
    expect(documentLinksOf(a).find((m) => m.id === HOLDS)!.review).toBe("accepted");
    expect(documentLinkAcceptedLine(a)).toBe("1 accepted document link: Create builds 1 bridge table in gold (link_sfdc_order_m3_order): "
      + "one row per pair, no amount; measures stay on their own fact.");
    const k = decideDocumentLink(a, BELOW, "rejected");
    expect(documentLinksOf(k).find((m) => m.id === BELOW)!.review).toBe("rejected");
    expect(documentLinksOf(decideDocumentLink(k, HOLDS, "proposed")).find((m) => m.id === HOLDS)!.review).toBe("proposed");
    expect(decideDocumentLink(r, "dlink:not.here>x.y", "accepted")).toBe(r);
  });

  it("the decision is saved with the review and read back; the other link cards are not touched", () => {
    const d = { ...emptyDefinition(), review: decideDocumentLink(review(), HOLDS, "accepted") };
    const back = fromParts(toParts(d));
    expect(documentLinksOf(back.review).find((m) => m.id === HOLDS)!.review).toBe("accepted");
    expect(renderToStaticMarkup(<MatchCards review={back.review!} onDecide={() => undefined} />)).toBe("");
    expect(renderToStaticMarkup(<LinkCards review={back.review!} onDecide={() => undefined} />)).toBe("");
  });

  it("no card holds a company code or a row value of the synthetic rows", () => {
    const text = JSON.stringify(fixture);
    for (const v of ["XQ1", "ZZ9", "7000001", "8015g0000"]) expect(text).not.toContain(v);
  });
});

describe("DEC1: Decide's cards and the dry run", () => {
  let el: HTMLDivElement;
  let root: Root;
  beforeEach(() => {
    (window as { ResizeObserver?: unknown }).ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} };
    el = document.createElement("div"); document.body.appendChild(el); root = createRoot(el);
  });
  afterEach(() => { act(() => root.unmount()); el.remove(); });

  function show(r0: ReviewFile) {
    let r = r0;
    const render = () => act(() => root.render(<DocumentLinkCards review={r} onDecide={(id, s) => { r = decideDocumentLink(r, id, s); render(); }} />));
    render();
    const card = (id: string) => el.querySelector(`[data-dec1-link="${id}"]`)!;
    const buttons = (id: string) => Array.from(card(id).querySelectorAll(".krusgraph-choices button")).map((b) => b.textContent);
    return { card, buttons, get: () => r };
  }

  it("offered: the rule, the two documents, the line, the bridge, the company lines and Accept the link", () => {
    const v = show(review());
    const c = v.card(HOLDS);
    expect(c.getAttribute("data-offer")).toBe("accept");
    expect(c.textContent).toContain("Accept is offered");
    expect(c.textContent).toContain("D1 (reference field): Salesforce sfdc.Order.OrderReferenceNumber → Infor M3 m3.OOHEAD");
    expect(c.querySelector("[data-mlc2=line]")!.textContent).toBe(
      "15 of 15 distinct sfdc.Order.OrderReferenceNumber values find one m3.OOHEAD (100 %). Accept is offered.");
    expect(c.querySelector("[data-dec1=bridge]")!.textContent).toBe("Bridge: gold.link_sfdc_order_m3_order");
    expect(c.querySelector("[data-dec1=builds]")!.textContent).toContain("Accept builds the bridge link_sfdc_order_m3_order");
    const lines = Array.from(c.querySelectorAll("[data-dec1=companies] li")).map((l) => l.textContent);
    expect(lines[0]).toMatch(/^CONO company 1: 15 of 15 values .*; holds\.$/);
    expect(lines[1]).toContain("too few values to judge alone (10 needed)");
    expect(c.querySelector("[data-dec1=companies]")!.textContent).toContain(
      "Per CONO: the total must hold, and no company with 10 or more values may be below 95 %.");
    expect(v.buttons(HOLDS)).toEqual(["Accept the link", "Leave it out"]);
    const accept = Array.from(c.querySelectorAll("button")).find((b) => b.textContent === "Accept the link")!;
    act(() => accept.click());
    expect(documentLinksOf(v.get()).find((m) => m.id === HOLDS)!.review).toBe("accepted");
    expect(el.querySelector("[data-dec1=accepted]")!.textContent).toContain("1 accepted document link: Create builds 1 bridge table in gold");
    expect(v.buttons(HOLDS)).toEqual(["Accept the link", "Leave it out", "Undo"]);
  });

  it("not offered: the reason in the engine's words, no bridge and no Accept (too few values, too low a share)", () => {
    const v = show(review());
    for (const id of [FEW, CUOR]) {
      expect(v.card(id).getAttribute("data-offer")).toBe("finding");
      expect(v.card(id).textContent).toContain("A finding, not a link");
      expect(v.card(id).querySelector("[data-dec1=bridge]")).toBeNull();
      expect(v.buttons(id)).toEqual(["Leave it out"]);
    }
    expect(v.card(FEW).querySelector("[data-dec1=why-not]")!.textContent).toBe(
      "Not offered: the column holds 4 distinct values: too few to show a link (10 needed). Shown so you can see it; never a link.");
    expect(v.card(CUOR).querySelector("[data-dec1=why-not]")!.textContent).toContain("36 % of the distinct values find exactly one document (95 % needed)");
    expect(v.card(CUOR).textContent).toContain("D1 (reference field): Infor M3 m3.OOHEAD.CUOR → Salesforce sfdc.Order");
    // the cards that can be accepted come first
    expect(el.querySelector("[data-dec1-link]")!.getAttribute("data-dec1-link")).toBe(HOLDS);
  });

  it("a company below the bar takes Accept away although the total holds, and the card says which, by rank", () => {
    const v = show(review([below, small]));
    const c = v.card(BELOW);
    expect(c.querySelector("[data-mlc2=line]")!.textContent).toContain("(99 %). A finding, not a link.");
    expect(c.querySelector("[data-dec1=why-not]")!.textContent).toBe("Not offered: 1 company of CONO with 10 or more values is below 95 % "
      + "(CONO company 2) although the total holds. Shown so you can see it; never a link.");
    const marked = Array.from(c.querySelectorAll("[data-dec1=companies] li[data-below=yes]")).map((l) => l.textContent);
    expect(marked).toEqual([expect.stringMatching(/^CONO company 2: 8 of 10 values .*below the bar \(95 % needed\)\.$/)]);
    expect(v.buttons(BELOW)).toEqual(["Leave it out"]);
    act(() => (Array.from(c.querySelectorAll("button")).find((b) => b.textContent === "Leave it out")!).click());
    expect(documentLinksOf(v.get()).find((m) => m.id === BELOW)!.review).toBe("rejected");
    // a company with fewer than 10 values is listed and does not decide: Accept stays offered
    const s = v.card(SMALL);
    expect(s.getAttribute("data-offer")).toBe("accept");
    expect(s.querySelectorAll("[data-dec1=companies] li[data-below=yes]").length).toBe(0);
    expect(s.querySelector("[data-dec1=companies]")!.textContent).toContain("CONO company 2: 4 of 9 values");
    expect(v.buttons(SMALL)).toEqual(["Accept the link", "Leave it out"]);
  });

  it("the counts hold the rest of the engine's evidence, each line once", () => {
    const v = show(review());
    const details = Array.from(v.card(HOLDS).querySelectorAll("details li")).map((l) => l.textContent!);
    expect(details[0]).toMatch(/^D1 \(reference field\): OrderReferenceNumber is Salesforce's field/);
    expect(details.some((d) => d.startsWith("CONO company"))).toBe(false);
    expect(details.some((d) => d.startsWith("Accept builds"))).toBe(false);
  });

  it("the dry run names the bridges Create builds", () => {
    const html = renderToStaticMarkup(<DocumentLinksLine links={{ built: [HOLDS], builds: ["gold.link_sfdc_order_m3_order"],
      line: "1 accepted document link built as 1 bridge table in gold (link_sfdc_order_m3_order): one row per pair, no amount; measures stay on their own fact." }} />);
    expect(html).toContain("built as 1 bridge table in gold");
    expect(html).toContain("<code>gold.link_sfdc_order_m3_order</code>");
  });
});
