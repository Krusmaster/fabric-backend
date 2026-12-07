// @vitest-environment jsdom
// MLC2 (docs/SMOOTH/MULTI-SOURCE-WORKLOAD.md, round MLC2): wherever the editor shows a schema that is a
// recognised source system, it says the system's name ("Customer across Dynamics 365, Salesforce, Infor M3 and Oracle
// E-Business Suite", not "d365, sfdc, m3, ebs"). The name is the one cross_match.py recognised the customer master by
// (`system_name`; a review written before MLC2 has `system` with a bracket); an unknown schema keeps its own name. Check
// and Decide lines stay at outcome level: no column name in the main lines, the columns are in "The counts".
import React from "react";
import { createRoot, Root } from "react-dom/client";
import { act } from "react-dom/test-utils";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { MatchCards, MatchCheckLine, SharedCustomerLine } from "./MatchesView";
import { MatchItem, andList, decideMatch, matchCheckLine, matchLine, nameOf, neverJoined, sharedOf, systemName, systemNames } from "./matchWords";
import { ReviewFile } from "./ModelItemDefinition";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const NAMES: Record<string, [string, string]> = {
  d365: ["Dynamics 365 (Dataverse)", "Dynamics 365"], sfdc: ["Salesforce", "Salesforce"], m3: ["Infor M3", "Infor M3"],
  ebs: ["Oracle E-Business Suite", "Oracle E-Business Suite"],
};

function side(schema: string, table: string, column: string, named = true) {
  const known = NAMES[schema];
  return { schema, system: known ? known[0] : schema, ...(named && known ? { system_name: known[1] } : {}), table: `${schema}.${table}`, column };
}

function match(id: string, offer: MatchItem["offer"], from: ReturnType<typeof side>, to: ReturnType<typeof side>, rule = "M2",
  counts?: Record<string, number>): MatchItem {
  return { id, type: "match", rule, rule_name: "key-shaped", class: rule === "M5" ? "review" : "key", from, to, why: "test", offer,
    line: `${rule} key-shaped: ${from.column} on ${to.column}.`, evidence: [`${from.table}.${from.column} = ${to.table}.${to.column}`],
    warnings: [`1 ${from.table} row finds more than one ${to.table} row: never joined`], counts, review: "proposed", reason: "" };
}

const D365_M3 = "match:d365.account.accountnumber>m3.OCUSMA.CUNO";
const SFDC_M3 = "match:sfdc.Account.M3_Customer_No__c>m3.OCUSMA.CUNO";
const SFDC_EBS = "match:sfdc.Account.AccountNumber>ebs.HZ_CUST_ACCOUNTS.ACCOUNT_NUMBER";
const LEGACY = "match:legacy.KUNDE.NR>m3.OCUSMA.CUNO";

function review(named = true): ReviewFile {
  return { format: "krusgraph-review", version: 1, plan_id: "plan-1", source: { schema: "d365+sfdc+m3+ebs" }, items: [],
    matches: [
      match(SFDC_EBS, "accept", side("sfdc", "Account", "AccountNumber", named), side("ebs", "HZ_CUST_ACCOUNTS", "ACCOUNT_NUMBER", named)),
      match(D365_M3, "accept", side("d365", "account", "accountnumber", named), side("m3", "OCUSMA", "CUNO", named), "M2",
        { a_found: 34, a_filled: 35, b_found: 32, b_filled: 49, share: 0.9714, share_ab: 0.9714, share_ba: 0.6531, a_multi: 0 }),
      match(SFDC_M3, "accept", side("sfdc", "Account", "M3_Customer_No__c", named), side("m3", "OCUSMA", "CUNO", named), "M0",
        { a_found: 8, a_filled: 8, share: 1, share_ab: 1, share_ba: 0.16, a_multi: 1 }),
    ] };
}

