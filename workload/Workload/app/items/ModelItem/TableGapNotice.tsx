/**
 * TBL1: the note above the review when the lakehouse's SQL analytics endpoint does not show every table Fabric lists,
 * with the Sync SQL endpoint button. tableGap.ts decides what is shown; the engine wrote the sentences.
 */
import React from "react";
import { Body1, Button, Caption1 } from "@fluentui/react-components";
import type { SqlEndpointSync, TableGap } from "./engineClient";
import { gapView } from "./tableGap";

export function TableGapNotice(props: { gap?: TableGap | null; sync?: SqlEndpointSync | null; busy?: boolean; onSync: () => void }) {
  const v = gapView(props.gap, props.sync);
  if (!v) return null;
  return (
    <section className="krusgraph-table-gap" data-state={v.state} aria-label="Tables not visible yet" role="status">
      {v.sync ? <Body1 as="p" data-sync={v.sync.failed ? "failed" : "ok"}>{v.sync.line}</Body1> : null}
      {v.lines.map((l) => <Caption1 key={l} as="p">{l}</Caption1>)}
      {v.button ? (
        <Button appearance="secondary" disabled={props.busy} title={v.button.title} onClick={() => props.onSync()}>
          {v.button.label}
        </Button>
      ) : null}
    </section>
  );
}
