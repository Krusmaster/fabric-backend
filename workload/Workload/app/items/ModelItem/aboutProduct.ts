/**
 * DPO1: "About this data product" (fabric_backend/product_about.py is the engine's side). What a person types on the
 * Data product page: the purpose, the stated refresh and where questions go, kept in outputs.json `about`. The owner
 * stays where the page already keeps it (`product.owner`, ED2/ED3) and is sent along. The contract is not typed: the
 * keys with their rules and last checks and the tables and columns, read from review.json.
 *
 * Empty fields are never written: with none set, outputs.json, every request and every answer are as before.
 */
import type { OutputsDefinition, ReviewFile } from "./ModelItemDefinition";

export interface AboutRecord {
  purpose?: string;
  refresh?: string;
  contact?: string;
  /** when and by whom it was last saved */
  at?: string;
  by?: string;
}

/** What the engine reads (product_about.clean): the typed fields and the owner. */
export interface AboutRequest {
  purpose?: string;
  refresh?: string;
  contact?: string;
  owner?: string;
}

export const ABOUT_LIMITS = { purpose: 300, refresh: 80, contact: 120 } as const;
export const REFRESH_CHOICES = ["daily", "hourly", "on demand"] as const;
const TYPED = ["purpose", "refresh", "contact"] as const;

const oneLine = (v: unknown): string => (typeof v === "string" ? v.split(/\s+/).filter(Boolean).join(" ") : "");

/** outputs.json's `about`, read safely: only text fields within their limits; undefined when nothing typed is left. */
export function cleanAbout(raw: unknown): AboutRecord | undefined {
  if (!raw || typeof raw !== "object") return undefined;
  const r = raw as Record<string, unknown>;
  const out: AboutRecord = {};
  for (const k of TYPED) {
    const v = oneLine(r[k]).slice(0, ABOUT_LIMITS[k]);
    if (v) out[k] = v;
  }
  if (!TYPED.some((k) => out[k])) return undefined;
  if (typeof r.at === "string" && r.at) out.at = r.at;
  if (typeof r.by === "string" && r.by) out.by = r.by;
  return out;
}

/** outputs.json with the About saved (empty fields dropped; all empty removes `about`). */
export function withAbout(outputs: OutputsDefinition, fields: AboutRequest, by: string, at: string): OutputsDefinition {
  const kept = cleanAbout({ ...fields, at, by: by || undefined });
  const { about: _old, ...rest } = outputs;
  return kept ? { ...rest, about: kept } : rest;
}

/** What the requests carry: the typed fields and the owner, or undefined (nothing sent) when nothing is typed. */
export function aboutRequest(outputs: OutputsDefinition): AboutRequest | undefined {
  const a = cleanAbout(outputs.about);
  if (!a) return undefined;
  const owner = oneLine(outputs.product?.owner ?? "");
  return { ...(a.purpose ? { purpose: a.purpose } : {}), ...(a.refresh ? { refresh: a.refresh } : {}),
    ...(a.contact ? { contact: a.contact } : {}), ...(owner ? { owner } : {}) };
}

/** Whether the page shows the section: the server offers it (KRUSGRAPH_DPO1), or the item already keeps an About. */
export function aboutShown(offered: boolean | undefined, outputs: OutputsDefinition): boolean {
  return !!offered || !!cleanAbout(outputs.about);
}

export function refreshWords(refresh: string): string {
  const r = refresh.trim();
  return (REFRESH_CHOICES as readonly string[]).includes(r.toLowerCase()) ? `${r}, as the owner states` : `\u201c${r}\u201d, as the owner states`;
}

export interface ContractKey { table: string; columns: string[]; rule: string; check: string; checkedAt?: string }
export interface AboutContract { keys: ContractKey[]; tables: { table: string; columns: string[] }[]; checkedOn?: string }

type Snapshot = { tables?: Record<string, { columns?: Record<string, string> }> };

/** The contract from review.json: each key with its rule and last check, the latest check's time, and the tables with
 * their columns. Names, rules and states only. */
export function aboutContract(review: ReviewFile | undefined): AboutContract {
  const snap = ((review?.snapshot as Snapshot) ?? {}).tables ?? {};
  const keys: ContractKey[] = (review?.items ?? []).filter((i) => i.type === "key" && i.table && i.columns?.length && i.review !== "rejected")
    .map((i) => ({ table: i.table!, columns: [...i.columns], rule: i.rule, check: i.check?.status ?? "not_checked",
      ...(i.check?.checked_at ? { checkedAt: i.check.checked_at } : {}) }));
  const dates = keys.map((k) => k.checkedAt).filter((d): d is string => !!d).sort();
  return {
    keys,
    tables: Object.keys(snap).sort((a, b) => a.localeCompare(b)).map((t) => ({ table: t, columns: Object.keys(snap[t]?.columns ?? {}) })),
    ...(dates.length ? { checkedOn: dates[dates.length - 1] } : {}),
  };
}

const CHECK_WORDS: Record<string, string> = { passed: "holds", failed: "fails", stale: "stale (the table changed)", not_checked: "not counted" };

export function checkWords(state: string): string {
  return CHECK_WORDS[state] ?? state;
}
