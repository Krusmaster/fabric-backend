// @vitest-environment jsdom
// LC3: the item's Lifecycle tab (LifecycleView.tsx, lifecycleWords.ts). It shows the record /app's Lifecycle view keeps,
// in five parts: where it is kept (with the consent the item shows for a missing permission), the proposals over time,
// Approve / Reject / Undo, the versions, and the audit log. Nothing is written before a confirm: Approve is the dry run
// first and a reason; Reject needs a reason; Undo is its own dry run; the tab only sends what the engine's answers gave.
import React from "react";
import { createRoot, Root } from "react-dom/client";
import { act } from "react-dom/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { LifecycleContext, LifecyclePanel, LifecycleTab } from "./LifecycleView";
import {
  ApproveDryRun, LifecycleAnswer, NOTHING_UNTIL_CONFIRM, UndoDryRun, approveNames, canCompare, countsLine, decidedLine, hasReason,
  logLine, undoButton, whereHeadline,
} from "./lifecycleWords";
import { flowSteps } from "./stepWords";

const OPEN = {
  id: "pr-aaaaaaaaaaaa", rule: "CC7", class: "failed_run", object: "alpha_silver", severity: "red", severity_words: "Breaks the run",
  what: "The run failed in the step silver: the notebook imports a module the Spark environment lacks.", state: "open" as const,
  state_words: "Open", current: true, evidence: "1a2b3c4d", policy: "opt-in rule; at level 0 Krusgraph suggests",
  can: ["approve", "reject"] as ("approve" | "reject" | "undo")[], fabric_says: "ModuleNotFoundError: No module named 'x'",
};
const APPROVED = {
  ...OPEN, id: "pr-bbbbbbbbbbbb", rule: "CC1", class: "schema_drift.dropped_column", object: "orders.legacy_flag", state: "approved" as const,
  state_words: "Approved", current: false, can: ["undo"] as ("approve" | "reject" | "undo")[], change: "ev-cccccccccccc",
  decided: { at: "2026-12-20T09:15:00.000Z", who: "Robin Sample", reason: "The column is gone for good.", kind: "approve" },
  held: ["Approved 2026-12-20 09:15 UTC.", "Whether it held is not known yet: no run since."],
};
const VIEW: LifecycleAnswer = {
  stage: "lifecycle", title: "Checked by rules, not by AI", header: NOTHING_UNTIL_CONFIRM,
  product: { id: "item-1", name: "Alpha AB orders", from: "the Krusgraph item alpha_model in build", source: "alpha_lh · dbo" },
  where: { stored: "fabric", line: "alpha_lh › Files/krusgraph/lifecycle/dp-0123456789abcdef", lakehouse: "alpha_lh",
           words: ["Kept in your Fabric: the Files of the lakehouse alpha_lh, next to the health table.",
                   "Written with your own sign-in, only after you confirm; nothing there is overwritten or deleted."] },
  proposals: [OPEN, APPROVED],
  versions: [
    { id: "v-111111111111", kind: "after", at: "2026-12-20T09:15:00Z", approval: "ev-cccccccccccc", notebooks: ["alpha_silver"], label: "after the update for CC1 (2026-12-20 09:15 UTC)" },
    { id: "v-222222222222", kind: "before", at: "2026-12-20T09:15:00Z", approval: "ev-cccccccccccc", notebooks: ["alpha_silver"], label: "before the update for CC1 (2026-12-20 09:15 UTC)" },
  ],
  log: [{ id: "ev-cccccccccccc", at: "2026-12-20T09:15:00Z", when: "2026-12-20 09:15 UTC", who: "Robin Sample", kind: "approve",
          what: "Approved the update in place", rules: ["CC1"], objects: ["CC1 orders.legacy_flag"], reason: "The column is gone for good.",
          notebooks: ["alpha_silver"], held_word: "not known yet" }],
  counts: { open: 1, approved: 1, rejected: 0, undone: 0 },
  note: "Reading this view changed nothing in Fabric.",
  can_approve: true,
  approve_words: "Approve opens the update's dry run.",
};
const DRY: ApproveDryRun = {
  stage: "dry_run", token: "dry-abc", say: "The dry run: 2 items would be written.", header: NOTHING_UNTIL_CONFIRM,
  items: [{ kind: "pipeline", name: "alpha_pipeline", badge: "Update in place", action: "update" },
          { kind: "semantic_model", name: "alpha_model", badge: "Unchanged", action: "skip" }],
  creates: [{ kind: "pipeline", name: "alpha_pipeline", label: "Pipeline" }, { kind: "silver_notebook", name: "alpha_silver", label: "Silver notebook" }],
  care: { title: "What this update mends, by rules", lines: ["CC7: The run failed in the step silver"], record: "Create also records your approval." },
};
const UNDO: UndoDryRun = {
  stage: "undo_preview", change: "ev-cccccccccccc", token: "undo-xyz", items: ["alpha_silver"], rules: ["CC1"], approved: "2026-12-20 09:15 UTC",
  notebooks: [{ name: "alpha_silver", state: "changes", words: "alpha_silver: 1 line added, 0 removed", diff: "+import x" }],
  note: "This is the dry run of Undo: nothing is written until you confirm.",
  say: "Undo writes the version from before the update back to 1 notebook, as you. Only the notebooks' code; no item is deleted or created.",
};

