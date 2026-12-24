// @vitest-environment jsdom
// SR6a: the SAP findings on Decide. The engine's findings (sr6aFindings.fixture.json: POST /workload/v1/check on the
// synthetic SAP demo) are shown in their own section after the links, one card each with its sentence, the rule and
// where it was counted, and the engine's two choices "A rule here" and "Not a rule here", plus Undo. A decision is kept
// in review.json (and so reloads), Accept all that passed never touches a finding, the screen says plainly that a
// decision changes nothing that is built, and a review without findings is drawn exactly as before.
import React from "react";
import { createRoot, Root } from "react-dom/client";
import { act } from "react-dom/test-utils";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import FIXTURE from "./sr6aFindings.fixture.json";
import { FindingCards } from "./FindingsView";
import { ReviewView } from "./ModelItemViews";
import { Finding, ReviewFile, SourceDefinition, decide, decideFinding, emptyDefinition, findingsOf, fromParts, toParts } from "./ModelItemDefinition";
import { A_RULE, CARRIED, CHANGES_NOTHING, FINDINGS_TITLE, NOT_A_RULE, findingsHint, findingsLine, openFindings, ruleLabel } from "./findingWords";
import { acceptAll } from "./modelWords";
import { reviewFoot } from "./stepWords";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const SRC: SourceDefinition = { version: 1, platform: "fabric", workspaceId: "w", itemId: "l", itemType: "Lakehouse", displayName: "sap_lh", schema: "sap" };
const FOUND = FIXTURE.findings as unknown as Finding[];
const D3 = "sap:D3:sap_vbak.MANDT+KUNNR>sap_kna1";
const F3 = "sap:F3:posted";
const key = (id: string, status = "passed") =>
  ({ id, type: "key", table: id.slice(4), columns: ["MANDT", "VBELN"], rule: "SAP pack", review: "proposed", check: { status, result: { rows: 5, duplicates: 0 } } });

function review(findings: Finding[] | null = FOUND): ReviewFile {
  return { format: "krusgraph-review", version: 3, plan_id: "p1", source: { schema: "sap" },
    items: [key("key:sap_vbak"), key("key:sap_vbap")], open_questions: [], ...(findings ? { findings } : {}) } as unknown as ReviewFile;
}

const noop = (): void => undefined;
const view = (r: ReviewFile, onFinding?: (id: string, s: "accepted" | "rejected" | "proposed") => void) => (
  <ReviewView source={SRC} review={r} answered={{}} checking={false} mascotsOn={false} onToggleMascots={noop} onDecide={noop}
    onAcceptAll={noop} onCheck={noop} onChoice={noop} onNext={noop} onPart={noop} onBack={noop} onAcceptAndDryRun={noop}
    onMatch={noop} onLink={noop} onFinding={onFinding} part="decide" />
);

describe("SR6a: the words", () => {
  it("the fixture is the engine's: D3, F3, F4 twice, F7, D5, C1, C3-1 and C4, each still to decide", () => {
    expect(FOUND.map((f) => f.rule)).toEqual(["D3", "F3", "F4", "F4", "F7", "D5", "C1", "C3-1", "C4"]);
    expect(FOUND.every((f) => f.review === "proposed" && f.number > 0)).toBe(true);
    expect(findingsLine(review())).toBe("9 SAP findings, 9 still to decide.");
    expect(findingsLine(review([]))).toBeUndefined();
    expect(ruleLabel(FOUND[0])).toBe("Dictionary D3");
    expect(ruleLabel(FOUND[1])).toBe("Process flow F3");
    expect(ruleLabel(FOUND[7])).toBe("Customizing C3-1");
    expect(findingsHint(0)).toBe("");
    expect(findingsHint(1)).toBe(" 1 SAP finding waits for you above; a decision on it changes nothing that is built.");
  });

  it("A rule here, Not a rule here and Undo change only that finding", () => {
    const r = review();
    const a = decideFinding(r, D3, "accepted");
    expect(findingsOf(a).find((f) => f.id === D3)!.review).toBe("accepted");
    expect(findingsOf(a).filter((f) => f.id !== D3)).toEqual(FOUND.filter((f) => f.id !== D3));
    expect(a.items).toBe(r.items);
    const n = decideFinding(a, F3, "rejected");
    expect(findingsOf(n).find((f) => f.id === F3)!.review).toBe("rejected");
    expect(openFindings(n)).toBe(7);
    expect(findingsOf(decideFinding(n, D3, "proposed")).find((f) => f.id === D3)!.review).toBe("proposed");
    expect(decideFinding(r, "sap:X9:nothing", "accepted")).toBe(r);
    expect(decideFinding(review(null), D3, "accepted")).toEqual(review(null));
  });

  it("Accept all that passed accepts the keys and leaves every finding as it was; a key's Accept does too", () => {
    const r = acceptAll(review(), true);
    expect(r.items.every((it) => it.review === "accepted")).toBe(true);
    expect(findingsOf(r)).toEqual(FOUND);
    expect(findingsOf(decide(review(), "key:sap_vbak", "accepted"))).toEqual(FOUND);
  });

  it("the decision is saved with the review and read back when the item opens again", () => {
    const d = { ...emptyDefinition(), review: decideFinding(decideFinding(review(), D3, "accepted"), F3, "rejected") };
    const back = fromParts(toParts(d));
    const by = Object.fromEntries(findingsOf(back.review).map((f) => [f.id, f.review]));
    expect(by[D3]).toBe("accepted");
    expect(by[F3]).toBe("rejected");
    expect(openFindings(back.review)).toBe(7);
  });

  it("the foot bar names the findings that wait on Decide only, and never changes its primary", () => {
    const plain = reviewFoot("decide", { checked: 2, toAccept: 2, failedOpen: 0 });
    const withFindings = reviewFoot("decide", { checked: 2, toAccept: 2, failedOpen: 0, findingsOpen: 9 });
    expect(withFindings.primary).toEqual(plain.primary);
    expect(withFindings.hint).toBe(plain.hint + " 9 SAP findings wait for you above; a decision on them changes nothing that is built.");
    expect(reviewFoot("map", { checked: 2, toAccept: 2, failedOpen: 0, findingsOpen: 9 })).toEqual(reviewFoot("map", { checked: 2, toAccept: 2, failedOpen: 0 }));
  });
});

