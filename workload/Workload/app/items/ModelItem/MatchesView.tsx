/**
 * MLC (docs/SMOOTH/MULTI-SOURCE-WORKLOAD.md, round MLC): the links between the systems of a plan over several schemas.
 * Check shows one line; Decide shows one card per counted match with its rule, the column on each side and the counts.
 * Accept the link is offered only when the overlap holds (95 % or more, the engine's `offer`); a finding or a review
 * item offers Keep them apart only. Nothing is joined until the person accepts, and the engine checks it again.
 * Also: Load the multi-system demo, a notebook Krusgraph creates and never runs (POST /workload/v1/multi-demo).
 * MLC2: each system is said by its name (Dynamics 365, Salesforce, ...), and the lines are at outcome level: the
 * columns and the engine's counted evidence are in "The counts". The dry run's shared Customer is one line (SharedCustomerLine).
 * DEC1: the links between two systems' documents (D0, D1; documentLinkWords.ts) reuse MatchCard: the rule, the two
 * documents, the engine's line, the bridge Accept builds or why it is not offered, and XL2's lines per company.
 */
import React, { useState } from "react";
import { Badge, Body1, Button, Caption1, MessageBar, MessageBarBody } from "@fluentui/react-components";
import type { ReviewFile } from "./ModelItemDefinition";
import { MATCH_WORDING, MatchItem, OFFER_WORDS, SharedCustomerAnswer, matchCheckLine, matchLine, matchesOf, neverJoined, sharedOf,
  systemName } from "./matchWords";
import { CrossLinksAnswer, LINK_WORDING, LinkItem, linkAcceptedLine, linkCheckLine, linksOf } from "./linkWords";
import { DOCUMENT_LINK_WORDING, DOCUMENT_OFFER_WORDS, DocumentLinkItem, DocumentLinksAnswer, bridgeOf, countsLines, documentLinkAcceptedLine,
  documentLinkCheckLine, documentLinksOf, documentsOf, offerSentence } from "./documentLinkWords";

const COLOR = { accept: "success", finding: "warning", review: "informative", not_counted: "subtle" } as const;

export function MatchCheckLine(props: { review: ReviewFile }) {
  const line = matchCheckLine(props.review);
  if (!line) return null;
  return (
    <section aria-label="Links between systems" data-mlc="check">
      <Body1>{line}</Body1>
      <Caption1 as="p">{MATCH_WORDING}</Caption1>
    </section>
  );
}

/** MLC's card; MLD reuses it for a link between schemas (`link`: the sides by schema, the rule, the engine's line, and
 * "Leave it out" for Keep them apart); DEC1 for a link between documents (`doc`: also the bridge or why not, and the
 * lines per company). */
function MatchCard(props: { m: MatchItem | LinkItem | DocumentLinkItem; onDecide: (id: string, status: "accepted" | "rejected" | "proposed") => void;
  disabled?: boolean; gold?: string }) {
  const { m } = props;
  const doc = m.type === "document_link";
  const link = m.type === "link" || doc;
  const decided = m.review !== "proposed";
  const d = doc ? (m as DocumentLinkItem) : undefined;
  const bridge = d && bridgeOf(d, props.gold);
  const said = d && offerSentence(d);
  const below = new Set(d?.companies?.below ?? []);
  const details = d ? countsLines(d) : [...(m.evidence ?? []), ...(m.warnings ?? [])];
  return (
    <li className="krusgraph-item" data-mlc-match={link ? undefined : m.id} data-mld-link={link && !doc ? m.id : undefined}
      data-dec1-link={doc ? m.id : undefined} data-offer={m.offer}>
      <div className="krusgraph-item-head">
        <Badge appearance="filled" color={COLOR[m.offer]}>{d ? DOCUMENT_OFFER_WORDS[d.offer] : OFFER_WORDS[(m as MatchItem).offer]}</Badge>
        <Body1 data-mlc2="systems">{d ? `${d.rule} (${d.rule_name}): ${documentsOf(d)}` : link ? `${m.from.table} → ${m.to.table} (${m.rule})` : `${systemName(m.from)} ↔ ${systemName(m.to)}`}</Body1>
      </div>
      <Body1 data-mlc2="line">{link ? m.line : matchLine(m as MatchItem)}</Body1>
      {!link && neverJoined(m as MatchItem).map((w) => <Caption1 as="p" key={w}>{w}</Caption1>)}
      {bridge && <Caption1 as="p" data-dec1="bridge">Bridge: <code>{bridge}</code></Caption1>}
      {said && <Caption1 as="p" data-dec1={d!.offer === "accept" ? "builds" : "why-not"}>{said}</Caption1>}
      {d?.companies && d.companies.lines.length > 0 && (
        <div data-dec1="companies">
          <Caption1 as="p">Per {d.companies.column}{d.companies.rule_words ? `: ${d.companies.rule_words}` : ""}.</Caption1>
          <ul>{d.companies.lines.map((l) => (
            <li key={l} data-below={[...below].some((b) => l.startsWith(`${b}:`)) ? "yes" : undefined}><Caption1>{l}</Caption1></li>
          ))}</ul>
        </div>
      )}
      <details>
        <summary>The counts</summary>
        <Caption1 as="p" data-mlc2="columns"><code>{m.from.table}.{m.from.column}</code> ↔ <code>{m.to.table}.{m.to.column}</code></Caption1>
        <ul>{details.map((e) => <li key={e}><Caption1>{e}</Caption1></li>)}</ul>
      </details>
      <div className="krusgraph-choices">
        {m.offer === "accept" && (
          <Button size="small" appearance={m.review === "accepted" ? "primary" : "secondary"} disabled={props.disabled}
            aria-pressed={m.review === "accepted"} onClick={() => props.onDecide(m.id, "accepted")}>Accept the link</Button>
        )}
        <Button size="small" appearance={m.review === "rejected" ? "primary" : "secondary"} disabled={props.disabled}
          aria-pressed={m.review === "rejected"} onClick={() => props.onDecide(m.id, "rejected")}>{link ? "Leave it out" : "Keep them apart"}</Button>
        {decided && <Button size="small" appearance="subtle" disabled={props.disabled} onClick={() => props.onDecide(m.id, "proposed")}>Undo</Button>}
      </div>
      {m.reason && <Caption1 as="p">{m.reason}</Caption1>}
    </li>
  );
}

