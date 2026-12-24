// U2 (backlog U-02 and U-04, docs/WORKLOAD-UX-DESIGN.md sections 3, 4.2, 4.3, 5 and 10 B and D): the review as two steps,
// Check (the map) and Decide (Accept next to the evidence), one primary action per screen in a foot bar, the rule in a
// popover, and the dry run's Create in the foot bar.
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { Button } from "@fluentui/react-components";
import { PreviewView, ReviewView } from "./ModelItemViews";
import { FootBar } from "./FootBar";
import { acceptLabel, flowSteps, reviewFoot } from "./stepWords";
import { ReviewFile, SourceDefinition } from "./ModelItemDefinition";

const SRC: SourceDefinition = { version: 1, platform: "fabric", workspaceId: "w", itemId: "l", itemType: "Lakehouse", displayName: "demo_lh", schema: "shop" };
const key = (id: string, status?: string, review = "proposed"): Record<string, unknown> =>
  ({ id, type: "key", table: id, columns: ["id"], rule: "K2", review, ...(status ? { check: { status, result: { rows: 5, duplicates: status === "failed" ? 1 : 0 } } } : {}) });
const review = (items: unknown[]) =>
  ({ format: "krusgraph-review", version: 3, plan_id: "p1", source: { schema: "shop" }, items, open_questions: [] }) as unknown as ReviewFile;
const noop = (): void => undefined;
const render = (r: ReviewFile, part?: "map" | "decide") => renderToStaticMarkup(
  <ReviewView source={SRC} review={r} answered={{}} checking={false} mascotsOn={false} onToggleMascots={noop} onDecide={noop}
    onAcceptAll={noop} onCheck={noop} onChoice={noop} onNext={noop} onPart={noop} onBack={noop} onAcceptAndDryRun={noop} part={part} />
);
/** Fluent renders no appearance class on the server, only atomic classes: a button is primary when its class has one that
 * only a primary button (enabled or disabled, medium or small) has, and no other appearance has. */
const cls = (el: React.ReactElement) => new Set((/class="([^"]*)"/.exec(renderToStaticMarkup(el))?.[1] ?? "").split(" "));
const PRIMARY_ONLY = (() => {
  const prim = [cls(<Button appearance="primary">x</Button>), cls(<Button appearance="primary" disabled>x</Button>), cls(<Button appearance="primary" size="small">x</Button>)];
  const others = ["secondary", "subtle", "outline", "transparent"].flatMap((a) => [false, true].flatMap((d) => ["medium", "small"].map((z) =>
    cls(<Button appearance={a as "secondary"} disabled={d} size={z as "small"}>x</Button>))));
  return [...prim[0]].filter((c) => prim.every((p) => p.has(c)) && others.every((o) => !o.has(c)));
})();
const primaries = (html: string) =>
  [...html.matchAll(/<button[^>]*class="([^"]*)"/g)].filter((m) => m[1].split(" ").some((c) => PRIMARY_ONLY.includes(c))).length;
const primaryLabel = (html: string) =>
  [...html.matchAll(/<button[^>]*class="([^"]*)"[^>]*>(.*?)<\/button>/g)].filter((m) => m[1].split(" ").some((c) => PRIMARY_ONLY.includes(c)))
    .map((m) => m[2].replace(/<[^>]+>/g, ""));
const passed13 = review(Array.from({ length: 13 }, (_, i) => key(`t${i}`, "passed")));

