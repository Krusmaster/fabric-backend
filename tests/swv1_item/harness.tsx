/**
 * SWV1: the item's Clean up tab (CleanupView.tsx) on its own, in Fluent with the app's theme, for
 * tests/test_swv1_cleanup_browser.py. The tab's one call goes to POST /cleanup on the same origin, where the test runs
 * fabric_backend/guided_cleanup.act on the Fabric and Power BI doubles (tests/swv1_support.py): the engine's own answers,
 * without the workload's sign-in. The app has one theme (light), as index.ui.tsx wraps it.
 */
import React from "react";
import { createRoot } from "react-dom/client";
import { FluentProvider } from "@fluentui/react-components";
import { fabricLightTheme } from "../../workload/Workload/app/theme";
import { CleanupTab } from "../../workload/Workload/app/items/ModelItem/CleanupView";
import "../../workload/Workload/app/items/ModelItem/ModelItem.scss";

const source = {
  run: async (action: string, body: Record<string, unknown> = {}) => {
    const r = await fetch("/cleanup", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ action, ...body }) });
    const answer = await r.json();
    if (!r.ok) throw Object.assign(new Error(answer.error || String(r.status)), { answer });
    return answer;
  },
};
createRoot(document.getElementById("root")!).render(
  <FluentProvider theme={fabricLightTheme} style={{ minHeight: "100vh" }}>
    <main style={{ padding: 16 }}><CleanupTab source={source as any} apply /></main>
  </FluentProvider>,
);
