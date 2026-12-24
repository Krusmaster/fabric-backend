/**
 * SD1: the Update's diff of a semantic model (modelDiff.ts has the words): its one line, then the lists grouped added /
 * changed / removed. What the update removes is marked in words and with a mark ("!"), never by colour alone; the items
 * added outside Krusgraph get the call-out. Native elements, so it sits in the Data product page (its CSS classes) and
 * in an output card alike.
 */
import React from "react";
import { DiffShown } from "./modelDiff";

export function ModelDiffList(props: { diff: DiffShown; name: string }) {
  const d = props.diff;
  return (
    <div className="kg-dp-why" data-model-diff={d.state}>
      <p>{d.summary}</p>
      {d.outsideNote && (
        <p className="kg-dp-note">
          <span className="kg-dp-mark tone-warn" aria-hidden="true">!</span>{d.outsideNote}
        </p>
      )}
      {d.groups.map((g) => (
        <div key={g.verb} data-diff-group={g.verb}>
          <p><strong>{g.title}</strong></p>
          <ul aria-label={`${g.title}: ${props.name}`}>
            {g.lines.map((l) => (
              <li key={l.text} data-outside={l.outside ? "" : undefined}>
                {g.verb === "removed" && <span className={`kg-dp-mark ${l.outside ? "tone-warn" : "tone-off"}`} aria-hidden="true">{l.outside ? "!" : "−"}</span>}
                {l.outside ? <strong>{l.text}</strong> : l.text}
              </li>
            ))}
          </ul>
        </div>
      ))}
    </div>
  );
}
