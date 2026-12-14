/**
 * SR6a: the SAP findings on Decide, in their own section after the links between systems and schemas, apart from the
 * keys and links and from "Accept all that passed". One card per finding: its sentence (with its number), the rule and
 * where it was counted, and two choices in the engine's words, "A rule here" and "Not a rule here", plus Undo. The
 * section says plainly that a decision is kept in the review and changes nothing that is built. A review without
 * findings (no SAP dictionary, customizing or flow tables) shows nothing: the screen is what it was. Words: findingWords.ts.
 */
import React from "react";
import { Badge, Body1, Button, Caption1, MessageBar, MessageBarBody, Subtitle2 } from "@fluentui/react-components";
import type { Finding, ReviewFile } from "./ModelItemDefinition";
import { findingsOf } from "./ModelItemDefinition";
import { A_RULE, CARRIED, CHANGES_NOTHING, FINDINGS_INTRO, FINDINGS_TITLE, NOT_A_RULE, choiceLine, findingsLine, isOpen, ruleLabel } from "./findingWords";

type Choice = "accepted" | "rejected" | "proposed";

function FindingCard(props: { f: Finding; onDecide: (id: string, status: Choice) => void; disabled?: boolean }) {
  const { f } = props;
  const said = choiceLine(f);
  return (
    <li className="krusgraph-item kg-finding" data-sr6a-finding={f.id} data-review={f.review}>
      <div className="kg-finding-head">
        <Badge appearance="filled" color={isOpen(f) ? "warning" : "informative"}>{ruleLabel(f)}</Badge>
        <Caption1>{f.source}</Caption1>
      </div>
      <Body1 block data-sr6a="sentence">{f.sentence}</Body1>
      {f.carried && <Caption1 as="p" block data-sr6a="carried">{CARRIED}</Caption1>}
      <div className="krusgraph-choices" role="group" aria-label={`Is it a rule here? ${f.rule}`}>
        <Button size="small" appearance={f.review === "accepted" ? "primary" : "secondary"} disabled={props.disabled}
          aria-pressed={f.review === "accepted"} onClick={() => props.onDecide(f.id, "accepted")}>{A_RULE}</Button>
        <Button size="small" appearance={f.review === "rejected" ? "primary" : "secondary"} disabled={props.disabled}
          aria-pressed={f.review === "rejected"} onClick={() => props.onDecide(f.id, "rejected")}>{NOT_A_RULE}</Button>
        {!isOpen(f) && (
          <Button size="small" appearance="subtle" disabled={props.disabled} onClick={() => props.onDecide(f.id, "proposed")}>Undo</Button>
        )}
      </div>
      {said && <Caption1 as="p" block data-sr6a="choice">{said}</Caption1>}
    </li>
  );
}

export function FindingCards(props: { review: ReviewFile; onDecide: (id: string, status: Choice) => void; disabled?: boolean }) {
  const found = findingsOf(props.review);
  if (!found.length) return null;
  return (
    <section className="kg-findings" aria-label={FINDINGS_TITLE} data-sr6a="decide">
      <Subtitle2 as="h2" block>{FINDINGS_TITLE}</Subtitle2>
      <Body1 as="p" block data-sr6a="line">{findingsLine(props.review)}</Body1>
      <Caption1 as="p" block>{FINDINGS_INTRO}</Caption1>
      <MessageBar intent="info" data-sr6a="nothing-changes"><MessageBarBody>{CHANGES_NOTHING}</MessageBarBody></MessageBar>
      <ul className="krusgraph-list">
        {found.map((f) => <FindingCard key={f.id} f={f} onDecide={props.onDecide} disabled={props.disabled} />)}
      </ul>
    </section>
  );
}