/** Decide: the matches that can be accepted first, then the findings, then the review items. */
export function MatchCards(props: { review: ReviewFile; onDecide: (id: string, status: "accepted" | "rejected" | "proposed") => void; disabled?: boolean }) {
  const items = matchesOf(props.review);
  if (!items.length) return null;
  const order = { accept: 0, finding: 1, review: 2, not_counted: 3 };
  const sorted = [...items].sort((a, b) => order[a.offer] - order[b.offer]);
  const shared = sharedOf(props.review);
  return (
    <section aria-label="Links between systems" data-mlc="decide">
      <Body1>{matchCheckLine(props.review)}</Body1>
      {shared
        ? <MessageBar intent="success"><MessageBarBody>{shared.line} The dry run builds one shared Customer from these links only.</MessageBarBody></MessageBar>
        : <Caption1 as="p">No link is accepted: each system is built apart.</Caption1>}
      <ul className="krusgraph-list">
        {sorted.map((m) => <MatchCard key={m.id} m={m} onDecide={props.onDecide} disabled={props.disabled} />)}
      </ul>
    </section>
  );
}

/** MLD: Check's line on the links between schemas, with the engine's wording. */
export function LinkCheckLine(props: { review: ReviewFile }) {
  const line = linkCheckLine(props.review);
  if (!line) return null;
  return (
    <section aria-label="Links between schemas" data-mld="check">
      <Body1>{line}</Body1>
      <Caption1 as="p">{LINK_WORDING}</Caption1>
    </section>
  );
}

/** MLD: Decide: one card per link between schemas (MLC's card): those that can be accepted first, then the findings. */
export function LinkCards(props: { review: ReviewFile; onDecide: (id: string, status: "accepted" | "rejected" | "proposed") => void; disabled?: boolean }) {
  const items = linksOf(props.review);
  if (!items.length) return null;
  const order = { accept: 0, finding: 1, review: 2, not_counted: 3 };
  const sorted = [...items].sort((a, b) => order[a.offer] - order[b.offer]);
  return (
    <section aria-label="Links between schemas" data-mld="decide">
      <Body1>{linkCheckLine(props.review)}</Body1>
      <Caption1 as="p" data-mld="accepted">{linkAcceptedLine(props.review)}</Caption1>
      <ul className="krusgraph-list">
        {sorted.map((m) => <MatchCard key={m.id} m={m} onDecide={props.onDecide} disabled={props.disabled} />)}
      </ul>
    </section>
  );
}

/** DEC1: Check's line on the links between documents, with the engine's wording. */
export function DocumentLinkCheckLine(props: { review: ReviewFile }) {
  const line = documentLinkCheckLine(props.review);
  if (!line) return null;
  return (
    <section aria-label="Links between documents" data-dec1="check">
      <Body1>{line}</Body1>
      <Caption1 as="p">{DOCUMENT_LINK_WORDING}</Caption1>
    </section>
  );
}

