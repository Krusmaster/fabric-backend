/**
 * SWV1 (22 December 2026, experimental): the item's Clean up tab, the same view as /app's (fabric_backend/guided_cleanup.py,
 * POST /workload/v1/cleanup). It reads the item's own workspace, lists what runs there with no use Krusgraph can see
 * (the rule, the reason, the counted evidence, what it cannot see), and, when the engine allows switching, asks yes or
 * no per schedule. Dry run first (nothing written), then a typed confirm that sends only the requests the dry run
 * showed, then a receipt with Undo (its own dry run and typed confirm). A missing permission is said in plain words
 * with the documented call to copy. Nothing is deleted. The tab exists only when the engine's /access answer carries
 * `cleanup` (KRUSGRAPH_SWEEP on); otherwise the item is as before.
 */
import React, { createContext, useContext, useRef, useState } from "react";
import { Body1, Button, Caption1, Field, Input, MessageBar, MessageBarBody, Radio, RadioGroup, Subtitle2 } from "@fluentui/react-components";
import {
  CleanupAction, CleanupCard, CleanupConsent, CleanupDone, CleanupDry, CleanupRead, CleanupRow, READ_COSTS, TITLE,
  cardMeta, chosen, confirmLabel, typedOk,
} from "./cleanupWords";

export interface CleanupSource {
  /** One action of the tab on the item's own workspace; rejects with the engine's error (EngineCallError). */
  run: (action: CleanupAction, body?: Record<string, unknown>) => Promise<any>;
}

export const CleanupContext = createContext<CleanupSource | undefined>(undefined);

function Code(props: { label: string; call?: { method: string; url: string; body: string } | null; says?: string }) {
  if (!props.call) return null;
  return (
    <details className="kg-cu-code">
      <summary>{props.label}</summary>
      {props.says ? <Caption1 as="p" block>{props.says}</Caption1> : null}
      <pre tabIndex={0} aria-label={props.label}>{`${props.call.method} ${props.call.url}\n${props.call.body}`}</pre>
    </details>
  );
}

function Consent(props: { c: CleanupConsent }) {
  const c = props.c;
  return (
    <div className="kg-cu-consent" role="note">
      <Body1 as="p" block><strong>Missing permission:</strong> {c.says}</Body1>
      <Body1 as="p" block>What an administrator does: {c.admin}</Body1>
      {c.steps.length ? (
        <details className="kg-cu-code">
          <summary>The steps in Entra</summary>
          <ol>{c.steps.map((s, i) => <li key={i}>{s}</li>)}</ol>
        </details>
      ) : null}
      {c.manual ? <Body1 as="p" block><strong>Or yourself, now:</strong> {c.manual}</Body1> : null}
      <Code label="The documented call to copy" call={c.call} says={c.call_says} />
    </div>
  );
}

function Card(props: { c: CleanupCard; apply: boolean; yes: Record<string, boolean>; busy: boolean; onYes: (t: string, v: boolean) => void }) {
  const c = props.c;
  return (
    <li className="kg-cu-card" aria-labelledby={`kg-cu-c${c.rank}`}>
      <Subtitle2 as="h4" id={`kg-cu-c${c.rank}`}>{c.rank}. {c.title}</Subtitle2>
      <Caption1 as="p" block>{cardMeta(c)}</Caption1>
      <Body1 as="p" block><strong>Item:</strong> {c.item}</Body1>
      <Body1 as="p" block>{c.says}</Body1>
      <Body1 as="p" block><strong>Why:</strong> {c.why}</Body1>
      {c.evidence.length ? (
        <details className="kg-cu-code">
          <summary>What Krusgraph counted</summary>
          <ul>{c.evidence.map((e, i) => <li key={i}>{e}</li>)}</ul>
        </details>
      ) : null}
      <Body1 as="p" block><strong>Load:</strong> {c.load}</Body1>
      <Caption1 as="p" block>{c.money}</Caption1>
      {c.cannot_see.length ? (
        <details className="kg-cu-code">
          <summary>What Krusgraph cannot see here</summary>
          <ul>{c.cannot_see.map((e, i) => <li key={i}>{e}</li>)}</ul>
        </details>
      ) : null}
      <Body1 as="p" block><strong>Next:</strong> {c.next}</Body1>
      {props.apply && (c.schedules ?? []).map((s) => (
        <Field key={s.target} label={s.what} className="kg-cu-choice">
          <RadioGroup layout="horizontal" value={props.yes[s.target] ? "yes" : "no"} disabled={props.busy}
            onChange={(_, d) => props.onYes(s.target, d.value === "yes")}>
            <Radio value="no" label="No" />
            <Radio value="yes" label="Yes" />
          </RadioGroup>
        </Field>
      ))}
      {!props.apply && c.apply_off ? <Caption1 as="p" block>{c.apply_off}</Caption1> : null}
    </li>
  );
}

