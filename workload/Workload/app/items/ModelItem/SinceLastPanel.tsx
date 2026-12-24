/**
 * CS1: the Data product page's "Since last time" panel (sinceLast.ts has the words). One line, the lists, what was not
 * compared, and one button: a dry run of the update, which is the page's existing Update (the rows counted again, then a
 * dry run of every output; nothing is written until the person confirms an Update). Native elements and the page's CSS.
 */
import React from "react";
import { SinceShown } from "./sinceLast";

export function SinceLastPanel(props: { since: SinceShown; busy?: boolean; onDryRunUpdate?: () => void }) {
  const s = props.since;
  return (
    <section aria-labelledby="kg-dp-since" data-since={s.state}>
      <h3 id="kg-dp-since">Since last time</h3>
      <p aria-live="polite">{s.say}</p>
      {s.lines.length > 0 && (
        <ul aria-label="What has changed since the saved plan">
          {s.lines.map((l) => <li key={l}>{l}</li>)}
        </ul>
      )}
      {s.notes.map((n) => <p key={n} className="kg-dp-muted">{n}</p>)}
      {s.offerUpdate && props.onDryRunUpdate && (
        <div className="kg-dp-actions">
          <button type="button" className="kg-dp-primary" onClick={() => props.onDryRunUpdate?.()} disabled={props.busy}>
            Dry run the update
          </button>
        </div>
      )}
      {s.offerUpdate && <p className="kg-dp-muted">The dry run changes nothing in Fabric; each Update asks for your confirmation.</p>}
    </section>
  );
}
