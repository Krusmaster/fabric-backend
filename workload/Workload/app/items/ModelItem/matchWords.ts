/**
 * MLC (docs/SMOOTH/MULTI-SOURCE-WORKLOAD.md, round MLC): the links between systems, as the review file keeps them
 * (`matches`, written by fabric_backend/workload_api.with_matches from fabric_backend/cross_match.py). Pure functions:
 * the Check line, the Decide cards' words, and a tap applied to the review file. Accept is offered only for a match
 * whose `offer` is "accept" (at least 95 % found); the engine refuses any other Accept and never builds from it.
 */
import type { ReviewFile, ReviewStatus } from "./ModelItemDefinition";

export type MatchOffer = "accept" | "finding" | "review" | "not_counted";

export interface MatchSide {
  schema: string;
  system: string;
  table: string;
  column: string;
}

export interface MatchItem {
  id: string;
  type: "match";
  rule: string;
  rule_name: string;
  class: "key" | "review";
  from: MatchSide;
  to: MatchSide;
  why: string;
  offer: MatchOffer;
  line: string;
  evidence?: string[];
  warnings?: string[];
  counts?: Record<string, number | string>;
  not_counted?: string;
  review: "proposed" | "accepted" | "rejected";
  reason?: string;
}

export interface SharedEntity {
  entity: string;
  systems: string[];
  links: string[];
  line: string;
}

/** The engine's wording, word for word (cross_match.WORDING): never "every link". */
export const MATCH_WORDING =
  "If a link is in the rows, by a shared key or identifier, the check finds it and counts it; weaker matches go to you for review.";

export function matchesOf(review?: ReviewFile | null): MatchItem[] {
  const m = (review as { matches?: unknown } | null | undefined)?.matches;
  return Array.isArray(m) ? (m as MatchItem[]) : [];
}

export function sharedOf(review?: ReviewFile | null): SharedEntity | undefined {
  return (review as { shared?: SharedEntity } | null | undefined)?.shared ?? undefined;
}

/** Check's one line (at most 25 words): how many links can be accepted, how many are findings, how many to review. */
export function matchCheckLine(review?: ReviewFile | null): string | undefined {
  const items = matchesOf(review);
  if (!items.length) return undefined;
  const n = (o: MatchOffer) => items.filter((m) => m.offer === o).length;
  const systems = new Set(items.flatMap((m) => [m.from.schema, m.to.schema])).size;
  const plural = (k: number, one: string, many: string) => `${k} ${k === 1 ? one : many}`;
  return `Between ${systems} systems: ${plural(n("accept"), "link", "links")} to accept, ${plural(n("finding"), "finding", "findings")}, ${n("review")} for review.`;
}

export const OFFER_WORDS: Record<MatchOffer, string> = {
  accept: "Holds: 95 % or more found",
  finding: "A finding, not a link",
  review: "For your review",
  not_counted: "Not counted",
};

/** The tap on one match, applied to the review file. Accept is ignored unless the match's offer is "accept". */
export function decideMatch(review: ReviewFile, id: string, status: Extract<ReviewStatus, "accepted" | "rejected" | "proposed">): ReviewFile {
  const items = matchesOf(review);
  if (!items.some((m) => m.id === id)) return review;
  const next = items.map((m) =>
    m.id !== id ? m : status === "accepted" && m.offer !== "accept" ? m : { ...m, review: status, reason: status === "rejected" ? "Kept apart" : "" }
  );
  const accepted = next.filter((m) => m.review === "accepted" && m.offer === "accept");
  const systems: string[] = [];
  for (const m of accepted) for (const s of [m.from.schema, m.to.schema]) if (!systems.includes(s)) systems.push(s);
  const shared: SharedEntity | undefined = accepted.length
    ? { entity: "Customer", systems, links: accepted.map((m) => m.id),
        line: `Customer across ${systems.join(", ")}: ${accepted.length} accepted ${accepted.length === 1 ? "link" : "links"}.` }
    : undefined;
  const out: ReviewFile = { ...review, matches: next };
  if (shared) out.shared = shared;
  else delete (out as { shared?: unknown }).shared;
  return out;
}
