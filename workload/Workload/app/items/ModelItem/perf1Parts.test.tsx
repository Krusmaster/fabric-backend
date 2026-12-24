// @vitest-environment jsdom
// PERF1: the next steps (NextStepsView.tsx, nextSteps.ts, advancedStages.ts and its notebook templates) load when first
// shown (nextParts.tsx), so opening the editor no longer waits for them: labelled skeleton rows first, then the same
// panel as before. The check's tiles on Decide (proofStrip.tsx) and the proof (proof.ts) stay without that chunk, and
// the contexts the editor provides (nextContexts.ts) are the ones NextStepsView.tsx reads.
import React from "react";
import { readFileSync } from "fs";
import { join } from "path";
import { renderToStaticMarkup } from "react-dom/server";
import { createRoot, Root } from "react-dom/client";
import { act } from "react-dom/test-utils";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import FIXTURE from "./w13Review.fixture.json";
import type { ReviewFile } from "./ModelItemDefinition";
import { AdvancedAnalytics, NextStepsPanel, loadNextSteps } from "./nextParts";
import * as Contexts from "./nextContexts";
import * as View from "./NextStepsView";
import { ProofStrip } from "./proofStrip";
import { grainLine, proofOf } from "./proof";
import * as Next from "./nextSteps";
import type { NextInput } from "./nextSteps";

(globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;

const REVIEW = FIXTURE.review as unknown as ReviewFile;
const SOURCE = { displayName: "demo_lh", schema: "shop", itemType: "Lakehouse" };
const here = (f: string) => readFileSync(join(__dirname, f), "utf-8");

let host: HTMLDivElement;
let root: Root;
beforeEach(() => {
  host = document.createElement("div");
  document.body.appendChild(host);
  root = createRoot(host);
});
afterEach(() => {
  act(() => root.unmount());
  host.remove();
});

/** The same element rendered directly in the DOM (the same serialization as the lazy one's). */
function direct(node: React.ReactElement): string {
  const other = document.createElement("div");
  const r = createRoot(other);
  act(() => r.render(node));
  const html = other.innerHTML;
  act(() => r.unmount());
  return html;
}

async function settle() {
  await act(async () => { await loadNextSteps(); });
  for (let i = 0; i < 10; i++) await act(async () => { await new Promise((r) => setTimeout(r, 0)); });
}

describe("PERF1: the next steps are a lazy part of the editor", () => {
  it("is imported by the editor only through nextParts.tsx, and the light files never import it", () => {
    const editor = here("ModelItemEditor.tsx") + here("ModelItemViews.tsx");
    for (const heavy of ["NextStepsView", "nextSteps", "advancedStages", "advancedStages.generated", "advancedAnalytics"]) {
      expect(editor).not.toMatch(new RegExp(`from "\\./${heavy.replace(".", "\\.")}"`));
    }
    for (const light of ["proof.ts", "proofStrip.tsx", "nextContexts.ts", "nextParts.tsx"]) {
      const src = here(light).replace(/import type [^;]+;/g, "");
      expect(src, light).not.toMatch(/from "\.\/(NextStepsView|nextSteps|advancedStages|advancedAnalytics)"/);
    }
    expect(here("lazyParts.tsx")).toContain("loadNextSteps");          // fetched after the first paint with the others
  });

  it("shows labelled skeleton rows first, then the same panel as NextStepsView's", async () => {
    const props = { review: REVIEW, created: [] as NextInput["created"], source: SOURCE, onBuild: (): void => undefined, now: new Date("2026-11-17T12:00:00Z") };
    act(() => root.render(<NextStepsPanel {...props} />));
    expect(host.querySelector('.kg-skel[aria-label="Reading the next steps…"]') ?? host.querySelector(".kg-next")).not.toBeNull();
    await settle();
    expect(host.querySelector(".kg-skel")).toBeNull();
    expect(host.innerHTML).toBe(direct(<View.NextStepsPanel {...props} />));
  });

  it("shows Advanced analytics once its chunk is there", async () => {
    act(() => root.render(<AdvancedAnalytics review={REVIEW} source={SOURCE} created={[]} />));
    await settle();
    expect(host.querySelector(".kg-skel")).toBeNull();
    expect(host.innerHTML).toBe(direct(<View.AdvancedAnalytics review={REVIEW} source={SOURCE} created={[]} />));
  });

  it("keeps the proof, the tiles and the contexts the same objects as before", () => {
    expect(View.ProofStrip).toBe(ProofStrip);
    expect(View.StarterContext).toBe(Contexts.StarterContext);
    expect(View.AnalysisContext).toBe(Contexts.AnalysisContext);
    expect(Next.proofOf).toBe(proofOf);
    expect(Next.grainLine).toBe(grainLine);
    const html = renderToStaticMarkup(<ProofStrip review={REVIEW} />);
    for (const t of ["232", "rows counted", "6 of 6", "keys unique", "7 of 7", "links holding", "about 2 times"]) expect(html).toContain(t);
  });
});