describe("U2: the foot bar's one primary action on the review", () => {
  it("Check (the map): Next: Decide once the check ran on its own, else the check", () => {
    expect(reviewFoot("map", { checked: 13, toAccept: 13, failedOpen: 0 }).primary).toEqual({ act: "decide", label: "Next: Decide" });
    const f = reviewFoot("map", { checked: 0, toAccept: 0, failedOpen: 0 });
    expect(f.primary.label).toBe("Check against the rows");
    expect(f.secondary.map((x) => x.label)).toEqual(["Next: Decide"]);
  });

  it("Decide: Accept all that passed, which also starts the dry run; failed ones first; Next: Dry run when nothing waits", () => {
    expect(reviewFoot("decide", { checked: 13, toAccept: 13, failedOpen: 0 })).toMatchObject({ primary: { act: "accept", label: "Accept all 13 that passed" }, secondary: [] });
    const failed = reviewFoot("decide", { checked: 13, toAccept: 11, failedOpen: 2 });
    expect(failed.primary.label).toBe("Review the 2 that failed");
    expect(failed.secondary.map((x) => x.label)).toEqual(["Accept all 11 that passed"]);
    expect(reviewFoot("decide", { checked: 13, toAccept: 0, failedOpen: 0 }).primary.label).toBe("Next: Dry run");
    const unchecked = reviewFoot("decide", { checked: 0, toAccept: 0, failedOpen: 0 });
    expect([unchecked.primary.label, ...unchecked.secondary.map((x) => x.label)]).toEqual(["Check against the rows", "Next: Dry run"]);
    expect(acceptLabel(1)).toBe("Accept the one that passed");
  });

  it("the map has no Accept or Reject, its list says the same in words, and Next: Decide is its one primary", () => {
    const html = render(passed13, "map");
    expect(html).toContain("Check: the map");
    expect(html).not.toMatch(/>Accept<|>Reject</);
    expect(html).toContain("List (13)");
    expect(primaryLabel(html)).toEqual(["Next: Decide"]);
    expect(html).toMatch(/data-foot="back"[^>]*>.*Back</);
  });

  it("Decide shows the evidence with Accept and Reject on each row, and Accept all 13 that passed as its one primary", () => {
    const html = render(passed13, "decide");
    expect(html).toContain("Decide: what the rows proved");
    expect(html).toContain("13 passed");
    expect((html.match(/>Accept</g) ?? []).length).toBe(13);
    expect((html.match(/>Reject</g) ?? []).length).toBe(13);
    expect(html).toContain("Show the 13, one by one");
    expect(primaryLabel(html)).toEqual(["Accept all 13 that passed"]);
  });

  it("a decision shows as pressed, never as a second primary", () => {
    const html = render(review([key("a", "passed", "accepted"), key("b", "passed", "rejected"), key("c", "passed")]), "decide");
    expect(primaries(html)).toBe(1);
    expect((html.match(/aria-pressed="true"/g) ?? []).length).toBe(2);
  });

  it("with failed items waiting, Review the ones that failed is the primary and Accept the rest is secondary", () => {
    const html = render(review([key("a", "failed"), key("b", "passed"), key("c", "passed")]), "decide");
    expect(primaryLabel(html)).toEqual(["Review the 1 that failed"]);
    expect(html).toContain("Accept all 2 that passed");
  });

  it("the rule that found a key or link opens in a popover from a button whose name starts with the rule", () => {
    const html = render(passed13, "decide");
    expect(html).toMatch(/<button type="button" class="krusgraph-pill-button" aria-label="K2: the rule that found it"/);
    expect(html).not.toContain('role="tooltip"');
  });
});

describe("U2: the steps and the foot bar", () => {
  it("Check and Decide are the review's two steps; Decide no longer names the Change drawer", () => {
    expect(flowSteps("review", { review: true, preview: false, built: false }, "map").find((s) => s.state === "now")?.label).toBe("Check");
    expect(flowSteps("review", { review: true, preview: false, built: false }, "decide").find((s) => s.state === "now")?.label).toBe("Decide");
    expect(flowSteps("outputs", { review: true, preview: true, built: false }).find((s) => s.state === "now")?.label).toBe("Dry run");
    const back = flowSteps("preview", { review: true, preview: true, built: false }).find((s) => s.label === "Decide");
    expect(back).toMatchObject({ view: "review", part: "decide", canGo: true, state: "done" });
  });

  it("the foot bar is a named group with Back first and the primary last, after the content", () => {
    const html = renderToStaticMarkup(<FootBar hint="What happens." back={{ onClick: noop }} secondary={[{ label: "Skip", onClick: noop }]}
      primary={{ label: "Go", onClick: noop }} />);
    expect(html).toMatch(/^<div class="kg-foot" role="group" aria-label="Next step">/);
    expect(html.indexOf("Back")).toBeLessThan(html.indexOf("Skip"));
    expect(html.indexOf("Skip")).toBeLessThan(html.indexOf(">Go<"));
    expect(primaries(html)).toBe(1);
  });

  it("the dry run's Next: Create is in its foot bar, the one primary, with Back to Decide (UX1: it writes nothing)", () => {
    const answer = { dry_run: true, outputs: [] as unknown[], order: [] as string[], refused: 0, left_out_by_review: [] as unknown[], note: "", row_check: { checked: 0 } };
    const html = renderToStaticMarkup(<PreviewView answer={answer as never} onNext={noop} mascotsOn={false} onBack={noop} />);
    expect(html).toMatch(/<div class="kg-foot" role="group" aria-label="Next step">[\s\S]*data-foot="back"[\s\S]*data-foot="next"/);
    expect(primaryLabel(html)).toEqual(["Next: Create"]);
  });
});
