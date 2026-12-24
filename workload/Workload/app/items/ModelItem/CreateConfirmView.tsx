/**
 * 2026-12-23, round UX1: the Create step before anything is written (createConfirm.ts has the words). What Create
 * writes, from the dry run's cards: how many items, their names, the workspace and the folder; the line "This writes to
 * Fabric."; one primary, "Create N items", the only button that starts a Create from the dry run; and Back to Dry run.
 * Also the prompt a reopened item shows for a Create that stopped part way: Continue or Not now.
 */
import React from "react";
import { Body1, Card, MessageBar, MessageBarActions, MessageBarBody, MessageBarTitle, Button, Subtitle2, Title3 } from "@fluentui/react-components";
import { FootBar } from "./FootBar";
import { BACK_TO_DRY_RUN, CONTINUE, NOT_NOW, RESUME_ASK, RESUME_LINE, WRITES_LINE, confirmButton, confirmItems, confirmPlace } from "./createConfirm";
import type { ManyAnswer } from "./engineClient";
import { createBlocker } from "./ed2Create";

export function CreateConfirmView(props: { answer: ManyAnswer; createLabel: string; onCreate: () => void; onBack: () => void; busy?: boolean;
  /** POL2: an earlier Create may still be running: Create stays off until Check finds nothing running */
  held?: boolean }) {
  const a = props.answer;
  const items = confirmItems(a);
  const button = confirmButton(props.createLabel, a);
  // REV1: a known blocker (ED2) keeps Create off here as on the Dry run step; the ribbon's Next: Create also leads here
  const blocker = createBlocker(a);
  return (
    <div className="krusgraph-view" data-ux1="confirm">
      <Title3>Create</Title3>
      <Card className="kg-dry-summary" appearance="outline" aria-label="What Create writes">
        <Subtitle2 as="h2" data-ux1="count">{items.length === 1 ? "1 item" : `${items.length} items`}</Subtitle2>
        <ul className="krusgraph-list" data-ux1="items">
          {items.map((it) => (
            <li key={it.output}><Body1>{it.label}: {it.name}{it.update ? " (updated in place)" : ""}</Body1></li>
          ))}
        </ul>
        <Body1 as="p" data-ux1="place">{confirmPlace(a)}</Body1>
      </Card>
      {blocker && (
        <MessageBar intent="warning" layout="multiline" data-rev1="blocker">
          <MessageBarBody>{blocker.line}</MessageBarBody>
        </MessageBar>
      )}
      <Body1 as="p" data-ux1="writes"><strong>{WRITES_LINE}</strong></Body1>
      <FootBar
        back={{ onClick: props.onBack, label: BACK_TO_DRY_RUN, disabled: !!props.busy }}
        primary={{ label: button, onClick: props.onCreate, disabled: !!props.busy || !!props.held || items.length === 0 || !!blocker, id: "create" }}
      />
    </div>
  );
}

export function ResumePrompt(props: { onContinue: () => void; onNotNow: () => void; busy?: boolean }) {
  return (
    <MessageBar intent="warning" layout="multiline" aria-label={RESUME_ASK} data-ux1="resume">
      <MessageBarBody>
        <MessageBarTitle>{RESUME_ASK}</MessageBarTitle>
        {RESUME_LINE}
      </MessageBarBody>
      <MessageBarActions>
        <Button appearance="primary" onClick={props.onContinue} disabled={props.busy} data-ux1="continue">{CONTINUE}</Button>
        <Button appearance="secondary" onClick={props.onNotNow} disabled={props.busy} data-ux1="not-now">{NOT_NOW}</Button>
      </MessageBarActions>
    </MessageBar>
  );
}
