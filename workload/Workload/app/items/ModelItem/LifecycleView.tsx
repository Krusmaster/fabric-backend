/**
 * LC3 (21 December 2026): the item's Lifecycle tab, next to the Data product page (docs/LIFECYCLE-DESIGN.md section 6,
 * docs/PIPELINE-CARE.md "The Lifecycle view"). It shows the same record /app's Lifecycle view writes, in five parts:
 * where it is kept, the proposals over time, Approve / Reject / Undo, the versions, and the audit log.
 *
 * Every answer is the engine's (POST /workload/v1/lifecycle): the tab says what the rules found and what the record
 * holds, and decides nothing itself. Nothing is written before a confirm:
 *   Approve  the update's dry run first (what would be written, item by item), then a reason (required) and Confirm;
 *            then each item in the dry run's order, one at a time
 *   Reject   a reason (required) and Confirm; the proposal stays out until its evidence changes
 *   Undo     its own dry run (each notebook against Fabric now), then Confirm; notebooks only, nothing deleted
 * Without the Azure Storage permission the tab says the record is kept for this person and item only, with the
 * permission and the Entra steps, the way the item says every missing permission (JobsViews.JobsBlocked).
 *
 * Phone first: one column, each proposal and each log entry its own block; no table to scroll sideways.
 * The editor provides the call through LifecycleContext; where nothing provides it the tab shows nothing.
 */
import React, { createContext, useContext, useEffect, useState } from "react";
import { Badge, Body1, Button, Caption1, MessageBar, MessageBarBody, Subtitle2, Textarea } from "@fluentui/react-components";
import {
  ApproveDryRun, LifecycleAction, LifecycleAnswer, LifecycleConsent, LifecycleWhere, NOTHING_UNTIL_CONFIRM, NotebookDiff,
  ProposalRow, REASON_NEEDED, UndoDryRun, VersionsAnswer, approveNames, canCompare, countsLine, decidedLine, hasReason,
  logLine, proposalLine, undoButton, whereHeadline,
} from "./lifecycleWords";

export interface LifecycleSource {
  /** One action of the tab; rejects with the engine's error (EngineCallError). */
  run: (action: LifecycleAction, body?: Record<string, unknown>) => Promise<any>;
  /** between two reads of an item being written (tests pass 0) */
  pollMs?: number;
}

export const LifecycleContext = createContext<LifecycleSource | undefined>(undefined);

const STATE_COLOR: Record<string, "informative" | "success" | "danger" | "subtle"> = {
  open: "informative", approved: "success", rejected: "danger", undone: "subtle",
};

function Steps(props: { items?: string[]; label: string }) {
  if (!props.items?.length) return null;
  return <ol className="krusgraph-steps" aria-label={props.label}>{props.items.map((s) => <li key={s}>{s}</li>)}</ol>;
}

/** Without the Azure Storage permission: why, which permission, the Entra steps; the session-only record said plainly. */
export function StorageConsent(props: { consent: LifecycleConsent }) {
  const c = props.consent;
  return (
    <MessageBar intent="warning" layout="multiline" aria-label="Keeping the record in your Fabric needs a permission">
      <MessageBarBody>
        <div>{c.error}</div>
        <div>Permission: <code>{c.scope}</code></div>
        {c.hint && <div>{c.hint}</div>}
        <Steps items={c.entra_steps} label="Steps in Entra" />
      </MessageBarBody>
    </MessageBar>
  );
}

export function WherePart(props: { where: LifecycleWhere }) {
  const w = props.where;
  return (
    <section className="kg-lc-part" aria-labelledby="kg-lc-where">
      <Subtitle2 as="h3" id="kg-lc-where">Where the record is kept</Subtitle2>
      <Body1 as="p" block data-stored={w.stored}>{whereHeadline(w)}</Body1>
      {w.words.map((x) => <Caption1 as="p" block key={x}>{x}</Caption1>)}
      {w.old && <Caption1 as="p" block data-lc="old-key">{w.old}</Caption1>}
      {w.consent && <StorageConsent consent={w.consent} />}
    </section>
  );
}

function Diffs(props: { rows: NotebookDiff[] }) {
  return (
    <ul className="kg-lc-plain">
      {props.rows.map((n) => (
        <li key={n.name} data-diff-state={n.state}>
          <Caption1 as="p" block>{n.words}</Caption1>
          {n.changed_since && <Caption1 as="p" block>{n.changed_since}</Caption1>}
          {n.diff && <pre className="krusgraph-code kg-lc-diff" aria-label={`The change of ${n.name}`}>{n.diff}</pre>}
          {n.cut && <Caption1 as="p" block>{n.cut}</Caption1>}
        </li>
      ))}
    </ul>
  );
}