/** DEC1: Decide: one card per link between two systems' documents (MLC's card): those that can be accepted first. */
export function DocumentLinkCards(props: { review: ReviewFile; onDecide: (id: string, status: "accepted" | "rejected" | "proposed") => void;
  disabled?: boolean; gold?: string }) {
  const items = documentLinksOf(props.review);
  if (!items.length) return null;
  const order = { accept: 0, finding: 1, not_counted: 2 };
  const sorted = [...items].sort((a, b) => order[a.offer] - order[b.offer]);
  return (
    <section aria-label="Links between documents" data-dec1="decide">
      <Body1>{documentLinkCheckLine(props.review)}</Body1>
      <Caption1 as="p" data-dec1="accepted">{documentLinkAcceptedLine(props.review, props.gold)}</Caption1>
      <ul className="krusgraph-list">
        {sorted.map((m) => <MatchCard key={m.id} m={m} onDecide={props.onDecide} disabled={props.disabled} gold={props.gold} />)}
      </ul>
    </section>
  );
}

/** DEC1: one line in the dry run: the bridges Create builds from the accepted document links. */
export function DocumentLinksLine(props: { links: DocumentLinksAnswer }) {
  return (
    <section aria-label="Links between documents" data-dec1="dry-run">
      <Body1 as="p">{props.links.line}</Body1>
      {(props.links.builds ?? []).length > 0 && (
        <details>
          <summary>The bridges</summary>
          <ul>{(props.links.builds ?? []).map((b) => <li key={b}><Caption1><code>{b}</code></Caption1></li>)}</ul>
        </details>
      )}
    </section>
  );
}

/** MLD: one line in the dry run: the accepted links between schemas Create builds. */
export function CrossLinksLine(props: { links: CrossLinksAnswer }) {
  return (
    <section aria-label="Links between schemas" data-mld="dry-run">
      <Body1 as="p">{props.links.line}</Body1>
      {(props.links.links ?? []).length > 0 && (
        <details>
          <summary>The links</summary>
          <ul>{(props.links.links ?? []).map((l) => <li key={l}><Caption1><code>{l}</code></Caption1></li>)}</ul>
        </details>
      )}
    </section>
  );
}

/** MLC2: one line in the dry run, and what Create builds, with the survivorship rule and the rows never joined one Show away. */
export function SharedCustomerLine(props: { shared: SharedCustomerAnswer }) {
  const sc = props.shared;
  return (
    <section aria-label="Customer across systems" data-mlc2="shared">
      <Body1 as="p">{sc.line}</Body1>
      {sc.create && <Caption1 as="p">{sc.create}</Caption1>}
      {sc.shared && (sc.survivorship || (sc.never_joined ?? []).length > 0 || (sc.builds ?? []).length > 0) && (
        <details>
          <summary>What it builds</summary>
          <ul>
            {sc.survivorship && <li><Caption1>{sc.survivorship.line}</Caption1></li>}
            {(sc.never_joined ?? []).map((w) => <li key={w}><Caption1>{w}</Caption1></li>)}
            {(sc.builds ?? []).map((b) => <li key={b}><Caption1><code>{b}</code></Caption1></li>)}
          </ul>
        </details>
      )}
    </section>
  );
}

export interface MultiDemoAnswer {
  would: "create" | "exists" | "created";
  words: string;
  confirm?: string | null;
  note?: string;
  trademarks?: string;
  error?: string;
  hint?: string;
}

/** Load the multi-system demo: a dry run first, then Create with the dry run's confirm. Krusgraph never runs it. */
export function MultiDemo(props: { send: (dryRun: boolean, confirm?: string) => Promise<MultiDemoAnswer> }) {
  const [answer, setAnswer] = useState<MultiDemoAnswer>();
  const [busy, setBusy] = useState(false);
  async function go(dryRun: boolean) {
    setBusy(true);
    try {
      setAnswer(await props.send(dryRun, dryRun ? undefined : answer?.confirm ?? undefined));
    } catch (e) {
      const err = e as { answer?: MultiDemoAnswer; message?: string };
      setAnswer(err.answer ?? { would: "create", words: "", error: err.message ?? "The engine did not answer." });
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="krusgraph-sap-demo" aria-label="Load the multi-system demo">
      <Body1>Try links between systems: a notebook that writes made-up tables of four systems (Dynamics 365, Salesforce,
        Infor M3, Oracle E-Business Suite) to four schemas. Krusgraph creates it; it does not run it.</Body1>
      <div className="krusgraph-actions">
        <Button disabled={busy} onClick={() => { void go(true); }}>Dry run: Load the multi-system demo</Button>
        {answer?.would === "create" && answer.confirm && !answer.error && (
          <Button appearance="primary" disabled={busy} onClick={() => { void go(false); }}>Create the notebook</Button>
        )}
      </div>
      {answer?.error && (
        <MessageBar intent="error"><MessageBarBody>{answer.error}{answer.hint ? ` ${answer.hint}` : ""}</MessageBarBody></MessageBar>
      )}
      {answer && !answer.error && <Body1>{answer.words}</Body1>}
      {answer?.trademarks && <Caption1 as="p">{answer.trademarks}</Caption1>}
      {answer?.note && <Caption1>{answer.note}</Caption1>}
    </section>
  );
}