function Row(props: { r: CleanupRow }) {
  const r = props.r;
  return (
    <li className="kg-cu-row">
      <Subtitle2 as="h4">{r.item}</Subtitle2>
      {r.would ? <Body1 as="p" block>{r.would}</Body1> : null}
      {r.why ? <Body1 as="p" block>{r.why}</Body1> : null}
      {r.says ? <Body1 as="p" block>{r.says}</Body1> : null}
      {r.consent ? <Consent c={r.consent} /> : <Code label="The request Krusgraph would send" call={r.request} />}
      {r.needs && !r.consent ? <Caption1 as="p" block>Permission it needs: {r.needs}.</Caption1> : null}
      {r.keeps ? <Caption1 as="p" block>{r.keeps}</Caption1> : null}
    </li>
  );
}

/** The tab itself, given the engine's call. */
export function CleanupTab(props: { source: CleanupSource; apply: boolean }) {
  const src = props.source;
  const [read, setRead] = useState<CleanupRead | null>(null);
  const [yes, setYes] = useState<Record<string, boolean>>({});
  const [dry, setDry] = useState<CleanupDry | null>(null);
  const [done, setDone] = useState<CleanupDone | null>(null);
  const [typed, setTyped] = useState("");
  const [typedWrong, setTypedWrong] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string>();
  const [status, setStatus] = useState("");
  const dryHead = useRef<HTMLHeadingElement>(null);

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
  const focusDry = () => setTimeout(() => dryHead.current?.focus(), 0);

  const doRead = () => act(async () => {
    const got = (await src.run("read")) as CleanupRead;
    setRead(got);
    setYes({});
    setDry(null);
    setDone(null);
    setStatus(`Read ${got.cards.length} finding(s). ${got.writes}`);
  });
  const doDry = () => act(async () => {
    const got = (await src.run("dry_run", { targets: chosen(read, yes) })) as CleanupDry;
    setDry(got);
    setDone(null);
    setTyped("");
    setTypedWrong("");
    setStatus(got.writes);
    focusDry();
  });
  const doConfirm = (d: CleanupDry) => {
    if (!typedOk(typed, d.typed)) {
      setTypedWrong(`Type ${d.typed} to confirm. Nothing was sent.`);
      return Promise.resolve();
    }
    return act(async () => {
      let got: CleanupDone;
      try {
        got = await src.run(d.stage === "dry_run" ? "confirm" : "undo_confirm", { token: d.token, typed: typed.trim() });
      } catch (e: any) {
        if (e?.answer?.typed) { setTypedWrong(`Type ${e.answer.typed} to confirm. Nothing was sent.`); return; }
        throw e;
      }
      setDone(got);
      setDry(null);
      setStatus(got.writes);
    });
  };
  const doUndo = (receipt: string) => act(async () => {
    const got = (await src.run("undo_preview", { receipt })) as CleanupDry;
    setDry(got);
    setTyped("");
    setTypedWrong("");
    setStatus(got.writes);
    focusDry();
  });

  const picked = chosen(read, yes);
  return (
    <div className="krusgraph-view kg-cleanup" aria-labelledby="kg-cu-title">
      <Subtitle2 as="h2" id="kg-cu-title">{TITLE}</Subtitle2>
      {read ? <Caption1 as="p" block>{read.status}</Caption1> : null}
      <Body1 as="p" block role="note">{read?.never ?? "This view only switches a schedule off, and back on from its receipt. It deletes nothing."}</Body1>
      <Caption1 as="p" block>{READ_COSTS}</Caption1>
      <div className="kg-cu-actions">
        <Button disabled={busy} onClick={() => { void doRead(); }}>{read ? "Read again" : "Read this workspace"}</Button>
      </div>
      <p className="kg-cu-status" role="status" aria-live="polite">{status}</p>
      {problem && <MessageBar intent="error" layout="multiline"><MessageBarBody>{problem}</MessageBarBody></MessageBar>}

      {read && (
        <section className="kg-cu-part" aria-labelledby="kg-cu-found">
          <Subtitle2 as="h3" id="kg-cu-found">What runs with no use in {read.workspace}</Subtitle2>
          <Caption1 as="p" block>{read.read}</Caption1>
          {read.ranking ? <Caption1 as="p" block>{read.ranking}</Caption1> : null}
          {read.cards.length === 0 ? <Body1 as="p" block>{read.empty}</Body1> : (
            <ol className="kg-cu-plain">
              {read.cards.map((c) => (
                <Card key={c.rank} c={c} apply={props.apply && read.apply} yes={yes} busy={busy}
                  onYes={(t, v) => setYes({ ...yes, [t]: v })} />
              ))}
            </ol>
          )}
          {read.cannot_see.length ? (
            <details className="kg-cu-code">
              <summary>What this read cannot see</summary>
              <ul>{read.cannot_see.map((e, i) => <li key={i}>{e}</li>)}</ul>
            </details>
          ) : null}
          {props.apply && read.apply && read.choose ? (
            <>
              <Caption1 as="p" block>{read.choose}</Caption1>
              <div className="kg-cu-actions">
                <Button appearance="primary" disabled={busy || picked.length === 0} onClick={() => { void doDry(); }}>
                  Dry run: what would change
                </Button>
              </div>
            </>
          ) : null}
        </section>
      )}

      {dry && (
        <section className="kg-cu-part kg-cu-dry" aria-labelledby="kg-cu-dry">
          <h3 className="kg-cu-h" id="kg-cu-dry" tabIndex={-1} ref={dryHead}>
            {dry.stage === "dry_run" ? "Dry run: switching off" : "Undo: dry run"}
          </h3>
          <Caption1 as="p" block>{dry.writes}</Caption1>
          <ol className="kg-cu-plain">{dry.rows.map((r) => <Row key={r.target} r={r} />)}</ol>
          {dry.token ? (
            <div className="kg-cu-typed">
              <Field label={`Type ${dry.typed} to confirm`} hint={dry.confirm_says}
                validationMessage={typedWrong || undefined} validationState={typedWrong ? "error" : "none"}>
                <Input value={typed} disabled={busy} autoComplete="off" spellCheck={false}
                  onChange={(_, d) => { setTyped(d.value); setTypedWrong(""); }} />
              </Field>
              <div className="kg-cu-actions">
                <Button appearance="primary" disabled={busy} onClick={() => { void doConfirm(dry); }}>{confirmLabel(dry)}</Button>
                <Button disabled={busy} onClick={() => { setDry(null); setStatus("Cancelled. Nothing was sent."); }}>Cancel</Button>
              </div>
            </div>
          ) : <Body1 as="p" block>{dry.nothing}</Body1>}
        </section>
      )}

      {done && (
        <section className="kg-cu-part" aria-labelledby="kg-cu-done">
          <Subtitle2 as="h3" id="kg-cu-done">{done.stage === "receipt" ? "Receipt" : "Undone"}</Subtitle2>
          <Body1 as="p" block>{done.writes}</Body1>
          <ol className="kg-cu-plain">
            {(done.receipts ?? []).map((r) => (
              <li key={r.receipt} className="kg-cu-row">
                <Subtitle2 as="h4">{r.action === "switch_off" ? "Switched off" : "Switched on"}: {r.item}</Subtitle2>
                <Body1 as="p" block>{r.what}</Body1>
                <Caption1 as="p" block>{r.at} · {r.by} · {r.read_back}</Caption1>
                <details className="kg-cu-code">
                  <summary>The schedule before and after</summary>
                  <pre tabIndex={0} aria-label="Before">{`Before:\n${r.previous}`}</pre>
                  <pre tabIndex={0} aria-label="After">{`After:\n${r.after}`}</pre>
                </details>
                {r.undo ? (
                  <div className="kg-cu-actions">
                    <Button disabled={busy} onClick={() => { void doUndo(r.receipt); }}>Undo: switch it back on</Button>
                  </div>
                ) : null}
              </li>
            ))}
            {done.rows.filter((r) => r.status !== "done").map((r) => <Row key={r.target} r={r} />)}
          </ol>
          {done.receipt_markdown ? (
            <details className="kg-cu-code">
              <summary>The receipt as a Markdown row, to keep</summary>
              <pre tabIndex={0} aria-label="The receipt as Markdown">{done.receipt_markdown}</pre>
            </details>
          ) : null}
          {done.keep ? <Caption1 as="p" block>{done.keep}</Caption1> : null}
        </section>
      )}
    </div>
  );
}

/** The tab where the editor provides the call; nothing otherwise. */
export function CleanupPanel(props: { apply: boolean }) {
  const src = useContext(CleanupContext);
  if (!src) return null;
  return <CleanupTab source={src} apply={props.apply} />;
}
