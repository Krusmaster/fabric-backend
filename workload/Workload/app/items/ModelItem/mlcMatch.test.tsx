// @vitest-environment jsdom
// MLC (docs/SMOOTH/MULTI-SOURCE-WORKLOAD.md, round MLC): the links between systems on Check and Decide. Check shows one
// line (at most 25 words) and the honest wording; Decide shows one card per match: Accept the link only where the
// engine's offer is "accept" (95 % or more found), Keep them apart everywhere. A tap is kept in the review file and
// reloads; Accept on a finding or a review item changes nothing. The shared Customer appears only after Accept.
import React from "react";
import { createRoot, Root } from "react-dom/client";
import { act } from "react-dom/test-utils";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { MatchCards, MatchCheckLine, MultiDemo } from "./MatchesView";
import { MATCH_WORDING, MatchItem, decideMatch, matchCheckLine, matchesOf, sharedOf } from "./matchWords";
import { ReviewFile, emptyDefinition, fromParts, toParts } from "./ModelItemDefinition";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

function match(id: string, offer: MatchItem["offer"], from: string, to: string, rule = "M2"): MatchItem {
  const [fs, ft, fc] = from.split(".");
  const [ts, tt, tc] = to.split(".");
  return { id, type: "match", rule, rule_name: rule === "M5" ? "same name" : "key-shaped", class: rule === "M5" ? "review" : "key",
    from: { schema: fs, system: fs, table: `${fs}.${ft}`, column: fc }, to: { schema: ts, system: ts, table: `${ts}.${tt}`, column: tc },
    why: "test", offer, line: `${rule}: a line.`, evidence: ["counted"], warnings: [], review: "proposed", reason: "" };
}

const ACCEPT = "match:d365.account.accountnumber>m3.OCUSMA.CUNO";
const FINDING = "match:d365.account.new_vatnumber>m3.OCUSMA.VRNO";
const REVIEW = "match:d365.account.name~sfdc.Account.Name";

function review(): ReviewFile {
  return { format: "krusgraph-review", version: 1, plan_id: "plan-1", source: { schema: "d365+sfdc+m3+ebs" }, items: [],
    matches: [match(ACCEPT, "accept", "d365.account.accountnumber", "m3.OCUSMA.CUNO"),
      match(FINDING, "finding", "d365.account.new_vatnumber", "m3.OCUSMA.VRNO", "M1"),
      match(REVIEW, "review", "d365.account.name", "sfdc.Account.Name", "M5")] };
}

describe("MLC: the words", () => {
  it("Check says it in one line within 25 words, with the honest wording", () => {
    const line = matchCheckLine(review())!;
    expect(line).toBe("Between d365, sfdc and m3: 1 link to accept, 1 finding, 1 for review.");   // MLC2: unknown systems by schema
    expect(line.split(" ").length).toBeLessThanOrEqual(25);
    expect(MATCH_WORDING).toMatch(/^If a link is in the rows, by a shared key or identifier, the check finds it and counts it/);
    expect(MATCH_WORDING.toLowerCase()).not.toContain("always");
    const html = renderToStaticMarkup(<MatchCheckLine review={review()} />);
    expect(html).toContain(line);
    expect(renderToStaticMarkup(<MatchCheckLine review={{ ...review(), matches: [] }} />)).toBe("");
  });

  it("Accept changes only a match that holds; Keep them apart and Undo work on every match", () => {
    const r = review();
    expect(decideMatch(r, FINDING, "accepted")).toEqual(r);
    expect(matchesOf(decideMatch(r, REVIEW, "accepted")).find((m) => m.id === REVIEW)!.review).toBe("proposed");
    const a = decideMatch(r, ACCEPT, "accepted");
    expect(sharedOf(a)).toEqual({ entity: "Customer", systems: ["d365", "m3"], names: { d365: "d365", m3: "m3" }, links: [ACCEPT],
      line: "Customer across d365 and m3: 1 accepted link." });
    const k = decideMatch(a, FINDING, "rejected");
    expect(matchesOf(k).find((m) => m.id === FINDING)!.review).toBe("rejected");
    expect(sharedOf(decideMatch(k, ACCEPT, "proposed"))).toBeUndefined();
  });

  it("the decision is saved with the review and read back", () => {
    const d = { ...emptyDefinition(), review: decideMatch(review(), ACCEPT, "accepted") };
    const back = fromParts(toParts(d));
    expect(matchesOf(back.review).find((m) => m.id === ACCEPT)!.review).toBe("accepted");
    expect(sharedOf(back.review)!.links).toEqual([ACCEPT]);
  });
});

describe("MLC: Decide's cards", () => {
  let el: HTMLDivElement;
  let root: Root;
  beforeEach(() => {
    // jsdom has no ResizeObserver; Fluent's MessageBar asks for one (as in ag2OutputTicks.test.tsx)
    (window as { ResizeObserver?: unknown }).ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} };
    el = document.createElement("div"); document.body.appendChild(el); root = createRoot(el);
  });
  afterEach(() => { act(() => root.unmount()); el.remove(); });

  it("offers Accept the link only where the overlap holds, Keep them apart on every card", () => {
    let r = review();
    const render = () => act(() => root.render(<MatchCards review={r} onDecide={(id, s) => { r = decideMatch(r, id, s); render(); }} />));
    render();
    const card = (id: string) => el.querySelector(`[data-mlc-match="${id}"]`)!;
    const buttons = (id: string) => Array.from(card(id).querySelectorAll("button")).map((b) => b.textContent);
    expect(buttons(ACCEPT)).toEqual(["Accept the link", "Keep them apart"]);
    expect(buttons(FINDING)).toEqual(["Keep them apart"]);
    expect(buttons(REVIEW)).toEqual(["Keep them apart"]);
    expect(el.textContent).toContain("No link is accepted: each system is built apart.");
    const accept = Array.from(card(ACCEPT).querySelectorAll("button")).find((b) => b.textContent === "Accept the link")!;
    act(() => accept.click());
    expect(matchesOf(r).find((m) => m.id === ACCEPT)!.review).toBe("accepted");
    expect(el.textContent).toContain("Customer across d365 and m3: 1 accepted link.");
    expect(buttons(ACCEPT)).toContain("Undo");
  });

  it("Load the multi-system demo is a dry run first, then Create with its confirm", async () => {
    const sent: [boolean, string | undefined][] = [];
    const send = async (dryRun: boolean, confirm?: string) => {
      sent.push([dryRun, confirm]);
      return dryRun ? { would: "create" as const, words: "Would create the notebook.", confirm: "msysdemo-1", trademarks: "… Krusgraph is independent …" }
        : { would: "created" as const, words: "Created the notebook.", note: "Created as you; nothing was run." };
    };
    act(() => root.render(<MultiDemo send={send} />));
    const click = async (label: string) => {
      const b = Array.from(el.querySelectorAll("button")).find((x) => x.textContent === label)!;
      await act(async () => { b.click(); });
    };
    expect(Array.from(el.querySelectorAll("button")).map((b) => b.textContent)).toEqual(["Dry run: Load the multi-system demo"]);
    await click("Dry run: Load the multi-system demo");
    expect(el.textContent).toContain("Krusgraph is independent");
    await click("Create the notebook");
    expect(sent).toEqual([[true, undefined], [false, "msysdemo-1"]]);
    expect(el.textContent).toContain("nothing was run");
  });
});
