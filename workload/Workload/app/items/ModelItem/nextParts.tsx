/**
 * PERF1: the next steps load when first shown, like n223's parts (lazyParts.tsx): NextStepsView.tsx with nextSteps.ts,
 * advancedStages.ts and the notebook templates of advancedStages.generated.ts, the largest file of the editor, are one
 * chunk (kg-next) the editor no longer waits for when it opens. Shown by the panel after a Create and by Advanced
 * analytics on the Data product page; lazyParts.preloadParts fetches the chunk after the first paint with the others,
 * so it is usually there by then. While it loads, labelled skeleton rows stand where it will be.
 */
import React, { Suspense } from "react";
import type { NextInput } from "./nextSteps";
import type { CreatedItem } from "./ModelItemDefinition";
import type { OutputKind } from "./engineClient";
import { Skeleton } from "./OntoWait";

export const loadNextSteps = () => import(/* webpackChunkName: "kg-next", webpackPrefetch: true */ "./NextStepsView");

const LazyNextStepsPanel = React.lazy(() => loadNextSteps().then((m) => ({ default: m.NextStepsPanel })));
const LazyAdvancedAnalytics = React.lazy(() => loadNextSteps().then((m) => ({ default: m.AdvancedAnalytics })));

export function NextStepsPanel(props: NextInput & { onBuild: (outputs: OutputKind[]) => void; onAnalytics?: () => void; now?: Date }) {
  return (
    <Suspense fallback={<Skeleton rows={3} label="Reading the next steps…" />}>
      <LazyNextStepsPanel {...props} />
    </Suspense>
  );
}

export function AdvancedAnalytics(props: { review: NextInput["review"]; source: NextInput["source"]; created?: CreatedItem[] }) {
  return (
    <Suspense fallback={<Skeleton rows={3} label="Reading the advanced analytics…" />}>
      <LazyAdvancedAnalytics {...props} />
    </Suspense>
  );
}
