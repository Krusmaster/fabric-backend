// @vitest-environment jsdom
// SWV1: the item's Clean up tab (CleanupView.tsx, cleanupWords.ts). It shows the engine's findings (the reason, the
// counted evidence, what Krusgraph cannot see), asks yes or no per schedule only when switching is allowed, runs the dry
// run with the schedules answered Yes, sends the confirm only with the typed words and the dry run's own token, and offers
// Undo from the receipt. A missing permission is shown in plain words with the documented call to copy.
import React from "react";
import { createRoot, Root } from "react-dom/client";
import { act } from "react-dom/test-utils";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CleanupContext, CleanupPanel, CleanupTab } from "./CleanupView";
import { CleanupDone, CleanupDry, CleanupRead, chosen, confirmLabel, typedOk } from "./cleanupWords";
import { flowSteps } from "./stepWords";

const NB = "bbbbbbbb-0000-0000-0000-000000000001/dddddddd-0000-0000-0000-000000000001";
const SM = "cccccccc-0000-0000-0000-000000000003/refresh";
const NEVER = "This view only switches a schedule off, and back on from its receipt. It deletes nothing: no schedule, no item, no data.";
const READ: CleanupRead = {
  workspace: "alpha_ws", read: "REST reads as you.", ranking: "By evidence class.", cannot_see: ["Who reads the report."],
  not_read: [], not_checked: [], apply: true, never: NEVER, status: "Experimental.", writes: "Nothing was written: reading changes nothing.",
  choose: "For each schedule, answer yes or no.",
  cards: [
    { rank: 1, rule: "R3", title: "Schedule that runs for nothing downstream", class: "B", basis: "An indication.", item: "load_orders (Notebook)",
      says: "load_orders runs daily.", why: "An enabled schedule with runs and nothing that reads its output.", evidence: ["Writes to: alpha_lh"],
      load: "About 800 minutes of run time per 30 days.", money: "Krusgraph does not turn this into money.", cannot_see: ["Readers outside Fabric."],
      next: "Switch the schedule off, or keep it.", schedules: [{ target: NB, what: "Switch off its schedule (Daily, 02:00)?" }] },
    { rank: 2, rule: "R2", title: "Semantic model refreshed with no use", class: "B", basis: "An indication.", item: "alpha_model (SemanticModel)",
      says: "alpha_model refreshes daily.", why: "Refreshes with no report views.", evidence: [], load: "About 60 minutes per 30 days.",
      money: "Krusgraph does not turn this into money.", cannot_see: [], next: "Switch the refresh off.",
      schedules: [{ target: SM, what: "Switch off its scheduled refresh?" }] },
    { rank: 3, rule: "R1", title: "Background load with no users", class: "A", basis: "Counted from the reads.", item: "alpha_lh (Lakehouse)",
      says: "48 statements a day.", why: "Statements around the clock.", evidence: [], load: "About 5 minutes per 30 days.",
      money: "Krusgraph does not turn this into money.", cannot_see: [], next: "Find who runs them." },
  ],
};
const DRY: CleanupDry = {
  stage: "dry_run", writes: "Nothing was written: this is a dry run.", never: NEVER, token: "tok-1", typed: "switch off", count: 1,
  confirm_says: "Type switch off to send the 1 request(s) above, exactly as shown.",
  rows: [
    { target: NB, item: "load_orders (Notebook)", status: "ready", would: "Switch this schedule off: enabled true -> false.",
      request: { method: "PATCH", url: "https://api.fabric.microsoft.com/v1/workspaces/w/items/i/jobs/RunNotebook/schedules/s", body: '{"enabled": false}' } },
    { target: SM, item: "alpha_model (SemanticModel)", status: "consent", would: "Switch its scheduled refresh off.",
      consent: { scope: "Dataset.ReadWrite.All", says: "Your sign-in does not carry Dataset.ReadWrite.All, the permission this change needs.",
        admin: "An administrator adds the delegated permission.", steps: ["Entra admin center > App registrations > the workload app > API permissions."],
        manual: "In Fabric: the model's settings > Scheduled refresh > Off.", call_says: "The documented call, to copy:",
        call: { method: "PATCH", url: "https://api.powerbi.com/v1.0/myorg/groups/w/datasets/m/refreshSchedule", body: '{"value": {"enabled": false}}' } } },
  ],
};
const DONE: CleanupDone = {
  stage: "receipt", writes: "1 schedule(s) changed; each has a receipt below.", sent: 1, never: NEVER, rows: [],
  receipts: [{ receipt: "rc-1", action: "switch_off", item: "load_orders (Notebook)", target: NB, at: "2026-12-22T10:00:00Z", by: "Robin Sample",
    what: "Switched off.", previous: '{"enabled": true}', after: '{"enabled": false}', verified: true, read_back: "Read back: as expected.", undo: true }],
  receipt_markdown: "| at | by | switch_off |", keep: "Keep the receipt.",
};
const UNDO: CleanupDry = { ...DRY, stage: "undo_preview", token: "tok-2", typed: "switch on", rows: [DRY.rows[0]] };
const UNDONE: CleanupDone = { ...DONE, stage: "undone", receipts: [{ ...DONE.receipts![0], receipt: "rc-2", action: "switch_on", undo: false }] };