describe("lifecycleWords", () => {
  it("says every count, who decided and why, and each log entry in one line", () => {
    expect(countsLine(VIEW.counts)).toBe("1 open, 1 approved, 0 rejected, 0 undone");
    expect(countsLine(undefined)).toBe("0 open, 0 approved, 0 rejected, 0 undone");
    expect(decidedLine(APPROVED)).toBe("by Robin Sample, 2026-12-20 09:15 UTC, reason: The column is gone for good.");
    expect(decidedLine(OPEN)).toBe("");
    expect(logLine(VIEW.log[0])).toBe("2026-12-20 09:15 UTC · Robin Sample · Approved the update in place · rules CC1 · reason: The column is gone for good. · the fix: not known yet");
    expect(logLine({ ...VIEW.log[0], kind: "reject", what: "Rejected", reason: "", kept: "this session only" })).toContain("no reason given · kept this session only");
  });

  it("needs a reason, two different versions and the dry run's own names", () => {
    expect(hasReason("  ")).toBe(false);
    expect(hasReason("because")).toBe(true);
    expect(canCompare("v-1", "v-1")).toBe(false);
    expect(canCompare("v-1", "v-2")).toBe(true);
    expect(approveNames(DRY)).toEqual(["alpha_pipeline", "alpha_silver"]);
    expect(undoButton(UNDO)).toBe("Undo: write 1 notebook back");
    expect(undoButton({ ...UNDO, items: [] })).toBe("Nothing to undo");
  });

  it("says where the record is kept in words", () => {
    expect(whereHeadline(VIEW.where)).toBe("Kept in your Fabric: alpha_lh › Files/krusgraph/lifecycle/dp-0123456789abcdef");
    expect(whereHeadline({ stored: "session", line: "this session only", words: [] })).toBe("Kept for you and this item only, not in your Fabric");
  });

  it("is a part of the Create step in the steps row", () => {
    const steps = flowSteps("lifecycle", { review: true, preview: true, built: true });
    expect(steps.find((x) => x.state === "now")?.label).toBe("Create");
  });
});

let host: HTMLDivElement;
let root: Root;
beforeEach(() => {
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
  host = document.createElement("div");
  document.body.appendChild(host);
  root = createRoot(host);
});
afterEach(() => {
  act(() => root.unmount());
  host.remove();
});

const button = (label: string) => Array.from(host.querySelectorAll("button")).find((b) => b.textContent?.startsWith(label)) as HTMLButtonElement | undefined;

function type(el: HTMLTextAreaElement, value: string) {
  const set = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value")!.set!;
  set.call(el, value);
  el.dispatchEvent(new Event("input", { bubbles: true }));
}

function engine(over: Record<string, (body: any) => any> = {}) {
  const calls: [string, any][] = [];
  const run = vi.fn(async (action: string, body: any = {}) => {
    calls.push([action, body]);
    if (over[action]) return over[action](body);
    if (action === "view") return VIEW;
    if (action === "approve_preview") return DRY;
    if (action === "approve_confirm") return { run: "run-1", items: DRY.creates, lifecycle: { stored: "fabric", line: VIEW.where.line } };
    if (action === "approve_item") return { operation_id: `op-${body.kind}`, kind: body.kind };
    if (action === "approve_state") return { status: "done", item: { badge: "Updated", words: "" } };
    if (action === "reject") return { ...VIEW, done: "Rejected CC7 on alpha_silver, with your reason." };
    if (action === "undo_preview") return UNDO;
    if (action === "undo_confirm") return { ...VIEW, stage: "undo_done", done: "Undo wrote the version from before the update back to alpha_silver." };
    if (action === "versions") return { stage: "versions", from: "before", to: "after", note: "Comparing versions changed nothing in Fabric.",
      notebooks: [{ name: "alpha_silver", state: "changes", words: "alpha_silver: 1 line added", diff: "-import x" }] };
    throw new Error(action);
  });
  return { run, calls, pollMs: 0 };
}

