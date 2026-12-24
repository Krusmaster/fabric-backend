/**
 * AM1 (U-26): the "after mirroring" path in the review. What landed the tables, in the engine's words (answer.landing),
 * shown and never applied, and the path's steps: the mirrored database, the pack by key columns, the optional CSN file,
 * Check, Dry run, Create. afterMirroring.ts holds the words; this only lays them out.
 */
import React from "react";
import { Body1, Caption1 } from "@fluentui/react-components";
import { Landing, PathStep, landingView } from "./afterMirroring";

const MARK: Record<PathStep["state"], string> = { done: "Done", now: "Now", ahead: "Next", optional: "Optional" };

export function LandingHint(props: { landing?: Landing | null; steps?: PathStep[] }) {
  const v = landingView(props.landing);
  if (!v) return null;
  return (
    <section className="krusgraph-landing" aria-label="What landed these tables">
      <Body1><strong>{v.headline}</strong></Body1>
      {v.lines.map((l) => <Caption1 key={l} as="p">{l}</Caption1>)}
      {v.ambiguous.length > 0 && (
        <div className="krusgraph-landing-ambiguous" role="note" aria-label="Ambiguous">
          <Caption1 as="p">Ambiguous, so nothing was picked:</Caption1>
          <ul>{v.ambiguous.map((a) => <li key={a}><Caption1>{a}</Caption1></li>)}</ul>
        </div>
      )}
      {props.steps && props.steps.length > 0 && (
        <ol className="krusgraph-landing-steps" aria-label="After mirroring, step by step">
          {props.steps.map((s) => (
            <li key={s.label} data-state={s.state} aria-current={s.state === "now" ? "step" : undefined}>
              <Caption1><strong>{s.label}</strong> ({MARK[s.state]}): {s.detail}</Caption1>
            </li>
          ))}
        </ol>
      )}
      <Caption1 as="p">{v.note}</Caption1>
      {v.unverified.map((u) => <Caption1 key={u} as="p">{u}</Caption1>)}
    </section>
  );
}