describe("SR6a: Decide's section", () => {
  it("is drawn after the links, with its title, the line, every sentence and the plain words on what a decision does", () => {
    const html = renderToStaticMarkup(view(review(), noop));
    expect(html).toContain(FINDINGS_TITLE);
    expect(html).toContain("9 SAP findings, 9 still to decide.");
    expect(html).toContain(CHANGES_NOTHING);
    expect(html).toContain("Kept in the review; nothing built changes.");
    for (const f of FOUND) expect(html).toContain(renderToStaticMarkup(<>{f.sentence}</>));
    expect(html.indexOf('data-sr6a="decide"')).toBeGreaterThan(html.indexOf("Decide: what the rows proved"));
    expect(html).toContain("9 SAP findings wait for you above");
    expect(html).not.toMatch(/>Accept all \d+ that passed[^<]*finding/);
  });

  it("a review without findings is drawn exactly as before, with or without the handler", () => {
    const none = review(null);
    expect(renderToStaticMarkup(view(none, noop))).toBe(renderToStaticMarkup(view(none, undefined)));
    expect(renderToStaticMarkup(view(review([]), noop))).toBe(renderToStaticMarkup(view(none, undefined)));
    expect(renderToStaticMarkup(view(none, noop))).not.toContain(FINDINGS_TITLE);
  });

  it("an F finding kept from an earlier check says so", () => {
    const carried = FOUND.map((f) => (f.id === F3 ? { ...f, carried: "from the previous file; run review_plan with validate=true to count it again" } : f));
    const html = renderToStaticMarkup(<FindingCards review={review(carried)} onDecide={noop} />);
    expect(html).toContain(CARRIED);
    expect(html.match(/data-sr6a="carried"/g)).toHaveLength(1);
    expect(html).not.toContain("review_plan");
  });
});

describe("SR6a: the buttons", () => {
  let el: HTMLDivElement;
  let root: Root;
  beforeEach(() => {
    (window as { ResizeObserver?: unknown }).ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} };
    el = document.createElement("div"); document.body.appendChild(el); root = createRoot(el);
  });
  afterEach(() => { act(() => root.unmount()); el.remove(); });

  it("A rule here and Not a rule here on every card, Undo once decided, and the engine's words for the choice", () => {
    let r = review();
    const render = () => act(() => root.render(<FindingCards review={r} onDecide={(id, s) => { r = decideFinding(r, id, s); render(); }} />));
    render();
    const card = (id: string) => el.querySelector(`[data-sr6a-finding="${id}"]`)!;
    const buttons = (id: string) => Array.from(card(id).querySelectorAll("button")).map((b) => b.textContent);
    for (const f of FOUND) expect(buttons(f.id)).toEqual([A_RULE, NOT_A_RULE]);
    expect(Array.from(el.querySelectorAll("button")).map((b) => b.textContent).filter((t) => /Accept|Reject/.test(t ?? ""))).toEqual([]);
    const click = (id: string, label: string) => act(() => Array.from(card(id).querySelectorAll("button")).find((b) => b.textContent === label)!.click());
    click(D3, A_RULE);
    expect(findingsOf(r).find((f) => f.id === D3)!.review).toBe("accepted");
    expect(buttons(D3)).toEqual([A_RULE, NOT_A_RULE, "Undo"]);
    expect(card(D3).textContent).toContain("This is a rule here: the rows that do not follow it are to be looked at.");
    click(F3, NOT_A_RULE);
    expect(card(F3).textContent).toContain("Not a rule here: the rows are as they should be.");
    expect(el.textContent).toContain("9 SAP findings, 7 still to decide.");
    click(D3, "Undo");
    expect(findingsOf(r).find((f) => f.id === D3)!.review).toBe("proposed");
    expect(buttons(D3)).toEqual([A_RULE, NOT_A_RULE]);
    expect(r.items.every((it) => it.review === "proposed")).toBe(true);
  });

  it("the buttons wait while the rows are counted", () => {
    act(() => root.render(<FindingCards review={review()} onDecide={noop} disabled />));
    expect(Array.from(el.querySelectorAll("button")).every((b) => b.disabled)).toBe(true);
  });
});
