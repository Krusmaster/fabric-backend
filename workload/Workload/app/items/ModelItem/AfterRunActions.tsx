/**
 * W2: the two buttons a created card may need after the pipeline's run (afterRun.ts): "Select tables now" on the data
 * agent, at most MAX_SELECT_TRIES times, and "Refresh now" on the semantic model when its refresh failed or did not run.
 * Each sends one engine step, only on a click; neither loops. UX1b: after a run that succeeded, Select tables now is the
 * primary button with one line saying why.
 */
import React from "react";
import { Button, Caption1 } from "@fluentui/react-components";
import { ArrowClockwise20Regular, TableSimple20Regular } from "@fluentui/react-icons";
import type { BuildCard, PipelineRun } from "./engineClient";
import { refreshOffer, selectTablesOffer } from "./afterRun";

export interface AfterRunProps {
  card: BuildCard;
  run?: PipelineRun;
  selectTries?: number;
  onSelectTables?: (card: BuildCard) => void;
  onRefreshModel?: (card: BuildCard) => void;
  busy?: boolean;
}

export function AfterRunActions(props: AfterRunProps) {
  const c = props.card;
  if (c.output === "data_agent" && props.onSelectTables) {
    const o = selectTablesOffer(c, props.selectTries ?? 0, props.run);
    if (!o.offer && !o.line) return null;
    return (
      <div className="kg-after-run" data-w2="select-tables" data-ux1b={o.prominent ? "select-tables" : undefined}>
        {o.offer && (
          <Button appearance={o.prominent ? "primary" : "secondary"} data-appearance={o.prominent ? "primary" : "secondary"} icon={<TableSimple20Regular />} disabled={props.busy} onClick={() => props.onSelectTables?.(c)}>
            {o.label}
          </Button>
        )}
        {o.line && <Caption1>{o.line}</Caption1>}
      </div>
    );
  }
  if (c.output === "semantic_model" && props.onRefreshModel) {
    const o = refreshOffer(c, props.run);
    if (!o.offer) return null;
    return (
      <div className="kg-after-run" data-w2="refresh-model">
        <Button appearance="secondary" icon={<ArrowClockwise20Regular />} disabled={props.busy} onClick={() => props.onRefreshModel?.(c)}>
          {o.label}
        </Button>
      </div>
    );
  }
  return null;
}

/** UX1b: the Data product page a reopened item lands on says the same, with the same button: the card's Select tables
 * now, sent only on this click (the editor then shows the result, where the agent's card answers). */
export function SelectTablesNotice(props: { card?: BuildCard; run?: PipelineRun; selectTries?: number; onSelectTables: (card: BuildCard) => void;
  busy?: boolean }) {
  const c = props.card;
  if (!c) return null;
  const o = selectTablesOffer(c, props.selectTries ?? 0, props.run);
  if (!o.offer || !o.prominent) return null;
  return (
    <div className="krusgraph-view kg-after-run" data-ux1b="select-tables-notice">
      <Caption1>{o.line}</Caption1>
      <Button appearance="primary" data-appearance="primary" icon={<TableSimple20Regular />} disabled={props.busy} onClick={() => props.onSelectTables(c)}>
        {o.label}
      </Button>
    </div>
  );
}
