/**
 * ACC3: Build everything that passed, the screen on the item's Your data page (shown only when the engine answers
 * /access with `build_all: true`). One choice of how the source is chosen ("Choose lakehouse" by default), the two
 * opt-in ticks (off), then the engine's summary: what is built, what waits for you, what runs after the press, the
 * pre-check and the gate. Reading starts by itself; nothing is written until the button is pressed. Words and helpers:
 * buildAllWords.ts. The press itself is the editor's Create (ModelItemEditor.tsx) with `only_passed`.
 */
import React from "react";
import { Badge, Body1, Button, Caption1, Checkbox, Radio, RadioGroup, Subtitle2 } from "@fluentui/react-components";
import {
  BuildAllAnswer, BuildAllMode, Candidate, MODES, NOTHING_WRITTEN, OPT_IN, OptIn, READING, STEP_BY_STEP, acceptedLine,
  afterPick, candidateLabel, pressOf, waitingLine,
} from "./buildAllWords";

export interface BuildAllPanelProps {
  mode: BuildAllMode;
  optIn: OptIn[];
  answer?: BuildAllAnswer;
  /** reading and checking (no press yet) */
  busy?: boolean;
  /** the press is running */
  building?: boolean;
  onMode: (mode: BuildAllMode) => void;
  onOptIn: (optIn: OptIn[]) => void;
  onPick: (pick: ReturnType<typeof afterPick>) => void;
  onPress: () => void;
  onStepByStep: () => void;
}

const STATE_WORD: Record<string, string> = { ok: "ok", missing: "missing", "not verified": "not verified" };

export function BuildAllPanel(p: BuildAllPanelProps) {
  const a = p.answer;
  const press = pressOf(a, p.busy || p.building);
  const waits = a?.waiting_for_you ?? [];
  const optRows = a?.opt_in ?? OPT_IN.map((k) => ({ output: k, label: k === "ontology" ? "Ontology" : "Data agent", ticked: p.optIn.includes(k), words: "Off unless you tick it." }));
  const gate = a?.gate;
  return (
    <section className="kg-build-all" aria-label="Build everything that passed">
      <Subtitle2 as="h2">Build everything that passed</Subtitle2>
      <Body1 as="p">
        Krusgraph reads and checks the source, builds what passed the row check and lists the rest under Waiting for you.
        {" "}{NOTHING_WRITTEN}
      </Body1>
      <RadioGroup aria-label="How the source is chosen" value={p.mode} disabled={p.building}
        onChange={(_, d) => p.onMode(d.value as BuildAllMode)}>
        {MODES.map((m) => <Radio key={m.mode} value={m.mode} label={<span>{m.label}<Caption1 as="span" block>{m.needs}</Caption1></span>} />)}
      </RadioGroup>
      <div className="kg-build-all-optin" role="group" aria-label="Also build">
        {optRows.map((o) => (
          <Checkbox key={o.output} label={<span>{o.label}<Caption1 as="span" block>{o.words}</Caption1></span>}
            checked={p.optIn.includes(o.output)} disabled={p.building}
            onChange={(_, d) => p.onOptIn(d.checked ? [...p.optIn, o.output] : p.optIn.filter((x) => x !== o.output))} />
        ))}
      </div>

      {p.busy && <Body1 as="p" role="status">{READING}</Body1>}
      {a?.error && <Body1 as="p" role="alert">{[a.error, a.hint].filter(Boolean).join(" ")}</Body1>}
      {a?.source?.why && <Caption1 as="p">Source: {a.source.why}</Caption1>}
      {a?.schema?.why && a.schema.state === "chosen" && <Caption1 as="p">Schemas: {a.schema.why}</Caption1>}

      {gate && (gate.gate === "source" || gate.gate === "schema") && (
        <div className="kg-build-all-gate" role="group" aria-label={gate.gate === "source" ? "Choose the source" : "Choose the schemas"}>
          <Body1 as="p">{gate.said}</Body1>
          <Body1 as="p"><strong>{gate.gate === "source" ? "Which source should Krusgraph read?" : "Which schemas should Krusgraph read?"}</strong></Body1>
          <div className="kg-build-all-candidates">
            {(gate.candidates ?? []).map((c: Candidate) => (
              <Button key={c.id ?? c.schema ?? c.name} onClick={() => p.onPick(afterPick(gate, c))} disabled={p.busy}>{candidateLabel(c)}</Button>
            ))}
          </div>
        </div>
      )}
      {gate && gate.gate === "blocker" && (
        <Body1 as="p" role="alert">
          {gate.said}{gate.upgrade_url ? <> <a href={gate.upgrade_url} target="_blank" rel="noreferrer">See the plans</a></> : null}
        </Body1>
      )}
      {gate && gate.gate === "little_use" && (
        <Body1 as="p" role="status">{gate.said}{gate.first?.label ? ` ${gate.first.label}: ${gate.first.why ?? ""}` : ""}</Body1>
      )}

      {a?.builds && a.builds.length > 0 && (
        <>
          <Subtitle2 as="h3">What is built</Subtitle2>
          <ul className="kg-build-all-builds">
            {a.builds.map((b) => (
              <li key={b.output}>{b.label}: <code>{b.name}</code>{b.would === "exists" ? " (already built)" : ""}{b.problem ? " (see the dry run)" : ""}</li>
            ))}
          </ul>
          {a.accepted && <Caption1 as="p">{acceptedLine(a.accepted)}</Caption1>}
        </>
      )}
      {a && !a.error && (a.builds?.length ?? 0) > 0 && (
        <>
          <Subtitle2 as="h3">{a.waiting_title ?? "Waiting for you"}</Subtitle2>
          {waits.length === 0 ? <Body1 as="p">{waitingLine(0)}</Body1> : (
            <ul className="kg-build-all-waiting">
              {waits.map((w) => <li key={w.id}><strong>{w.what}</strong>: {w.why}</li>)}
            </ul>
          )}
        </>
      )}
      {a?.runs && (
        <>
          <Subtitle2 as="h3">After the press</Subtitle2>
          <ul>{[...a.runs.words, ...a.runs.by_hand].map((w) => <li key={w}>{w}</li>)}</ul>
        </>
      )}
      {a?.precheck && (
        <>
          <Subtitle2 as="h3">Before the press</Subtitle2>
          <ul className="kg-build-all-precheck">
            {a.precheck.map((r) => (
              <li key={r.need}><Badge appearance="outline" color={r.state === "missing" ? "danger" : r.state === "ok" ? "success" : "informative"}>{STATE_WORD[r.state] ?? r.state}</Badge> {r.need}: {r.words}</li>
            ))}
          </ul>
        </>
      )}

      {a?.line && <Body1 as="p"><strong>{a.line}</strong></Body1>}
      <div className="kg-build-all-actions">
        <Button appearance={press.secondary ? "secondary" : "primary"} disabled={press.disabled} onClick={p.onPress}>
          {p.building ? "Building…" : press.label}
        </Button>
        <Button appearance="subtle" onClick={p.onStepByStep} disabled={p.building}>{STEP_BY_STEP}</Button>
      </div>
      {press.disabled && press.why && !p.busy && <Caption1 as="p">{press.why}</Caption1>}
    </section>
  );
}
