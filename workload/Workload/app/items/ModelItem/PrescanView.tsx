/**
 * 2026-12-23, round PRESCAN1 (round 1): the first screen "Suggested data products" of an item without a source, from the
 * names pass over the item's own workspace (POST /workload/v1/scan, fabric_backend/prescan.py).
 *
 * Shown only while the engine's /access answer carries `prescan` (KRUSGRAPH_PRESCAN on) and the item has no source yet;
 * otherwise the editor is as before. On open it shows the saved scan.json for the sources this sign-in can list (the
 * engine checks), then reads the names again with a visible line and a Stop. Plan this hands one card to the existing
 * plan flow (the source, its schema and the suggestion ticked). Counting never starts here.
 * Opening the item never writes without a click (UX1b): the pass read on open is kept in memory only; scan.json is saved
 * with the person's Plan this, or after their Read more.
 */
import React, { useEffect, useRef, useState } from "react";
import { Body1, Button, Caption1, MessageBar, MessageBarBody, Spinner, Subtitle2 } from "@fluentui/react-components";
import type { ScanFile, ScanSuggestion } from "./ModelItemDefinition";
import type { ScanAnswer } from "./engineClient";
import {
  CHOOSE_YOURSELF, NAMES_ONLY, NOTHING_RUNS, READING_LINE, STOPPED_LINE, TITLE, cardLines, changedLines, notReadLines, readAt,
  sameScan, summaryLine,
} from "./prescanWords";

export interface PrescanProps {
  /** the saved scan.json, if any */
  saved?: ScanFile;
  /** one call of the engine's /scan; rejects with the engine's error, or with kind "cancelled" after Stop */
  run: (body: { read: boolean; resume_from?: number; previous?: ScanFile | null }, signal: AbortSignal) => Promise<ScanAnswer>;
  /** a newer scan to keep in the item (scan.json), after the person's Read more */
  onScan: (scan: ScanFile) => void;
  /** Plan this: the card, and the newer scan to keep with it (undefined when the saved one is current) */
  onPlan: (s: ScanSuggestion, scan?: ScanFile) => void;
  onChooseYourself: () => void;
}

function Card(props: { c: ScanSuggestion; readLine: string; onPlan: () => void }) {
  const l = cardLines(props.c);
  return (
    <li className="kg-suggested-item kg-prescan-card" data-suggestion={`${props.c.source}:${props.c.schema}:${props.c.id}`}>
      <Subtitle2 as="h4" block>{l.title}</Subtitle2>
      <Body1 as="p" block>{l.where}</Body1>
      <Caption1 as="p" block>Tables: {l.tables}</Caption1>
      <Caption1 as="p" block>{l.keys}</Caption1>
      {l.open.length > 0 ? (
        <details>
          <summary>Open items ({l.open.length})</summary>
          <ul className="krusgraph-list">{l.open.map((o) => <li key={o}><Caption1 block>{o}</Caption1></li>)}</ul>
        </details>
      ) : <Caption1 as="p" block>Open items: none found by name.</Caption1>}
      <Caption1 as="p" block>{NAMES_ONLY} {props.readLine}</Caption1>
      <details>
        <summary>Why in this place</summary>
        <Caption1 as="p" block>{l.reasons}</Caption1>
      </details>
      <Button appearance="primary" onClick={props.onPlan}>Plan this</Button>
    </li>
  );
}

export function PrescanView(props: PrescanProps) {
  const [scan, setScan] = useState<ScanFile | undefined>(undefined);
  const [hidden, setHidden] = useState(0);
  const [reading, setReading] = useState(false);
  const [line, setLine] = useState<string>();
  const [problem, setProblem] = useState<string>();
  const stop = useRef<AbortController>();
  const kept = useRef<ScanFile | undefined>(props.saved);

  async function read(body: { read: boolean; resume_from?: number }, previous: ScanFile | undefined, save = false) {
    const ctl = new AbortController();
    stop.current = ctl;
    if (body.read) setReading(true);
    setProblem(undefined);
    try {
      const a = await props.run({ ...body, previous: previous ?? null }, ctl.signal);
      if (ctl.signal.aborted) return undefined;
      setScan(a.scan);
      setHidden(a.hidden);
      if (save && body.read && !sameScan(kept.current, a.scan)) {   // only after a click (UX1b)
        kept.current = a.scan;
        props.onScan(a.scan);
      }
      return a.scan;
    } catch (e) {
      const kind = (e as { answer?: { kind?: string; error?: string } })?.answer?.kind;
      if (kind === "cancelled" || ctl.signal.aborted) setLine(STOPPED_LINE);
      else setProblem((e as { answer?: { error?: string } })?.answer?.error ?? String((e as Error)?.message ?? e));
      return undefined;
    } finally {
      if (stop.current === ctl) stop.current = undefined;
      if (body.read) setReading(false);
    }
  }

  useEffect(() => {
    let gone = false;
    (async () => {
      let base = props.saved;
      if (base) base = (await read({ read: false }, base)) ?? undefined;   // the saved one, for the sources this sign-in can list
      if (!gone) await read({ read: true }, base ?? props.saved);
    })();
    return () => { gone = true; stop.current?.abort(); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const onStop = () => { stop.current?.abort(); setReading(false); setLine(STOPPED_LINE); };
  const readOf = (c: ScanSuggestion) => readAt(scan?.sources.find((s) => s.id === c.source)?.read_at);
  const notes = scan ? [...changedLines(scan), ...notReadLines(scan)] : [];

  return (
    <section className="krusgraph-suggested kg-prescan" aria-label={TITLE}>
      <Subtitle2 as="h3" block>{TITLE}</Subtitle2>
      <Caption1 as="p" block>{NOTHING_RUNS}</Caption1>
      {reading && (
        <div className="kg-prescan-reading" role="status" style={{ display: "flex", alignItems: "center", gap: "0.75rem" }}>
          <Spinner size="tiny" label={READING_LINE} />
          <Button onClick={onStop}>Stop</Button>
        </div>
      )}
      {!reading && line && <Caption1 as="p" block role="status">{line}</Caption1>}
      {problem && <MessageBar intent="warning"><MessageBarBody>{problem}</MessageBarBody></MessageBar>}
      {scan && <Body1 as="p" block>{summaryLine(scan, hidden)}</Body1>}
      {scan && scan.suggestions.length > 0 && (
        <ul className="krusgraph-list kg-suggested-list">
          {scan.suggestions.map((c) => (
            <Card key={`${c.source}:${c.schema}:${c.id}`} c={c} readLine={readOf(c)} onPlan={() => props.onPlan(c, scan && !sameScan(kept.current, scan) ? scan : undefined)} />
          ))}
        </ul>
      )}
      {scan && !reading && scan.suggestions.length === 0 && (
        <Body1 as="p" block>No data product suggestion from the names read so far. Choose a source yourself to plan it.</Body1>
      )}
      {notes.length > 0 && <ul className="krusgraph-list">{notes.map((n) => <li key={n}><Caption1 block>{n}</Caption1></li>)}</ul>}
      {scan?.rank_rule && <Caption1 as="p" block>{scan.rank_rule}</Caption1>}
      <div className="kg-prescan-actions" style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem", marginTop: "0.75rem" }}>
        {scan?.next && !reading && (
          <Button onClick={(): void => { void read({ read: true, resume_from: scan.next!.resume_from }, scan, true); }}>Read more</Button>
        )}
        <Button appearance="secondary" onClick={props.onChooseYourself}>{CHOOSE_YOURSELF}</Button>
      </div>
    </section>
  );
}