describe("cleanupWords", () => {
  it("takes the typed words case and spaces aside, and only the schedules answered Yes", () => {
    expect(typedOk("  Switch   OFF ", "switch off")).toBe(true);
    expect(typedOk("switch on", "switch off")).toBe(false);
    expect(typedOk("switch off", undefined)).toBe(false);
    expect(chosen(READ, { [SM]: true, [NB]: false })).toEqual([SM]);
    expect(chosen(READ, { [SM]: true, [NB]: true })).toEqual([NB, SM]);
    expect(chosen(null, { [NB]: true })).toEqual([]);
    expect(confirmLabel(DRY)).toBe("Switch off 1 schedule(s)");
    expect(confirmLabel(UNDO)).toBe("Switch on 1 schedule(s)");
  });

  it("is outside the five steps", () => {
    expect(flowSteps("cleanup", { review: true, preview: true, built: true }).some((x) => x.state === "now")).toBe(false);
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
const click = async (el: Element | undefined) => { await act(async () => { (el as HTMLElement).click(); }); };

function type(el: HTMLInputElement, value: string) {
  const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")!.set!;
  set.call(el, value);
  el.dispatchEvent(new Event("input", { bubbles: true }));
}

function engine(over: Record<string, (body: any) => any> = {}) {
  const calls: [string, any][] = [];
  const run = vi.fn(async (action: string, body: any = {}) => {
    calls.push([action, body]);
    if (over[action]) return over[action](body);
    if (action === "read") return READ;
    if (action === "dry_run") return DRY;
    if (action === "confirm") return DONE;
    if (action === "undo_preview") return UNDO;
    if (action === "undo_confirm") return UNDONE;
    throw new Error(action);
  });
  return { run, calls };
}

async function readAndYes(src: ReturnType<typeof engine>, apply = true) {
  await act(async () => { root.render(<CleanupTab source={src} apply={apply} />); });
  expect(src.calls).toEqual([]);                                         // opening the tab reads nothing on its own
  await click(button("Read this workspace"));
}

describe("CleanupTab", () => {
  it("shows each finding with its reason, load and evidence, and says it deletes nothing", async () => {
    const src = engine();
    await readAndYes(src);
    const text = host.textContent ?? "";
    expect(src.calls).toEqual([["read", {}]]);
    expect(text).toContain("1. Schedule that runs for nothing downstream");
    expect(text).toContain("An enabled schedule with runs and nothing that reads its output.");
    expect(text).toContain("About 800 minutes of run time per 30 days.");
    expect(text).toContain("What Krusgraph counted");
    expect(text).toContain("It deletes nothing");
    expect(text).not.toMatch(/cost_sweep|sweep_apply/);
    expect(host.querySelectorAll('input[type="radio"]').length).toBe(4);   // No and Yes for each of the two schedules
    expect(button("Dry run")!.disabled).toBe(true);                         // nothing answered Yes yet
  });

  it("without switching allowed there is no yes or no and no dry run", async () => {
    const src = engine({ read: () => ({ ...READ, apply: false, choose: undefined,
      cards: READ.cards.map((c) => ({ ...c, schedules: c.schedules ? ([] as { target: string; what: string }[]) : undefined, apply_off: c.schedules ? "Switching is off here." : undefined })) }) });
    await readAndYes(src, false);
    expect(host.querySelectorAll('input[type="radio"]').length).toBe(0);
    expect(button("Dry run")).toBeUndefined();
    expect(host.textContent).toContain("Switching is off here.");
  });

  it("dry-runs only the schedules answered Yes, shows the request and the missing permission with its call", async () => {
    const src = engine();
    await readAndYes(src);
    const yes = Array.from(host.querySelectorAll('input[type="radio"][value="yes"]')) as HTMLInputElement[];
    await click(yes[0]);
    await click(button("Dry run"));
    expect(src.calls[1]).toEqual(["dry_run", { targets: [NB] }]);
    const text = host.textContent ?? "";
    expect(text).toContain("Nothing was written: this is a dry run.");
    expect(text).toContain("Missing permission:");
    expect(text).toContain("Your sign-in does not carry Dataset.ReadWrite.All");
    expect(text).toContain("The documented call to copy");
    expect(text).toContain("PATCH https://api.powerbi.com/v1.0/myorg/groups/w/datasets/m/refreshSchedule");
    expect(text).toContain("In Fabric: the model's settings > Scheduled refresh > Off.");
    expect(document.activeElement?.textContent).toBe("Dry run: switching off");
  });

  it("confirms only with the typed words and the dry run's token, then offers Undo from the receipt", async () => {
    const src = engine();
    await readAndYes(src);
    await click(host.querySelector('input[type="radio"][value="yes"]')!);
    await click(button("Dry run"));
    const box = host.querySelector(".kg-cu-typed input") as HTMLInputElement;
    await act(async () => { type(box, "yes"); });
    await click(button("Switch off 1 schedule(s)"));
    expect(src.calls.map((c) => c[0])).toEqual(["read", "dry_run"]);         // a wrong word sends nothing
    expect(host.textContent).toContain("Type switch off to confirm. Nothing was sent.");
    await act(async () => { type(box, " Switch OFF "); });
    await click(button("Switch off 1 schedule(s)"));
    expect(src.calls[2]).toEqual(["confirm", { token: "tok-1", typed: "Switch OFF" }]);
    const text = host.textContent ?? "";
    expect(text).toContain("Switched off: load_orders (Notebook)");
    expect(text).toContain("Read back: as expected.");
    expect(text).toContain("The receipt as a Markdown row, to keep");
    await click(button("Undo: switch it back on"));
    expect(src.calls[3]).toEqual(["undo_preview", { receipt: "rc-1" }]);
    expect(host.textContent).toContain("Undo: dry run");
    await act(async () => { type(host.querySelector(".kg-cu-typed input") as HTMLInputElement, "switch on"); });
    await click(button("Switch on 1 schedule(s)"));
    expect(src.calls[4]).toEqual(["undo_confirm", { token: "tok-2", typed: "switch on" }]);
    expect(host.textContent).toContain("Switched on: load_orders (Notebook)");
    expect(button("Undo: switch it back on")).toBeUndefined();
  });

  it("says the engine's refusal of the typed words without losing the dry run", async () => {
    const src = engine({ confirm: () => { throw Object.assign(new Error("400"), { answer: { error: "Type switch off to confirm.", kind: "bad_request", typed: "switch off" } }); } });
    await readAndYes(src);
    await click(host.querySelector('input[type="radio"][value="yes"]')!);
    await click(button("Dry run"));
    await act(async () => { type(host.querySelector(".kg-cu-typed input") as HTMLInputElement, "switch off"); });
    await click(button("Switch off 1 schedule(s)"));
    expect(host.textContent).toContain("Type switch off to confirm. Nothing was sent.");
    expect(button("Switch off 1 schedule(s)")).toBeDefined();
  });
});

describe("CleanupPanel", () => {
  it("is nothing without the editor's call", async () => {
    await act(async () => { root.render(<CleanupPanel apply />); });
    expect(host.innerHTML).toBe("");
    const src = engine();
    await act(async () => { root.render(<CleanupContext.Provider value={src}><CleanupPanel apply /></CleanupContext.Provider>); });
    expect(host.textContent).toContain("Clean up: what runs with no use");
  });
});