describe("LifecycleTab", () => {
  it("shows the five parts: where, proposals, the buttons, versions and the audit log, and says nothing is written", async () => {
    const src = engine();
    await act(async () => { root.render(<LifecycleTab source={src} />); });
    expect(src.calls).toEqual([["view", {}]]);                                   // reading is all that opening does
    const text = host.textContent ?? "";
    expect(text).toContain(NOTHING_UNTIL_CONFIRM);
    expect(text).toContain("Where the record is kept");
    expect(text).toContain("Kept in your Fabric: alpha_lh › Files/krusgraph/lifecycle/");
    expect(text).toContain("Proposals over time");
    expect(text).toContain("Fabric says: ModuleNotFoundError");
    expect(text).toContain("Evidence 1a2b3c4d");
    expect(text).toContain("Approved by Robin Sample, 2026-12-20 09:15 UTC, reason: The column is gone for good.");
    expect(text).toContain("Versions");
    expect(text).toContain("Audit log");
    expect(text).toContain("the fix: not known yet");
    const rows = host.querySelectorAll(".kg-lc-proposal");
    expect(rows[0].getAttribute("aria-label")).toBe("CC7 · failed_run · alpha_silver: Open");
    expect(rows[0].getAttribute("data-state")).toBe("open");
    expect(button("Approve")).toBeTruthy();
    expect(button("Undo")).toBeTruthy();
    expect(host.querySelector("table")).toBeNull();                              // nothing to scroll sideways on a phone
  });

  it("is not shown where nothing provides the call", () => {
    act(() => root.render(<LifecyclePanel />));
    expect(host.textContent).toBe("");
  });

  it("approves only after the dry run and a reason, then writes each item in the dry run's order", async () => {
    const src = engine();
    await act(async () => { root.render(<LifecycleContext.Provider value={src}><LifecyclePanel /></LifecycleContext.Provider>); });
    await act(async () => { button("Approve")!.click(); });
    expect(src.calls.map((c) => c[0])).toEqual(["view", "approve_preview"]);
    expect(host.textContent).toContain("Approve: the dry run");
    expect(host.textContent).toContain("Confirm writes: alpha_pipeline, alpha_silver.");
    const confirm = button("Confirm and write")!;
    expect(confirm.hasAttribute("disabled")).toBe(true);                         // no reason yet
    const box = host.querySelector(".kg-lc-dialog textarea") as HTMLTextAreaElement;
    await act(async () => { type(box, "   "); });
    expect(button("Confirm and write")!.hasAttribute("disabled")).toBe(true);    // a blank reason is no reason
    await act(async () => { type(box, "The import is not needed."); });
    expect(button("Confirm and write")!.hasAttribute("disabled")).toBe(false);
    await act(async () => { button("Confirm and write")!.click(); });
    expect(src.calls[2]).toEqual(["approve_confirm", { token: "dry-abc", names: ["alpha_pipeline", "alpha_silver"], reason: "The import is not needed." }]);
    expect(src.calls.slice(3).map((c) => c[0])).toEqual(["approve_item", "approve_state", "approve_item", "approve_state", "view"]);
    expect(src.calls[3][1]).toEqual({ run: "run-1", kind: "pipeline" });
    expect(src.calls[5][1]).toEqual({ run: "run-1", kind: "silver_notebook" });
    expect(host.textContent).toContain("Approved, with your reason. The approval is recorded in alpha_lh › Files/krusgraph/lifecycle/");
  });

  it("cancelling Approve's dry run writes nothing", async () => {
    const src = engine();
    await act(async () => { root.render(<LifecycleTab source={src} />); });
    await act(async () => { button("Approve")!.click(); });
    await act(async () => { button("Cancel")!.click(); });
    expect(src.calls.map((c) => c[0])).toEqual(["view", "approve_preview"]);
    expect(host.textContent).not.toContain("Approve: the dry run");
  });

  it("rejects with a reason only", async () => {
    const src = engine();
    await act(async () => { root.render(<LifecycleTab source={src} />); });
    await act(async () => { button("Reject")!.click(); });
    expect(src.calls.map((c) => c[0])).toEqual(["view"]);                        // the dialog itself sends nothing
    expect(host.textContent).toContain("It stays out of the proposals until its evidence changes.");
    expect(button("Confirm: reject")!.hasAttribute("disabled")).toBe(true);
    await act(async () => { type(host.querySelector(".kg-lc-dialog textarea") as HTMLTextAreaElement, "We fix it ourselves."); });
    await act(async () => { button("Confirm: reject")!.click(); });
    expect(src.calls[1]).toEqual(["reject", { proposal: "pr-aaaaaaaaaaaa", reason: "We fix it ourselves." }]);
    expect(host.textContent).toContain("Rejected CC7 on alpha_silver, with your reason.");
  });

  it("undoes after its own dry run, with the dry run's token and notebooks", async () => {
    const src = engine();
    await act(async () => { root.render(<LifecycleTab source={src} />); });
    await act(async () => { button("Undo")!.click(); });
    expect(src.calls[1]).toEqual(["undo_preview", { change: "ev-cccccccccccc" }]);
    expect(host.textContent).toContain("This is the dry run of Undo: nothing is written until you confirm.");
    expect(host.textContent).toContain("no item is deleted or created");
    expect(host.querySelector(".kg-lc-diff")?.textContent).toBe("+import x");
    await act(async () => { button("Undo: write 1 notebook back")!.click(); });
    expect(src.calls[2]).toEqual(["undo_confirm", { token: "undo-xyz", names: ["alpha_silver"] }]);
    expect(host.textContent).toContain("Undo wrote the version from before the update back to alpha_silver.");
  });

  it("compares two versions the record names", async () => {
    const src = engine();
    await act(async () => { root.render(<LifecycleTab source={src} />); });
    expect(button("Compare")!.hasAttribute("disabled")).toBe(true);
    const [from, to] = Array.from(host.querySelectorAll("select")) as HTMLSelectElement[];
    await act(async () => { from.value = "v-222222222222"; from.dispatchEvent(new Event("change", { bubbles: true })); });
    await act(async () => { to.value = "v-111111111111"; to.dispatchEvent(new Event("change", { bubbles: true })); });
    await act(async () => { button("Compare")!.click(); });
    expect(src.calls[1]).toEqual(["versions", { a: "v-222222222222", b: "v-111111111111" }]);
    expect(host.textContent).toContain("Comparing versions changed nothing in Fabric.");
  });

  it("without the storage permission says the record is kept for this person and item only, with the steps", async () => {
    const session: LifecycleAnswer = {
      ...VIEW,
      where: { stored: "session", line: "this session only",
               words: ["Not kept in your Fabric: OneLake refused to list the lifecycle log (HTTP 403).",
                       "Krusgraph keeps this record in its server's memory for you and this item only; it is gone after two hours, or sooner if Krusgraph's server restarts."],
               consent: { error: "Keeping the record in the lakehouse needs the delegated permission Azure Storage: user_impersonation.",
                          hint: "An administrator grants the permission once (admin consent).", scope: "Azure Storage: user_impersonation",
                          kind: "consent", entra_steps: ["Entra admin centre → App registrations.", "API permissions → Azure Storage → user_impersonation."] } },
    };
    const src = engine({ view: () => session });
    await act(async () => { root.render(<LifecycleTab source={src} />); });
    expect(host.textContent).toContain("Kept for you and this item only, not in your Fabric");
    expect(host.textContent).toContain("for you and this item only; it is gone after two hours");
    const bar = host.querySelector("[aria-label='Keeping the record in your Fabric needs a permission']");
    expect(bar?.textContent).toContain("Azure Storage: user_impersonation");
    expect(host.querySelectorAll("ol[aria-label='Steps in Entra'] li").length).toBe(2);
  });

  it("says the engine's refusal with its hint, and writes nothing more", async () => {
    const { EngineCallError } = await import("./engineClient");
    const src = engine({ approve_preview: () => { throw new EngineCallError({ error: "Read the Lifecycle tab again.", kind: "stale", hint: "Choose Read again; nothing was written." }, 409); } });
    await act(async () => { root.render(<LifecycleTab source={src} />); });
    await act(async () => { button("Approve")!.click(); });
    expect(host.textContent).toContain("Read the Lifecycle tab again. Choose Read again; nothing was written.");
    expect(host.textContent).not.toContain("Approve: the dry run");
  });
});
