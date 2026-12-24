/**
 * U2 (backlog U-02, docs/WORKLOAD-UX-DESIGN.md sections 3 and 9): the bar at the foot of the canvas. It holds the screen's
 * one primary action, a Back button where there is a step to go back to, at most a secondary action or two, and one line
 * saying what will happen. It sticks to the bottom of the canvas and comes after the content in the DOM, so the tab order
 * follows the reading order. On a narrow canvas the buttons are full width and 44 px high (ModelItem.scss).
 * No other button on a screen with a foot bar is primary.
 */
import React from "react";
import { Button, Caption1 } from "@fluentui/react-components";
import { ArrowLeft24Regular } from "@fluentui/react-icons";

export interface FootButton {
  label: string;
  onClick: () => void;
  disabled?: boolean;
  /** a data-foot value, for the tests and the e2e harness */
  id?: string;
}

export function FootBar(props: { primary?: FootButton; secondary?: FootButton[]; back?: Omit<FootButton, "label"> & { label?: string }; hint?: string }) {
  const { primary, back } = props;
  return (
    <div className="kg-foot" role="group" aria-label="Next step">
      {props.hint && <Caption1 as="p" className="kg-foot-hint">{props.hint}</Caption1>}
      <div className="kg-foot-actions">
        {back && (
          <Button appearance="secondary" icon={<ArrowLeft24Regular />} disabled={back.disabled} onClick={back.onClick} data-foot="back">
            {back.label ?? "Back"}
          </Button>
        )}
        {(props.secondary ?? []).map((b) => (
          <Button key={b.label} appearance="secondary" disabled={b.disabled} onClick={b.onClick} data-foot={b.id}>{b.label}</Button>
        ))}
        {primary && (
          <Button appearance="primary" disabled={primary.disabled} onClick={primary.onClick} data-foot={primary.id ?? "primary"}>{primary.label}</Button>
        )}
      </div>
    </div>
  );
}
