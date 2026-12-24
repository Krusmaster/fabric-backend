/**
 * 2026-12-23, round POL2: the Create step's prompt when an earlier Create of this item may still be running
 * (earlierCreate.ts has the words). Check reads again and sends nothing; Continue goes on with the earlier Create.
 */
import React from "react";
import { Button, MessageBar, MessageBarActions, MessageBarBody, MessageBarTitle } from "@fluentui/react-components";
import { CONTINUE } from "./createConfirm";
import { CHECK, EARLIER_ASK, Earlier, earlierLine } from "./earlierCreate";

export function EarlierCreatePrompt(props: { earlier: Earlier; onCheck: () => void; onContinue: () => void; busy?: boolean }) {
  return (
    <MessageBar intent="warning" layout="multiline" aria-label={EARLIER_ASK} data-pol2="earlier">
      <MessageBarBody>
        <MessageBarTitle>{EARLIER_ASK}</MessageBarTitle>
        {earlierLine(props.earlier)}
      </MessageBarBody>
      <MessageBarActions>
        <Button appearance="primary" onClick={props.onCheck} disabled={props.busy} data-pol2="check">{CHECK}</Button>
        {!props.earlier.unread && (
          <Button appearance="secondary" onClick={props.onContinue} disabled={props.busy} data-pol2="continue">{CONTINUE}</Button>
        )}
      </MessageBarActions>
    </MessageBar>
  );
}