describe("MLC2: the systems by name", () => {
  it("a recognised schema is said by its system's name; an unknown one by its own name", () => {
    expect(systemName(side("d365", "account", "accountnumber"))).toBe("Dynamics 365");
    expect(systemName(side("d365", "account", "accountnumber", false))).toBe("Dynamics 365");   // a review from before MLC2
    expect(systemName(side("legacy", "KUNDE", "NR"))).toBe("legacy");
    expect(systemNames(review())).toEqual({ sfdc: "Salesforce", ebs: "Oracle E-Business Suite", d365: "Dynamics 365", m3: "Infor M3" });
    expect(nameOf("legacy", systemNames(review()))).toBe("legacy");
    expect(andList(["A"])).toBe("A");
    expect(andList(["A", "B", "C"])).toBe("A, B and C");
  });

  it("the shared Customer is across the systems' names, in the plan's order", () => {
    let r = review();
    for (const id of [SFDC_EBS, D365_M3, SFDC_M3]) r = decideMatch(r, id, "accepted");
    const shared = sharedOf(r)!;
    expect(shared.systems).toEqual(["d365", "sfdc", "m3", "ebs"]);
    expect(shared.line).toBe("Customer across Dynamics 365, Salesforce, Infor M3 and Oracle E-Business Suite: 3 accepted links.");
    expect(shared.line).not.toMatch(/d365|sfdc|\bm3\b|\bebs\b/);
    const old = decideMatch(review(false), D365_M3, "accepted");                // no system_name: the bracket goes
    expect(sharedOf(old)!.line).toBe("Customer across Dynamics 365 and Infor M3: 1 accepted link.");
    const mixed: ReviewFile = { ...review(), source: { schema: "legacy+m3" },
      matches: [match(LEGACY, "accept", side("legacy", "KUNDE", "NR"), side("m3", "OCUSMA", "CUNO"))] };
    expect(sharedOf(decideMatch(mixed, LEGACY, "accepted"))!.line).toBe("Customer across legacy and Infor M3: 1 accepted link.");
  });

  it("Check's line names the systems and stays within 25 words", () => {
    const line = matchCheckLine(review())!;
    expect(line).toBe("Between Dynamics 365, Salesforce, Infor M3 and Oracle E-Business Suite: 3 links to accept, 0 findings, 0 for review.");
    expect(line.split(" ").length).toBeLessThanOrEqual(25);
    expect(renderToStaticMarkup(<MatchCheckLine review={review()} />)).toContain("Dynamics 365, Salesforce");
  });

  it("Decide's main lines are at outcome level: system names, no column name", () => {
    const m = review().matches as MatchItem[];
    expect(matchLine(m[1])).toBe("34 of 35 Dynamics 365 customers found in Infor M3 (97 %), by customer number. Accept is offered.");
    expect(neverJoined(m[2])).toEqual(["1 Salesforce customer matches more than one Infor M3 customer: never joined."]);
    expect(matchLine(m[0])).toBe(m[0].line);                                   // no counts: the engine's line
  });
});

describe("MLC2: the cards and the dry run", () => {
  let el: HTMLDivElement;
  let root: Root;
  beforeEach(() => {
    (window as { ResizeObserver?: unknown }).ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} };
    el = document.createElement("div"); document.body.appendChild(el); root = createRoot(el);
  });
  afterEach(() => { act(() => root.unmount()); el.remove(); });

  it("a card heads with the two systems' names and keeps the columns in The counts", () => {
    let r = review();
    act(() => root.render(<MatchCards review={r} onDecide={(id, s) => { r = decideMatch(r, id, s); }} />));
    const card = el.querySelector(`[data-mlc-match="${D365_M3}"]`)!;
    expect(card.querySelector("[data-mlc2=systems]")!.textContent).toBe("Dynamics 365 ↔ Infor M3");
    const main = card.querySelector("[data-mlc2=line]")!.textContent!;
    expect(main).not.toContain("accountnumber");
    expect(main).not.toContain("CUNO");
    const details = card.querySelector("details")!;
    expect(details.querySelector("[data-mlc2=columns]")!.textContent).toBe("d365.account.accountnumber ↔ m3.OCUSMA.CUNO");
    const outside = Array.from(card.children).filter((c) => c.tagName !== "DETAILS").map((c) => c.textContent).join(" ");
    expect(outside).not.toMatch(/accountnumber|CUNO|d365\.account|m3\.OCUSMA/);
  });

  it("the dry run's shared Customer is one line, with what it builds one Show away", () => {
    const html = renderToStaticMarkup(<SharedCustomerLine shared={{
      shared: { systems: ["d365", "m3"], names: { d365: "Dynamics 365", m3: "Infor M3" }, line: "Customer across Dynamics 365 and Infor M3: 1 accepted link." },
      line: "1 shared Customer across Dynamics 365 and Infor M3, 1 accepted link; 2 order tables and 2 line tables re-keyed to it.",
      create: "Create builds the shared customer: the gold notebook builds the tables above after the gold views.",
      builds_shared: true, builds: ["gold.xref_customer", "gold.dim_customer"],
      survivorship: { rule: "first system in schema order", order: ["d365", "m3"], line: "Survivorship: first system in schema order." },
      never_joined: ["1 Dynamics 365 customer matches more than one Infor M3 customer: never joined."] }} />);
    expect(html).toContain("1 shared Customer across Dynamics 365 and Infor M3");
    expect(html).toContain("Create builds the shared customer");
    expect(html).toContain("<summary>What it builds</summary>");
    expect(html).toContain("never joined");
    const apart = renderToStaticMarkup(<SharedCustomerLine shared={{ shared: null, line: "Each system is built apart: no link between them is accepted." }} />);
    expect(apart).toContain("Each system is built apart");
    expect(apart).not.toContain("<details>");
  });
});
