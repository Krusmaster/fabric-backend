/**
 * MLC (docs/SMOOTH/MULTI-SOURCE-WORKLOAD.md, round MLC): the links between systems, as the review file keeps them
 * (`matches`, written by fabric_backend/workload_api.with_matches from fabric_backend/cross_match.py). Pure functions:
 * the Check line, the Decide cards' words, and a tap applied to the review file. Accept is offered only for a match
 * whose `offer` is "accept" (at least 95 % found); the engine refuses any other Accept and never builds from it.
 * MLC2: a schema that is a recognised source system is said by the system's name ("Dynamics 365"), the name
 * cross_match.py recognised its customer master by (`system_name`, else `system` without its bracket); any other schema
 * by its own name. The Check and Decide lines are at outcome level: no column name; the columns are in the details.
 */
import type { ReviewFile, ReviewStatus } from "./ModelItemDefinition";

export type MatchOffer = "accept" | "finding" | "review" | "not_counted";

export interface MatchSide {
  schema: string;
  system: string;
  /** MLC2: the system's name as the editor says it ("Dynamics 365"); absent in a review written before MLC2 */
  system_name?: string;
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
  /** MLC2: {schema: system name} */
  names?: Record<string, string>;
  links: string[];
  line: string;
}

/** MLC2: the dry run's word on the shared Customer (POST /build's shared_customer): what Create builds of it */
export interface SharedCustomerAnswer {
  shared: { systems: string[]; names?: Record<string, string>; line: string } | null;
  line: string;
  create?: string;
  builds_shared?: boolean;
  builds?: string[];
  survivorship?: { rule: string; order: string[]; line: string };
  never_joined?: string[];
}

/** MLC2: the system's name for one side of a match; the schema's own name when no customer master was recognised. */
export function systemName(side: Pick<MatchSide, "schema" | "system" | "system_name">): string {
  if (side.system_name) return side.system_name;
  if (side.system && side.system !== side.schema) return side.system.split(" (")[0];
  return side.schema;
}

/** MLC2: {schema: system name} of every schema the review's matches (and its shared Customer) name. */
export function systemNames(review?: ReviewFile | null): Record<string, string> {
  const out: Record<string, string> = { ...(sharedOf(review)?.names ?? {}) };
  for (const m of matchesOf(review)) for (const s of [m.from, m.to]) if (s?.schema && !out[s.schema]) out[s.schema] = systemName(s);
  return out;
}

/** MLC2: a schema said as its system's name when it is a recognised source system, else as itself. */
export function nameOf(schema: string, names: Record<string, string>): string {
  return names[schema] ?? schema;
}

/** "A", "A and B", "A, B and C" */
export function andList(words: string[]): string {
  const w = words.filter(Boolean);
  return w.length <= 1 ? (w[0] ?? "") : `${w.slice(0, -1).join(", ")} and ${w[w.length - 1]}`;
}

const OUTCOME: Record<string, string> = { M0: "by a stored customer number", M1: "by an official identifier", M2: "by customer number",
  M5: "by name", M6: "by web domain" };
const TAIL: Record<MatchOffer, string> = { accept: "Accept is offered.", finding: "A finding, not a link.", review: "For your review.",
  not_counted: "Not counted." };

/** MLC2: a card's main line at outcome level (no column name): "34 of 35 Dynamics 365 customers found in Infor M3 (97 %),
 * by customer number. Accept is offered." From the counts; the engine's own line when there are none. */
export function matchLine(m: MatchItem): string {
  const k = m.counts as Record<string, number> | undefined;
  if (!k || m.offer === "not_counted" || typeof k.a_found !== "number") return m.line;
  const back = m.rule === "M1" && (k.share_ba ?? 0) > (k.share_ab ?? 0);
  const [found, filled, a, b] = back ? [k.b_found, k.b_filled, m.to, m.from] : [k.a_found, k.a_filled, m.from, m.to];
  const pct = Math.round(100 * (k.share ?? 0));
  return `${found} of ${filled} ${systemName(a)} customers found in ${systemName(b)} (${pct} %), ${OUTCOME[m.rule] ?? "by a rule"}. ${TAIL[m.offer]}`;
}

/** MLC2: rows that match several rows, at outcome level ("1 Dynamics 365 customer matches more than one Infor M3 customer:
 * never joined."); the engine's warnings, with the table names, stay in the details. */
export function neverJoined(m: MatchItem): string[] {
  const k = m.counts as Record<string, number> | undefined;
  if (!k) return [];
  const say = (n: number, a: string, b: string) => `${n} ${a} ${n === 1 ? "customer matches" : "customers match"} more than one ${b} customer: never joined.`;
  const out: string[] = [];
  if (k.a_multi) out.push(say(k.a_multi, systemName(m.from), systemName(m.to)));
  if (m.rule === "M1" && k.b_multi) out.push(say(k.b_multi, systemName(m.to), systemName(m.from)));
  return out;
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
  const names = systemNames(review);
  const systems = ordered(review, [...new Set(items.flatMap((m) => [m.from.schema, m.to.schema]))]);
  const plural = (k: number, one: string, many: string) => `${k} ${k === 1 ? one : many}`;
  return `Between ${andList(systems.map((x) => nameOf(x, names)))}: ${plural(n("accept"), "link", "links")} to accept, ${plural(n("finding"), "finding", "findings")}, ${n("review")} for review.`;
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
  const seen: string[] = [];
  for (const m of accepted) for (const s of [m.from.schema, m.to.schema]) if (!seen.includes(s)) seen.push(s);
  const systems = ordered(review, seen);
  const all = systemNames(review);
  const names = Object.fromEntries(systems.map((x) => [x, nameOf(x, all)]));
  const shared: SharedEntity | undefined = accepted.length
    ? { entity: "Customer", systems, names, links: accepted.map((m) => m.id),
        line: `Customer across ${andList(systems.map((x) => names[x]))}: ${accepted.length} accepted ${accepted.length === 1 ? "link" : "links"}.` }
    : undefined;
  const out: ReviewFile = { ...review, matches: next };
  if (shared) out.shared = shared;
  else delete (out as { shared?: unknown }).shared;
  return out;
}

/** MLC2: schemas in the plan's order (the review's source schema, "d365+sfdc+m3+ebs"), the order survivorship follows. */
function ordered(review: ReviewFile | null | undefined, schemas: string[]): string[] {
  const plan = String((review as { source?: { schema?: string } } | null | undefined)?.source?.schema ?? "")
    .split(/[+,]/).map((x) => x.trim().toLowerCase()).filter(Boolean);
  const rank = (x: string) => { const i = plan.indexOf(x.toLowerCase()); return i < 0 ? plan.length : i; };
  return schemas.map((x, i) => [x, i] as const).sort((a, b) => rank(a[0]) - rank(b[0]) || a[1] - b[1]).map(([x]) => x);
}