function Reason(props: { value: string; onChange: (v: string) => void; label: string; required?: boolean; busy?: boolean }) {
  return (
    <label className="kg-lc-reason">
      <Caption1>{props.label}{props.required ? " (required)" : " (optional)"}</Caption1>
      <Textarea value={props.value} disabled={props.busy} resize="vertical" aria-required={props.required ? "true" : "false"}
        onChange={(_, d) => props.onChange(d.value)} />
      {props.required && !hasReason(props.value) && <Caption1 as="p" block>{REASON_NEEDED}</Caption1>}
    </label>
  );
}

function Proposal(props: { p: ProposalRow; canApprove: boolean; busy: boolean; onApprove: () => void; onReject: () => void; onUndo: () => void }) {
  const p = props.p;
  return (
    <li className="kg-lc-proposal" data-state={p.state} aria-label={proposalLine(p)}>
      <div className="kg-lc-head">
        <strong>{p.rule}</strong> <span>{p.class}</span> <span>{p.object}</span>{" "}
        <Badge appearance="tint" color={STATE_COLOR[p.state] ?? "subtle"}>{p.state_words}</Badge>
        {p.severity_words && <Caption1> · {p.severity_words}</Caption1>}
      </div>
      <Body1 as="p" block>{p.what}</Body1>
      {p.fabric_says && <Caption1 as="p" block>Fabric says: <code>{p.fabric_says}</code></Caption1>}
      {p.fix_words && <Caption1 as="p" block>Fix: {p.fix_words}</Caption1>}
      <Caption1 as="p" block>Evidence {p.evidence}{p.policy ? ` · ${p.policy}` : ""}</Caption1>
      {p.note && <Caption1 as="p" block>{p.note}</Caption1>}
      {decidedLine(p) && <Caption1 as="p" block>{p.state_words} {decidedLine(p)}</Caption1>}
      {p.held?.length ? <Caption1 as="p" block>{p.held.join(" ")}</Caption1> : null}
      <div className="kg-lc-actions">
        {p.can.includes("approve") && props.canApprove && <Button size="small" appearance="primary" disabled={props.busy} onClick={props.onApprove}>Approve…</Button>}
        {p.can.includes("reject") && <Button size="small" disabled={props.busy} onClick={props.onReject}>Reject…</Button>}
        {p.can.includes("undo") && p.change && <Button size="small" disabled={props.busy} onClick={props.onUndo}>Undo…</Button>}
      </div>
    </li>
  );
}

type Dialog =
  | { kind: "approve"; dry: ApproveDryRun; reason: string; progress: string[] }
  | { kind: "reject"; p: ProposalRow; reason: string }
  | { kind: "undo"; dry: UndoDryRun; reason: string };

