/**
 * DEC1: the links between two systems' documents (rules D0 declared and D1 reference field), as the review file keeps
 * them (`document_links`, written by fabric_backend/workload_api.with_document_links from fabric_backend/document_links.py,
 * rounds DL1, DL2 and XL2). Pure functions: Check's line, a card's parts and a tap applied to the review file.
 * Every sentence a card shows is the engine's own (document_links.line, evidence and company_lines); the editor only
 * picks which of them to show where. Accept is offered only where the engine's `offer` is "accept" (95 % or more, 10 or
 * more values, a unique number, and no company with 10 or more values below 95 %); the engine refuses any other Accept
 * (document_links.decide and merge) and builds only an accepted link, as a bridge table in gold.
 */
import type { ReviewFile, ReviewStatus } from "./ModelItemDefinition";

export type DocumentLinkOffer = "accept" | "finding" | "not_counted";

export interface DocumentLinkSide {
  schema: string;
  system: string;
  /** the system's name as the engine says it ("Salesforce") */
  system_name?: string;
  table: string;
  concept?: string;
  /** the column a number is unique within (CONO, MANDT, ORG_ID), or null */
  company?: string | null;
  column: string;
}

/** XL2: the card's per-company part: lines and counts per company, each company named by rank, never by its code. */
export interface DocumentLinkCompanies {
  column: string;
  rule: string;
  rule_words?: string;
  count?: number;
  judged?: number;
  below?: string[];
  lines: string[];
  not_counted?: string;
}

export interface DocumentLinkItem {
  id: string;
  type: "document_link";
  rule: string;
  rule_name: string;
  norm?: string;
  norm_words?: string;
  from: DocumentLinkSide;
  to: DocumentLinkSide;
  why: string;
  offer: DocumentLinkOffer;
  line: string;
  evidence?: string[];
  warnings?: string[];
  counts?: Record<string, number | string | boolean>;
  companies?: DocumentLinkCompanies;
  /** the bridge table Accept builds in gold (only when the offer is "accept") */
  bridge?: string;
  not_counted?: string;
  review: "proposed" | "accepted" | "rejected";
  reason?: string;
}

/** The engine's wording, word for word (document_links.WORDING). */
export const DOCUMENT_LINK_WORDING =
  "A link between two systems' documents is found by a column that holds the other system's number, counted on the rows; you decide. A link that holds for 95 % or more, with 10 or more values and a unique number, can be accepted and is built as a bridge table; no amount is summed across it.";

/** The badge, in the engine's words (document_links.line's tail). */
export const DOCUMENT_OFFER_WORDS: Record<DocumentLinkOffer, string> = {
  accept: "Accept is offered",
  finding: "A finding, not a link",
  not_counted: "Not counted",
};

export function documentLinksOf(review?: ReviewFile | null): DocumentLinkItem[] {
  const m = (review as { document_links?: unknown } | null | undefined)?.document_links;
  return Array.isArray(m) ? (m as DocumentLinkItem[]) : [];
}

function plural(n: number, one: string, many: string): string {
  return `${n} ${n === 1 ? one : many}`;
}

/** Check's one line, as document_links.summary says it: "Between documents: 1 link to accept, 5 findings." */
export function documentLinkCheckLine(review?: ReviewFile | null): string | undefined {
  const items = documentLinksOf(review);
  if (!items.length) return undefined;
  const n = (o: DocumentLinkOffer) => items.filter((m) => m.offer === o).length;
  const nc = n("not_counted");
  return `Between documents: ${plural(n("accept"), "link", "links")} to accept, ${plural(n("finding"), "finding", "findings")}`
    + `${nc ? `, ${nc} not counted` : ""}.`;
}

/** The two documents: "Salesforce sfdc.Order.OrderReferenceNumber → Infor M3 m3.OOHEAD". */
export function documentsOf(m: DocumentLinkItem): string {
  const side = (s: DocumentLinkSide, col: boolean) => `${s.system_name ? `${s.system_name} ` : ""}${s.table}${col ? `.${s.column}` : ""}`;
  return `${side(m.from, true)} → ${side(m.to, false)}`;
}

/** The bridge Accept would build, in the gold schema the build writes to (gold unless the item chose another). */
export function bridgeOf(m: DocumentLinkItem, gold = "gold"): string | undefined {
  return m.offer === "accept" && m.bridge ? `${gold}.${m.bridge}` : undefined;
}

/** The engine's own sentence on what Accept does, or why it is not offered (the last line of document_links.evidence). */
export function offerSentence(m: DocumentLinkItem): string | undefined {
  const ev = m.evidence ?? [];
  return ev.find((e) => e.startsWith("Accept builds the bridge")) ?? ev.find((e) => e.startsWith("Not offered:"))
    ?? ev.find((e) => e.startsWith("Not counted:"));
}

/** The evidence a card shows under "The counts": the engine's lines less the ones the card already shows. */
export function countsLines(m: DocumentLinkItem): string[] {
  const shown = new Set([offerSentence(m), ...(m.companies?.lines ?? [])]);
  return (m.evidence ?? []).filter((e) => !shown.has(e));
}

/** Decide's line over the cards: the bridges Create builds from the accepted links (document_links.dry_run's words). */
export function documentLinkAcceptedLine(review?: ReviewFile | null, gold = "gold"): string {
  const items = documentLinksOf(review);
  const acc = items.filter((m) => m.review === "accepted" && m.offer === "accept");
  if (!acc.length) {
    const found = items.filter((m) => m.offer === "accept").length;
    return `No document link is accepted: no bridge is built${found ? ` (${found} can be accepted in Decide).` : "."}`;
  }
  const names = acc.map((m) => m.bridge).filter(Boolean).join(", ");
  return `${plural(acc.length, "accepted document link", "accepted document links")}: Create builds `
    + `${plural(acc.length, "bridge table", "bridge tables")} in ${gold}${names ? ` (${names})` : ""}: one row per pair, no amount; `
    + "measures stay on their own fact.";
}

/** The tap on one document link, applied to the review file. Accept is ignored unless the link's offer is "accept". */
export function decideDocumentLink(review: ReviewFile, id: string,
  status: Extract<ReviewStatus, "accepted" | "rejected" | "proposed">): ReviewFile {
  const items = documentLinksOf(review);
  if (!items.some((m) => m.id === id)) return review;
  const next = items.map((m) =>
    m.id !== id ? m : status === "accepted" && m.offer !== "accept" ? m : { ...m, review: status, reason: status === "rejected" ? "Left out" : "" }
  );
  return { ...review, document_links: next };
}

/** The dry run's word on the document links (POST /build's document_links, document_links.dry_run). */
export interface DocumentLinksAnswer {
  built: string[];
  builds?: string[];
  line: string;
}
