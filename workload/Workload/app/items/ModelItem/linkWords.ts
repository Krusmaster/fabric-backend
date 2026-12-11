/**
 * MLD (docs/SMOOTH/MULTI-SOURCE-WORKLOAD.md, round MLD): the links between the schemas of one plan, as the review file
 * keeps them (`cross_links`, written by fabric_backend/workload_api.with_links from fabric_backend/cross_links.py).
 * Rules X2 (name and key) and X3 (counted on the rows: 95 % or more of the values found and a unique target key); since
 * round MLE also X4 (a weaker name: the R3, R4 or R5 shape across schemas, counted the same way, 10 or more values).
 * Pure functions: the Check line, a card's words and a tap applied to the review file. Accept is offered only for a link
 * whose `offer` is "accept"; the engine refuses any other Accept and builds only accepted X3 and X4 links. Each link is shaped
 * as MLC's MatchItem, so Decide reuses MatchCard; its sides are said by their schemas.
 */
import type { ReviewFile, ReviewStatus } from "./ModelItemDefinition";
import type { MatchItem } from "./matchWords";

export interface LinkItem extends Omit<MatchItem, "type"> {
  type: "link";
  /** R1, R2 (a name), pack (the SAP pack's documented link), or for X4 R3, R4 or R5 (a weaker name, round MLE) */
  shape: string;
}

/** The engine's wording, word for word (cross_links.WORDING). */
export const LINK_WORDING =
  "Links between schemas are found by name and counted on the rows; you decide. A link that holds for 95 % or more with a unique key can be accepted; the rest stay findings. A weaker name also needs 10 or more values.";

export function linksOf(review?: ReviewFile | null): LinkItem[] {
  const m = (review as { cross_links?: unknown } | null | undefined)?.cross_links;
  return Array.isArray(m) ? (m as LinkItem[]) : [];
}

/** The schemas the links name, in the plan's order ("sales+crm+catalog"). */
function schemasOf(review: ReviewFile | null | undefined, items: LinkItem[]): string[] {
  const plan = String(review?.source?.schema ?? "").split(/[+,]/).map((x) => x.trim()).filter(Boolean);
  const named = [...new Set(items.flatMap((m) => [m.from.schema, m.to.schema]))];
  const rank = (x: string) => { const i = plan.findIndex((p) => p.toLowerCase() === x.toLowerCase()); return i < 0 ? plan.length : i; };
  return named.sort((a, b) => rank(a) - rank(b));
}

function andList(words: string[]): string {
  return words.length <= 1 ? (words[0] ?? "") : `${words.slice(0, -1).join(", ")} and ${words[words.length - 1]}`;
}

/** Check's one line (at most 25 words): "Between sales, crm and catalog: 5 links to accept, 5 findings." */
export function linkCheckLine(review?: ReviewFile | null): string | undefined {
  const items = linksOf(review);
  if (!items.length) return undefined;
  const n = (o: string) => items.filter((m) => m.offer === o).length;
  const plural = (k: number, one: string, many: string) => `${k} ${k === 1 ? one : many}`;
  const counted = n("not_counted");
  return `Between ${andList(schemasOf(review, items))}: ${plural(n("accept"), "link", "links")} to accept, `
    + `${plural(n("finding"), "finding", "findings")}${counted ? `, ${counted} not counted` : ""}.`;
}

/** Decide's line over the cards: what Create builds from the accepted links. */
export function linkAcceptedLine(review?: ReviewFile | null): string {
  const acc = linksOf(review).filter((m) => m.review === "accepted" && m.offer === "accept");
  if (!acc.length) return "No link between schemas is accepted: none is built.";
  return `${acc.length} accepted ${acc.length === 1 ? "link" : "links"} between schemas: Create builds ${acc.length === 1 ? "it" : "them"} in the model, the ontology, the views and GraphQL.`;
}

/** The tap on one link, applied to the review file. Accept is ignored unless the link's offer is "accept". */
export function decideLink(review: ReviewFile, id: string, status: Extract<ReviewStatus, "accepted" | "rejected" | "proposed">): ReviewFile {
  const items = linksOf(review);
  if (!items.some((m) => m.id === id)) return review;
  const next = items.map((m) =>
    m.id !== id ? m : status === "accepted" && m.offer !== "accept" ? m : { ...m, review: status, reason: status === "rejected" ? "Left out" : "" }
  );
  return { ...review, cross_links: next };
}

/** The dry run's word on the links between schemas (POST /build's cross_links). */
export interface CrossLinksAnswer {
  built: string[];
  links?: string[];
  line: string;
}