/** The tab itself, given the engine's call. */
export function LifecycleTab(props: { source: LifecycleSource; first?: LifecycleAnswer }) {
  const src = props.source;
  const [answer, setAnswer] = useState<LifecycleAnswer | undefined>(props.first);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string>();
  const [dialog, setDialog] = useState<Dialog>();
  const [pick, setPick] = useState<{ a?: string; b?: string }>({});
  const [compared, setCompared] = useState<VersionsAnswer>();
  const [done, setDone] = useState<string>();

  const act = async (fn: () => Promise<void>): Promise<void> => {
    setBusy(true);
    setProblem(undefined);
    try {
      await fn();
    } catch (e: any) {
      const a = e?.answer ?? {};
      setProblem([a.error ?? String(e?.message ?? e), a.hint].filter(Boolean).join(" "));
    } finally {
      setBusy(false);
    }
  };
  const read = (): Promise<void> => act(async () => { setAnswer(await src.run("view")); setDialog(undefined); setCompared(undefined); });
  const sleep = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));

  const startApprove = (): Promise<void> => act(async () => {
    const dry = (await src.run("approve_preview")) as ApproveDryRun;
    setDone(undefined);
    setDialog({ kind: "approve", dry, reason: "", progress: [] });
  });
  const confirmApprove = (d: Extract<Dialog, { kind: "approve" }>): Promise<void> => act(async () => {
    const got = await src.run("approve_confirm", { token: d.dry.token, names: approveNames(d.dry), reason: d.reason.trim() });
    const lines: string[] = [];
    for (const it of got.items as { kind: string; name: string }[]) {
      lines.push(`Writing ${it.name}…`);
      setDialog({ ...d, progress: [...lines] });
      const op = await src.run("approve_item", { run: got.run, kind: it.kind });
      let st: any = { status: "running" };
      for (let i = 0; i < 2000 && st.status !== "done" && st.status !== "lost"; i++) {
        if (i) await sleep(src.pollMs ?? 2000);
        st = await src.run("approve_state", { operation_id: op.operation_id });
      }
      lines[lines.length - 1] = `${it.name}: ${st.item?.badge ?? st.status}${st.item?.words ? ` (${st.item.words})` : ""}`;
      setDialog({ ...d, progress: [...lines] });
    }
    const where = got.lifecycle?.line ? ` The approval is recorded in ${got.lifecycle.line}.` : "";
    setDone(`Approved, with your reason.${where}`);
    setAnswer(await src.run("view"));
    setDialog(undefined);
  });
  const confirmReject = (d: Extract<Dialog, { kind: "reject" }>): Promise<void> => act(async () => {
    const got = await src.run("reject", { proposal: d.p.id, reason: d.reason.trim() });
    setAnswer(got);
    setDone(got.done);
    setDialog(undefined);
  });
  const startUndo = (p: ProposalRow): Promise<void> => act(async () => {
    const dry = (await src.run("undo_preview", { change: p.change })) as UndoDryRun;
    setDone(undefined);
    setDialog({ kind: "undo", dry, reason: "" });
  });
  const confirmUndo = (d: Extract<Dialog, { kind: "undo" }>): Promise<void> => act(async () => {
    const got = await src.run("undo_confirm", { token: d.dry.token, names: d.dry.items, ...(hasReason(d.reason) ? { reason: d.reason.trim() } : {}) });
    setAnswer(got);
    setDone(got.done);
    setDialog(undefined);
  });
  const compare = (): Promise<void> => act(async () => { setCompared(await src.run("versions", { a: pick.a, b: pick.b })); });
  // the tab reads the record when it opens (reading writes nothing); Read again reads it once more
  useEffect(() => { if (!props.first) void read(); }, []);   // eslint-disable-line react-hooks/exhaustive-deps

  const a = answer;
  return (
    <div className="krusgraph-view kg-lifecycle" aria-labelledby="kg-lc-title">
      <Subtitle2 as="h2" id="kg-lc-title">Lifecycle{a ? `: ${a.product.name}` : ""}</Subtitle2>
      <Caption1 as="p" block role="note">{a?.header ?? NOTHING_UNTIL_CONFIRM}</Caption1>
      {a && <Caption1 as="p" block>{a.title} · {countsLine(a.counts)}{a.report?.say ? ` · ${a.report.say}` : ""}</Caption1>}
      <div className="kg-lc-actions">
        <Button size="small" disabled={busy} onClick={() => { void read(); }}>{a ? "Read again" : "Read the record"}</Button>
      </div>
      {problem && <MessageBar intent="error" layout="multiline"><MessageBarBody>{problem}</MessageBarBody></MessageBar>}
      {done && <Caption1 as="p" block role="status">{done}</Caption1>}
      {!a ? null : (
        <>
          <WherePart where={a.where} />

          {dialog?.kind === "approve" && (
            <section className="kg-lc-part kg-lc-dialog" aria-label="Approve: the dry run">
              <Subtitle2 as="h3">Approve: the dry run</Subtitle2>
              <Caption1 as="p" block>{dialog.dry.header ?? NOTHING_UNTIL_CONFIRM}</Caption1>
              <Body1 as="p" block>{dialog.dry.say}</Body1>
              {dialog.dry.care && (
                <>
                  <Caption1 as="p" block>{dialog.dry.care.title}</Caption1>
                  <ul className="kg-lc-plain">{dialog.dry.care.lines.map((x) => <li key={x}>{x}</li>)}</ul>
                  {dialog.dry.care.also && <Caption1 as="p" block>{dialog.dry.care.also}</Caption1>}
                  {dialog.dry.care.record && <Caption1 as="p" block>{dialog.dry.care.record}</Caption1>}
                </>
              )}
              <ul className="kg-lc-plain" aria-label="Each item of the dry run">
                {dialog.dry.items.map((x) => <li key={`${x.kind}-${x.name}`}><strong>{x.name}</strong>{x.badge ? ` · ${x.badge}` : ""}{x.words ? `: ${x.words}` : ""}</li>)}
              </ul>
              {approveNames(dialog.dry).length > 0 && <Caption1 as="p" block>Confirm writes: {approveNames(dialog.dry).join(", ")}.</Caption1>}
              <Reason value={dialog.reason} required busy={busy} label="Why you approve it"
                onChange={(v) => setDialog({ ...dialog, reason: v })} />
              {dialog.progress.length > 0 && <ul className="kg-lc-plain" role="status">{dialog.progress.map((x) => <li key={x}>{x}</li>)}</ul>}
              <div className="kg-lc-actions">
                <Button appearance="primary" disabled={busy || !hasReason(dialog.reason) || approveNames(dialog.dry).length === 0}
                  onClick={() => { void confirmApprove(dialog); }}>Confirm and write</Button>
                <Button disabled={busy} onClick={() => setDialog(undefined)}>Cancel</Button>
              </div>
            </section>
          )}
          {dialog?.kind === "reject" && (
            <section className="kg-lc-part kg-lc-dialog" aria-label="Reject">
              <Subtitle2 as="h3">Reject {dialog.p.rule} on {dialog.p.object}</Subtitle2>
              <Caption1 as="p" block>It stays out of the proposals until its evidence changes. Only your reason is written, to the record.</Caption1>
              <Reason value={dialog.reason} required busy={busy} label="Why you reject it" onChange={(v) => setDialog({ ...dialog, reason: v })} />
              <div className="kg-lc-actions">
                <Button appearance="primary" disabled={busy || !hasReason(dialog.reason)} onClick={() => { void confirmReject(dialog); }}>Confirm: reject</Button>
                <Button disabled={busy} onClick={() => setDialog(undefined)}>Cancel</Button>
              </div>
            </section>
          )}
          {dialog?.kind === "undo" && (
            <section className="kg-lc-part kg-lc-dialog" aria-label="Undo: the dry run">
              <Subtitle2 as="h3">Undo: the dry run</Subtitle2>
              <Caption1 as="p" block>{dialog.dry.note}</Caption1>
              <Body1 as="p" block>{dialog.dry.say}</Body1>
              <Diffs rows={dialog.dry.notebooks} />
              <Reason value={dialog.reason} busy={busy} label="Why you undo it" onChange={(v) => setDialog({ ...dialog, reason: v })} />
              <div className="kg-lc-actions">
                <Button appearance="primary" disabled={busy || !dialog.dry.token || dialog.dry.items.length === 0}
                  onClick={() => { void confirmUndo(dialog); }}>{undoButton(dialog.dry)}</Button>
                <Button disabled={busy} onClick={() => setDialog(undefined)}>Cancel</Button>
              </div>
            </section>
          )}

          <section className="kg-lc-part" aria-labelledby="kg-lc-proposals">
            <Subtitle2 as="h3" id="kg-lc-proposals">Proposals over time</Subtitle2>
            {a.approve_words && <Caption1 as="p" block>{a.approve_words}</Caption1>}
            {a.proposals.length === 0 ? <Caption1 as="p" block>No proposal: the rules found nothing to change, and the record holds no decision yet.</Caption1> : (
              <ul className="kg-lc-plain">
                {a.proposals.map((p) => (
                  <Proposal key={p.id} p={p} canApprove={!!a.can_approve} busy={busy || !!dialog}
                    onApprove={() => { void startApprove(); }}
                    onReject={() => { setDone(undefined); setDialog({ kind: "reject", p, reason: "" }); }}
                    onUndo={() => { void startUndo(p); }} />
                ))}
              </ul>
            )}
          </section>

          <section className="kg-lc-part" aria-labelledby="kg-lc-versions">
            <Subtitle2 as="h3" id="kg-lc-versions">Versions</Subtitle2>
            {a.versions.length < 2 ? <Caption1 as="p" block>No two versions yet: each approval keeps the notebooks' code before and after it.</Caption1> : (
              <>
                <div className="kg-lc-pick">
                  {(["a", "b"] as const).map((k) => (
                    <label key={k}>
                      <Caption1>{k === "a" ? "From" : "To"}</Caption1>
                      <select aria-label={k === "a" ? "From version" : "To version"} value={pick[k] ?? ""} disabled={busy}
                        onChange={(e) => setPick({ ...pick, [k]: e.target.value || undefined })}>
                        <option value="">Choose a version</option>
                        {a.versions.map((v) => <option key={v.id} value={v.id}>{v.label}</option>)}
                      </select>
                    </label>
                  ))}
                </div>
                <Button size="small" disabled={busy || !canCompare(pick.a, pick.b)} onClick={() => { void compare(); }}>Compare</Button>
                {compared && (
                  <>
                    <Caption1 as="p" block>From {compared.from} to {compared.to}. {compared.note}</Caption1>
                    <Diffs rows={compared.notebooks} />
                  </>
                )}
              </>
            )}
          </section>

          <section className="kg-lc-part" aria-labelledby="kg-lc-log">
            <Subtitle2 as="h3" id="kg-lc-log">Audit log</Subtitle2>
            {a.log.length === 0 ? <Caption1 as="p" block>Nothing decided yet.</Caption1> : (
              <ol className="kg-lc-plain" aria-label="Audit log, newest first">
                {a.log.map((r) => <li key={r.id} data-kind={r.kind}><Caption1>{logLine(r)}</Caption1></li>)}
              </ol>
            )}
          </section>
          <Caption1 as="p" block>{a.note}</Caption1>
        </>
      )}
    </div>
  );
}

/** The tab where the editor provides the call; nothing otherwise. */
export function LifecyclePanel(props: { first?: LifecycleAnswer }) {
  const src = useContext(LifecycleContext);
  if (!src) return null;
  return <LifecycleTab source={src} first={props.first} />;
}
