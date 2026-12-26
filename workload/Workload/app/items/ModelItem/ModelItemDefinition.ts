/**
 * The Krusgraph item's item definition: what Fabric stores for the item (docs/WORKLOAD-FEASIBILITY.md section 3).
 *
 * Four text parts, each JSON with its own version so an older definition restored from Git can be read and migrated:
 *   review.json   the review file the engine wrote (fabric_backend/review.py): plan, each key and relationship with its
 *                 rule, review status and check status. Names, types, rules, decisions and counts only: never a row
 *                 value, a token or a secret. Its own format and version come from the engine.
 *   source.json   which lakehouse and schema the model reads
 *   outputs.json  what to build (n174: every output the MCP tools build), the ids of what was created, and the data
 *                 product that bundles them (name, items, owner not chosen yet, the plan's version)
 *   item.json     the definition format version and the editor's last view
 *   scan.json     PRESCAN1 (only with the engine's KRUSGRAPH_PRESCAN on): the names pass over the item's workspace
 *                 (fabric_backend/prescan.py): source, table and key names with their rule ids, fingerprints and the
 *                 time each source was read. Never a row value. Absent until a names pass ran, so an item without it is
 *                 saved exactly as before.
 *
 * Pure functions, no React and no Fabric client, so they run in unit tests (ModelItemDefinition.test.ts).
 */

import type { MapData } from "./cardMap";
import type { SchemasAnswer } from "./engineClient";
import { cleanRoles } from "./roleWords";
import { AboutRecord, cleanAbout } from "./aboutProduct";

export const DEFINITION_VERSION = 1;
export const ITEM_FORMAT = "krusgraph-model";
export const PARTS = {
  review: "review.json",
  source: "source.json",
  outputs: "outputs.json",
  item: "item.json",
  scan: "scan.json",   // PRESCAN1: written only when the item has a scan (ScanFile)
} as const;

export type ModelView = "empty" | "review" | "outputs" | "preview" | "result" | "product" | "lifecycle" | "cleanup";
export type ReviewStatus = "proposed" | "accepted" | "rejected" | "open";

/** One key or relationship of the review file, as review.py writes it. */
export interface ReviewItem {
  id: string;
  type: "key" | "relationship";
  rule: string;
  columns: string[];
  table?: string;
  source?: string;
  target?: string;
  target_columns?: string[];
  review: ReviewStatus;
  reason?: string;
  check?: { status: string; verdict?: string; checked_at?: string; result?: Record<string, number> };
  proposed?: { columns: string[]; rule: string };
}

/** The review file (format "krusgraph-review"); only the fields the editor reads are typed. */
export interface ReviewFile {
  format: "krusgraph-review";
  version: number;
  plan_id: string;
  source: { platform?: string; source?: string; schema?: string };
  items: ReviewItem[];
  open_questions?: { about: string; question: string }[];
  [key: string]: unknown;
}

export interface SourceDefinition {
  version: number;
  platform: "fabric";
  workspaceId: string;
  itemId: string;
  itemType: string;
  displayName: string;
  /** The schema every request sends; MLA: several schemas of one lakehouse joined by "+" (`sap+crm`), which an editor
   * from before MLA sends unchanged and the engine plans as one */
  schema: string;
  /** MLA: the ticked schemas in the order shown, kept when there are two or more; `schema` is them joined by "+". Absent
   * with one schema (an item saved before MLA, or one schema ticked): schemasOf reads it from `schema`. The item's
   * DEFINITION_VERSION stays 1: the field is optional and `schema` keeps its meaning. */
  schemas?: string[];
  /** n201: for a read-only source, the lakehouse the build writes to; absent means the workspace's first (the default).
   * n221: also the lakehouse of the build's workspace when the source is in another one; workspaceId says which
   * workspace it is in (absent: the source's) */
  target?: { itemId: string; displayName: string; workspaceId?: string };
  /** n221: where the outputs are built: this item's workspace (absent, the default) or the source's */
  buildIn?: "item" | "source";
  /** n221: the lakehouse Create may make in the build's workspace for silver and gold (ticked by the person) */
  createLakehouse?: string;
  /** WB5: a CSN file chosen in the editor (csnUpload.ts), sent with review and check; kept only here */
  csn?: { name: string; csn: Record<string, unknown> };
  /** MLB1: several lakehouses, every one in the order added, the first being this source's own (kept in step with
   * itemId and schemas on save, syncLakehouses). Absent with one lakehouse, so such an item is saved exactly as before.
   * Until the shortcuts are created (round MLB2) the fields above still describe the first lakehouse. */
  sources?: LakehouseRef[];
  /** MLB1: where the lakehouses meet: a schema-enabled lakehouse the person chose, or a new one (`create`); absent: the
   * one the dry run suggests (rule L2), else a new one */
  product?: { workspaceId: string; itemId?: string; displayName: string; create?: true };
}

/** MLB1: one lakehouse of several: where it is and its ticked schemas. */
export interface LakehouseRef {
  workspaceId: string;
  itemId: string;
  displayName: string;
  schemas: string[];
  /** FIX1: the workspace's name as the picker gave it (for the engine's lookup and the "another workspace" line) */
  workspaceName?: string;
}

/** MLB1: at most this many lakehouses, and this many schemas in all: one shortcut each, and Learn's "A single OneLake
 * path supports up to 10 shortcuts". */
export const MAX_LAKEHOUSES = 10;

export interface CreatedItem {
  type: string;
  id: string;
  name: string;
  workspace: string;
  /** n174: which output made it (silver_notebook, semantic_model, ...); absent in phase 1's API for GraphQL */
  output?: string;
  /** n180: the plan it was built from (absent for items built before n180: "plan unknown") */
  plan?: PlanMark;
  /** ED3: a notebook's default lakehouse (its id): where Run now's preview reads the table the notebook wrote */
  attached?: string;
  /** n185: a data agent Krusgraph published in Fabric */
  published?: boolean;
  /** W4: what a data agent reads (workload_api._created_ids): the layer first, and whether the source until it is filled */
  reads?: { layer: "silver" | "gold" | "source"; schema: string; fallback?: boolean };
  /** n197: in the data product, an item an earlier Create of this item built */
  earlier?: boolean;
  /** n198: a leftover adopted on the Data product page: when and by whom */
  adopted_at?: string;
  adopted_by?: string;
}

/** n198: an item Retire deleted from Fabric (product_life.retire): out of created, kept here with when and by whom. */
export interface RemovedItem {
  id: string;
  type: string;
  name: string;
  workspace: string;
  output?: string;
  removed_at: string;
  by: string;
}

/** ARCH1: what Archive did to one item (archive.py): the folder before, each schedule as it was, the saved definition
 * (left out when too large to keep here; its digest stays) and a digest of its own fields, which Restore checks. */
export interface ArchiveReceipt {
  action: "archive";
  receipt_id: string;
  item: { id: string; type: string; name: string; workspace: string; output?: string | null };
  folder_before: string | null;
  archive_folder: { id: string; name: string };
  schedules: { id: string; enabled: boolean; configuration?: unknown; switched_off: boolean }[];
  definition_digest: string;
  definition?: { parts: { path: string; payload: string; payloadType?: string }[] };
  at: string;
  by: string;
}

/** n180: what an output was built from (workload_api.plan_mark): the review's plan id and schema fingerprint, the exact
 * schema name and the number of links left after the review. */
export interface PlanMark {
  plan_id?: string;
  schema_fingerprint?: string;
  schema?: string;
  links?: number;
}

export interface OutputChoice {
  /** phase 1: "graphql"; n174: every kind of engineClient.OutputKind */
  type: string;
  name: string;
  enabled: boolean;
  writable?: false;
  /** a report's existing semantic model; empty for the model this item builds */
  model?: string;
  /** n181: the App (Rayfin, preview)'s ticked key figures, list pages and charts (option ids); absent: the defaults.
   * n189: its filters, each chart's type, the order of the pages and the accent */
  app?: {
    kpis: string[]; tables: string[]; charts: string[]; filters?: string[];
    chart_types?: Record<string, "bar" | "line" | "table">; page_order?: string[]; accent?: string;
  };
  /** n209: the App's last package (dry run or Create): the choices it was made with, its pages, the package and the
   * one command (appWords.AppPackageRecord), so an App built earlier shows them on reopen; absent before n209 */
  app_package?: AppPackageStored;
  /** n185: the pipeline's Run once and Schedule (both off unless ticked) */
  jobs?: { run_once: boolean; schedule: { every: "day" | "hours"; at: string; hours?: number; time_zone: string; start?: string } | null };
  /** n185: the data agent's layer and its Publish / Microsoft 365 Copilot ticks (both off unless ticked) */
  agent?: { layer: "silver" | "gold" | "source"; publish: boolean; copilot: boolean };
  /** BL58: the semantic model's ticked row-level security roles, by the column each filters on (roleWords.ts); absent or
   * empty: none, the default, and the request is as before */
  roles?: string[];
}

/** n209: as appWords.AppPackageRecord; read through appWords.readAppRecord, which checks its shape. */
export interface AppPackageStored {
  name: string;
  at?: string;
  dry_run?: boolean;
  chosen: { kpis: string[]; tables: string[]; charts: string[]; filters?: string[]; chart_types?: Record<string, "bar" | "line" | "table">;
    page_order?: string[]; accent?: string };
  labels?: Record<string, string>;
  pages?: { id: string; title: string; shows: string[] }[];
  package?: { filename: string; zip_base64: string };
  one_command?: { command: string; steps: string[]; why?: string };
  commands?: { step: string; command: string }[];
}

/** n209: an App choice's ticks and package record, kept only when they have the shape the editor writes (an older or
 * hand-edited outputs.json with something else reads as no choices: the defaults, as before). */
export function cleanChoice(c: OutputChoice): OutputChoice {
  const lists = (x: unknown): boolean => !!x && typeof x === "object"
    && ["kpis", "tables", "charts"].every((k) => Array.isArray((x as Record<string, unknown>)[k]));
  const { app, app_package, roles, ...rest } = c;
  const keptRoles = c.type === "semantic_model" ? cleanRoles(roles) : undefined;   // BL58: column names only
  return {
    ...rest,
    ...(keptRoles ? { roles: keptRoles } : {}),
    ...(app !== undefined && lists(app) ? { app } : {}),
    ...(app_package && typeof app_package === "object" && typeof app_package.name === "string" && lists(app_package.chosen) ? { app_package } : {}),
  };
}

/** n185: the runs Create started and the schedules it made, so a later cleanup can remove the schedule. */
export interface PipelineJobsRecord {
  runs: { run_id: string; pipeline_id: string; pipeline: string; workspace: string; started?: string; status: string; at: string }[];
  schedules: { id: string; pipeline_id: string; pipeline: string; workspace: string; every: string; at?: string; hours?: number;
    time_zone?: string; start?: string; next_run?: string; mode?: string; recorded: string }[];
}

/** n174: the data product that bundles what the item built: only what the engine answered (workload_api._product). */
export interface ProductDefinition {
  name: string;
  owner: string | null;
  owner_note?: string;
  /** n198: when and by whom the owner was chosen on the Data product page */
  owner_set?: { at: string; by: string };
  plan: { plan_id?: string; schema_fingerprint?: string; review_version?: number };
  items: CreatedItem[];
  domains: { name: string; tables: string[]; why?: string }[];
  built_at?: string;
}

export interface OutputsDefinition {
  version: number;
  outputs: OutputChoice[];
  created: CreatedItem[];
  /** n174: optional, so a version 1 file without it reads as before */
  product?: ProductDefinition;
  /** n184: the finish of the last Create (createWords.LastCreate), so reopening shows it with its date; optional */
  last_create?: LastCreateStored;
  /** n185: run ids and schedule ids of the pipeline (jobsWords.recordRun / recordSchedule); optional */
  pipeline_jobs?: PipelineJobsRecord;
  /** n197: items a Create step sent before its answer came (createRun.withPending); adopted when Fabric finishes them */
  pending?: { output: string; type: string; name: string; at?: string }[];
  /** n197: the Create in progress or last run: its id, outputs and operation ids (createRun.CreateRunRecord) */
  create_run?: unknown;
  /** n198: items Retire deleted from Fabric, with when and by whom (productWords.withRemoved) */
  removed?: RemovedItem[];
  /** ARCH1: the receipts of Archive (fabric_backend/archive.py), one per archived item; Restore sends one back */
  archived?: ArchiveReceipt[];
  /** n222: the suggested data products the person ticked (productSuggestions.ts); optional */
  products?: { id: string; name: string }[];
  /** n225: the plan of the latest Create and when it ran (productWords.withPlan); optional */
  plan?: { plan_id: string; at: string };
  /** W2: how often Select tables now was clicked after the run (afterRun.MAX_SELECT_TRIES bounds it; UX1b: clicks only) */
  agent_tables?: { tries: number; at: string };
  /** W3: the milestones Onto has cheered in the latest Create (cheer.ts), so none cheers twice */
  cheered?: { create: string; said: string[] };
  /** FOLDER1: the workspace folder this item's Create built into (its id decides; the name is the one it had then) */
  folder?: { id: string; name: string; workspace?: string };
  /** MLB2: the schema shortcuts Create the shortcuts made in the product lakehouse (path, name and target; never a
   * token). Kept apart from `created`: a shortcut is not an output, opens nothing and Retire never deletes one. */
  shortcuts?: ShortcutRecord[];
  /** DPO1: About this data product, typed on the Data product page (aboutProduct.ts): purpose, stated refresh, contact */
  about?: AboutRecord;
}

/** MLB2: one schema shortcut Krusgraph made (engineClient.ShortcutMade). */
export interface ShortcutRecord {
  type: "Shortcut";
  id: string;
  name: string;
  workspace: string;
  path: string;
  target: { oneLake: { workspaceId: string; itemId: string; path: string } };
  /** MLF: the source's names, so the Data product page says where the shortcut points; absent in older records */
  source?: { workspace: string; lakehouse: string; schema: string };
}

/** n184: as createWords.LastCreate; read through createWords.readLastCreate, which checks its shape. */
export interface LastCreateStored {
  at: string;
  item: string;
  outputs: { output: string; label: string; name: string; state: string; reason?: string; refresh?: string }[];
}

export interface ItemSettings {
  version: number;
  format: typeof ITEM_FORMAT;
  view: ModelView;
  /** n173: Thinker's questions the person answered by keeping things as they are ({about: "keep"}). Optional, so a
   * version 1 definition without it reads as before. */
  answers?: Record<string, string>;
  /** n223: what the editor shows at once on reopening, before the engine has answered again: the last review's map and
   * the source's schema list. Names and counts only, as the review file; optional, so older definitions read as before. */
  cache?: ItemCache;
  /** W14: the last save's revision (autosave.ts); optional, so older definitions read as revision 0 */
  saved?: SavedMark;
}

/** W14: what item.json keeps about the last save: a number that grows with each save, when, and which editor session
 * (a random id, not a person, not a token). */
export interface SavedMark {
  rev: number;
  at: string;
  session: string;
}

/** W14: the mark kept only when it has the shape the editor writes. */
export function cleanSaved(x: unknown): SavedMark | undefined {
  const m = x as SavedMark;
  return m && typeof m === "object" && typeof m.rev === "number" && Number.isFinite(m.rev) && m.rev >= 0 && typeof m.at === "string"
    && typeof m.session === "string" ? { rev: Math.floor(m.rev), at: m.at, session: m.session } : undefined;
}

export interface ItemCache {
  map?: MapData;
  schemas?: { source: string; list: SchemasAnswer };
}

/** n223: the cache kept only when it has the shape the editor writes. */
export function cleanCache(x: unknown): ItemCache | undefined {
  if (!x || typeof x !== "object") return undefined;
  const c = x as ItemCache;
  const out: ItemCache = {};
  if (c.map && typeof c.map === "object" && Array.isArray((c.map as { tables?: unknown }).tables)) out.map = c.map;
  if (c.schemas && typeof c.schemas.source === "string" && Array.isArray(c.schemas.list?.schemas)) out.schemas = c.schemas;
  return out.map || out.schemas ? out : undefined;
}

export interface ModelDefinition {
  item: ItemSettings;
  source?: SourceDefinition;
  outputs: OutputsDefinition;
  review?: ReviewFile;
  /** PRESCAN1: the names pass (scan.json); absent unless the engine's switch is on and a pass ran */
  scan?: ScanFile;
}

/** PRESCAN1: one suggested data product of the names pass (fabric_backend/prescan.py `_cards`). */
export interface ScanSuggestion {
  id: string;
  name: string;
  source: string;
  source_name: string;
  source_type: string;
  schema: string;
  tables: string[];
  keys: { table: string; columns: string[]; rule: string; rule_words?: string }[];
  links: { source: string; columns: string[]; target: string; rule: string }[];
  open_items: string[];
  catalog?: string | null;
  reasons: string[];
  rank: { evidence: number; catalog_fit: number; summable: boolean; open: number };
}

/** PRESCAN1: one source as the names pass read it. */
export interface ScanSource {
  id: string;
  name: string;
  type: string;
  read_at: string;
  state: "read" | "saved" | "not_read";
  why?: string;
  kind?: string;
  schemas: { schema: string; fingerprint: string; tables: { name: string; fingerprint: string; columns: number; key?: string[]; key_rule?: string }[];
    links: { source: string; columns: string[]; target: string; rule: string }[]; suggestions: ScanSuggestion[] }[];
  not_read?: { schema: string; tables: number; why: string }[];
  changed?: { since?: string; schemas: Record<string, unknown>[] };
}

/** PRESCAN1: scan.json, as the engine's POST /workload/v1/scan answers it (`scan`). */
export interface ScanFile {
  version: number;
  kind: "krusgraph-scan";
  workspace: string;
  read_at?: string | null;
  limits: { sources: number; tables: number };
  sources: ScanSource[];
  suggestions: ScanSuggestion[];
  rank_rule?: string;
  next: { resume_from: number; left: number } | null;
}

/** PRESCAN1: scan.json kept only when it has the shape the engine writes; anything else reads as no scan. */
export function cleanScan(x: unknown): ScanFile | undefined {
  if (!x || typeof x !== "object") return undefined;
  const s = x as ScanFile;
  if (s.kind !== "krusgraph-scan" || typeof s.workspace !== "string" || !Array.isArray(s.sources) || !Array.isArray(s.suggestions)) return undefined;
  if (typeof s.version !== "number" || s.version > DEFINITION_VERSION) return undefined;
  return s;
}

/** The parts as the workload client sends and receives them (ItemDefinitionPart). */
export interface DefinitionPart {
  path: string;
  payload: string;
  payloadType: string;
}

export class DefinitionError extends Error {}

export function emptyDefinition(): ModelDefinition {
  return {
    item: { version: DEFINITION_VERSION, format: ITEM_FORMAT, view: "empty" },
    outputs: { version: DEFINITION_VERSION, outputs: [], created: [] },
  };
}

/** The default API name for a source: the lakehouse name plus _api, in the characters Fabric item names allow (the same
 * pattern as buildWords.defaultName, n184). */
export function defaultApiName(displayName: string): string {
  const base = (displayName || "model").replace(/[^A-Za-z0-9_]/g, "_").replace(/_+/g, "_").replace(/^_|_$/g, "") || "model";
  return `${base}_api`.slice(0, 123);
}

// ------------------------------------------------------------------ base64 that keeps non-ASCII names intact ------

export function encodeJson(value: unknown): string {
  const bytes = new TextEncoder().encode(JSON.stringify(value, null, 2));
  let bin = "";
  bytes.forEach((b) => (bin += String.fromCharCode(b)));
  return btoa(bin);
}

export function decodeJson<T = unknown>(payload: string): T {
  const bin = atob(payload);
  const bytes = Uint8Array.from(bin, (c) => c.charCodeAt(0));
  return JSON.parse(new TextDecoder().decode(bytes)) as T;
}

// ------------------------------------------------------------------ save -----------------------------------------------

/** The definition as parts to save. A part is left out until it has content (no review before a source is chosen). */
export function toParts(def: ModelDefinition): DefinitionPart[] {
  const part = (path: string, value: unknown): DefinitionPart => ({ path, payload: encodeJson(value), payloadType: "InlineBase64" });
  const parts = [part(PARTS.item, { ...def.item, version: DEFINITION_VERSION, format: ITEM_FORMAT })];
  if (def.source) parts.push(part(PARTS.source, { ...syncLakehouses(def.source), version: DEFINITION_VERSION }));   // MLB1
  parts.push(part(PARTS.outputs, { ...def.outputs, version: DEFINITION_VERSION }));
  if (def.review) parts.push(part(PARTS.review, def.review));
  if (def.scan) parts.push(part(PARTS.scan, def.scan));   // PRESCAN1: only once a names pass ran
  return parts;
}

// ------------------------------------------------------------------ load and migrate -----------------------------------

function versionOf(obj: { version?: unknown } | undefined, part: string): number {
  if (!obj) return DEFINITION_VERSION;
  const v = obj.version;
  if (v === undefined) return 1; // written before the field existed: read as version 1
  if (typeof v !== "number" || !Number.isInteger(v) || v < 1) {
    throw new DefinitionError(`${part} has an invalid version: ${JSON.stringify(v)}`);
  }
  if (v > DEFINITION_VERSION) {
    throw new DefinitionError(`${part} was saved by a newer Krusgraph (version ${v}); this editor reads version ${DEFINITION_VERSION}.`);
  }
  return v;
}

/** n185: outputs.json's pipeline_jobs, kept only when it has the shape the editor writes. */
export function isJobsRecord(x: unknown): x is PipelineJobsRecord {
  const v = x as PipelineJobsRecord;
  return !!v && typeof v === "object" && Array.isArray(v.runs) && Array.isArray(v.schedules)
    && v.schedules.every((s) => s && typeof s.id === "string") && v.runs.every((r) => r && typeof r.run_id === "string");
}

/** Version 1 is the first format, so migrating means filling defaults. Later versions add a step here per version. */
/** SC1: the source with a schema: a missing or empty one reads as dbo, the rule of every definition read from Fabric.
 * A draft recovered from this browser is not read through migrate, so it gets the same rule here (autosave.recover). */
export function withSchema<T extends { schema?: string; schemas?: string[] }>(source: T): T & { schema: string } {
  // MLA: `schemas` is the list, `schema` the same list joined by "+". An item saved before MLA has only `schema`; when the
  // two differ, `schemas` wins and `schema` is written again. Empty or broken names are dropped; nothing left reads as dbo.
  // One schema is kept exactly as before MLA: `schema` alone, no list.
  const listed = cleanSchemas(source.schemas);
  const text = typeof source.schema === "string" && source.schema.trim() ? source.schema : "";
  if (!listed.length && schemaParts(text).length <= 1) {
    if (text && source.schemas === undefined) return source as T & { schema: string };
    return oneSchema(source, text || "dbo");
  }
  const list = listed.length ? listed : schemaParts(text);
  return list.length > 1 ? { ...source, schema: list.join(SCHEMA_SEP), schemas: list } : oneSchema(source, list[0]);
}

function oneSchema<T extends { schemas?: string[] }>(source: T, schema: string): T & { schema: string } {
  const { schemas: _list, ...rest } = source;
  return { ...(rest as T), schema };
}

/** MLA: the separator of several schemas in `schema`, as the engine reads it (multi_schema.SEP). */
export const SCHEMA_SEP = "+";
/** MLA: at most this many schemas in one plan (the same cap as round MLB's shortcuts per OneLake path). */
export const MAX_SCHEMAS = 10;

/** MLA: the schema names in a `schema` text: ["sap", "crm"] for "sap+crm" (or "sap, crm"), [schema] for one name; repeats
 * (case aside) and empty parts go. The engine's multi_schema.parts. */
export function schemaParts(schema: string | undefined | null): string[] {
  return cleanSchemas(String(schema ?? "").replace(/,/g, SCHEMA_SEP).split(SCHEMA_SEP));
}

/** MLA: a saved list of schemas, its empty, repeated or broken entries dropped (a name holds no "+" or ","). */
export function cleanSchemas(list: unknown): string[] {
  if (!Array.isArray(list)) return [];
  const out: string[] = [];
  for (const x of list) {
    const n = typeof x === "string" ? x.trim() : "";
    if (n && !/[+,]/.test(n) && !out.some((o) => o.toLowerCase() === n.toLowerCase())) out.push(n);
  }
  return out;
}

/** MLA: the source with these schemas chosen (the order given): `schemas` the list, `schema` the text every request sends.
 * None chosen: both empty, and Find keys waits (SC1). */
export function chooseSchemas<T extends { schema?: string; schemas?: string[] }>(source: T, schemas: string[]): T & { schema: string } {
  const list = cleanSchemas(schemas);
  return list.length > 1 ? { ...source, schema: list.join(SCHEMA_SEP), schemas: list } : oneSchema(source, list[0] ?? "");
}

/** MLA: the source's schemas as a list: `schemas` when kept, else the parts of `schema` (one schema: [schema]). */
export function schemasOf(source: { schema?: string; schemas?: string[] } | undefined): string[] {
  if (!source) return [];
  const listed = cleanSchemas(source.schemas);
  return listed.length ? listed : schemaParts(source.schema);
}

/** MLA: a default name part for the schemas, "sap_crm" for "sap+crm" (an item name never holds "+"; multi_schema.slug). */
export function schemaSlug(schema: string | undefined | null): string {
  const p = schemaParts(schema);
  return p.length > 1 ? p.join("_") : String(schema ?? "");
}

/** MLA: the schemas in words for a sentence: "sap", or "sap and crm" (never "sap+crm"). */
export function schemaWords(schema: string | undefined | null): string {
  const p = schemaParts(schema);
  return p.length > 1 ? `${p.slice(0, -1).join(", ")} and ${p[p.length - 1]}` : String(schema ?? "");
}

// ------------------------------------------------------------------ MLB1: several lakehouses ---------------------------

function cleanRef(x: unknown): LakehouseRef | undefined {
  const r = x as LakehouseRef;
  return r && typeof r === "object" && typeof r.workspaceId === "string" && typeof r.itemId === "string" && r.itemId
    ? { workspaceId: r.workspaceId, itemId: r.itemId, displayName: typeof r.displayName === "string" ? r.displayName : "",
        schemas: cleanSchemas(r.schemas),
        ...(typeof r.workspaceName === "string" && r.workspaceName.trim() ? { workspaceName: r.workspaceName } : {}) }
    : undefined;
}

/** MLB1: the source's lakehouses, the first its own: [] with one lakehouse (an item saved before MLB1, or all removed). */
export function lakehousesOf(source: SourceDefinition | undefined): LakehouseRef[] {
  if (!source || !Array.isArray(source.sources)) return [];
  const first: LakehouseRef = { workspaceId: source.workspaceId, itemId: source.itemId, displayName: source.displayName, schemas: schemasOf(source) };
  const rest: LakehouseRef[] = [];
  for (const x of source.sources) {
    const r = cleanRef(x);
    if (r && r.itemId.toLowerCase() !== first.itemId.toLowerCase() && !rest.some((o) => o.itemId.toLowerCase() === r.itemId.toLowerCase())) rest.push(r);
  }
  return rest.length ? [first, ...rest].slice(0, MAX_LAKEHOUSES) : [];
}

/** MLB1: the lakehouses added to the source's own. */
export function addedLakehouses(source: SourceDefinition | undefined): LakehouseRef[] {
  return lakehousesOf(source).slice(1);
}

/** MLB1: the source with these lakehouses added; none left: `sources` and `product` go, and the item is one lakehouse
 * exactly as before. */
export function withLakehouses(source: SourceDefinition, added: LakehouseRef[]): SourceDefinition {
  const { sources: _s, product, ...one } = source;
  const next = lakehousesOf({ ...one, sources: added } as SourceDefinition);
  return next.length ? { ...one, sources: next, ...(product ? { product } : {}) } : (one as SourceDefinition);
}

/** MLB1: the first entry of `sources` written again from the source's own fields (its schemas may have changed); a
 * source without `sources` comes back as it is. */
export function syncLakehouses<T extends SourceDefinition | undefined>(source: T): T {
  if (!source || source.sources === undefined) return source;
  const list = lakehousesOf(source);
  const { sources: _s, product, ...one } = source;
  const p = cleanProduct(product);
  return (list.length ? { ...one, sources: list, ...(p ? { product: p } : {}) } : one) as T;
}

function cleanProduct(x: unknown): SourceDefinition["product"] {
  const p = x as SourceDefinition["product"];
  if (!p || typeof p !== "object" || typeof p.workspaceId !== "string" || typeof p.displayName !== "string") return undefined;
  return p.create === true ? { workspaceId: p.workspaceId, displayName: p.displayName, create: true }
    : typeof p.itemId === "string" && p.itemId ? { workspaceId: p.workspaceId, itemId: p.itemId, displayName: p.displayName } : undefined;
}

/** MLB2: after Create the shortcuts, the item is one lakehouse again: the product, with the shortcuts' schemas as one
 * plan (round MLA). `sources` and `product` go (each shortcut keeps its target in outputs.json's `shortcuts`), so Find
 * keys, Check, Decide and Create run on the product exactly as on any lakehouse with several schemas. */
export function combinedSource(source: SourceDefinition, product: { workspace: string; source: string; source_name: string; schema: string }): SourceDefinition {
  const { sources: _s, product: _p, schemas: _x, target: _t, buildIn: _b, createLakehouse: _c, csn: _csn, ...one } = source;
  return chooseSchemas({ ...one, workspaceId: product.workspace, itemId: product.source, displayName: product.source_name,
    itemType: "Lakehouse" }, schemaParts(product.schema));
}

function isShortcutRecord(x: unknown): x is ShortcutRecord {
  const r = x as ShortcutRecord;
  return !!r && typeof r === "object" && r.type === "Shortcut" && typeof r.id === "string" && typeof r.name === "string"
    && typeof r.workspace === "string" && !!r.target?.oneLake && typeof r.target.oneLake.itemId === "string";
}

/** MLF: a shortcut's source names, kept only when all three are non-empty text. */
function cleanShortcutSource(x: unknown): ShortcutRecord["source"] {
  const s = x as ShortcutRecord["source"];
  return s && typeof s === "object" && [s.workspace, s.lakehouse, s.schema].every((v) => typeof v === "string" && v)
    ? { workspace: s.workspace, lakehouse: s.lakehouse, schema: s.schema } : undefined;
}

/** MLB2: the shortcuts made, added to those recorded (one per id; never a token, only path, name and target). */
export function withShortcuts(outputs: OutputsDefinition, made: ShortcutRecord[]): OutputsDefinition {
  const kept = (outputs.shortcuts ?? []).filter((x) => !made.some((m) => m.id.toLowerCase() === x.id.toLowerCase()));
  const clean = made.filter(isShortcutRecord).map((m) => ({ type: "Shortcut" as const, id: m.id, name: m.name, workspace: m.workspace,
    path: m.path, target: { oneLake: { workspaceId: m.target.oneLake.workspaceId, itemId: m.target.oneLake.itemId, path: m.target.oneLake.path } },
    ...(cleanShortcutSource(m.source) ? { source: cleanShortcutSource(m.source) } : {}) }));
  return { ...outputs, shortcuts: [...kept, ...clean] };
}

/** MLB1: the ticked schemas of every lakehouse in all. */
export function lakehouseSchemaCount(source: SourceDefinition | undefined): number {
  return lakehousesOf(source).reduce((n, l) => n + l.schemas.length, 0);
}

export function migrate(def: ModelDefinition): ModelDefinition {
  return {
    item: {
      version: DEFINITION_VERSION,
      format: ITEM_FORMAT,
      view: def.item?.view ?? (def.review ? "review" : "empty"),
      ...(def.item?.answers && typeof def.item.answers === "object" ? { answers: def.item.answers } : {}),
      ...(cleanCache(def.item?.cache) ? { cache: cleanCache(def.item?.cache) } : {}),   // n223
      ...(cleanSaved(def.item?.saved) ? { saved: cleanSaved(def.item?.saved) } : {}),   // W14
    },
    source: def.source ? { ...syncLakehouses(withSchema(def.source)), version: DEFINITION_VERSION } : undefined,
    outputs: {
      version: DEFINITION_VERSION,
      outputs: (def.outputs?.outputs ?? []).filter((c) => c && typeof c === "object").map(cleanChoice),   // n209
      created: def.outputs?.created ?? [],
      ...(def.outputs?.product && typeof def.outputs.product === "object" ? { product: def.outputs.product } : {}),
      ...(def.outputs?.last_create && typeof def.outputs.last_create === "object" ? { last_create: def.outputs.last_create } : {}),
      ...(isJobsRecord(def.outputs?.pipeline_jobs) ? { pipeline_jobs: def.outputs.pipeline_jobs } : {}),   // n185
      ...(Array.isArray(def.outputs?.pending) ? { pending: def.outputs.pending.filter((x) => x && typeof x.name === "string" && typeof x.type === "string") } : {}),   // n197
      ...(def.outputs?.create_run && typeof def.outputs.create_run === "object" ? { create_run: def.outputs.create_run } : {}),   // n197
      ...(Array.isArray(def.outputs?.removed) ? { removed: def.outputs.removed.filter((x) => x && typeof x.id === "string" && typeof x.removed_at === "string") } : {}),   // n198
      ...(Array.isArray(def.outputs?.archived) ? { archived: def.outputs.archived.filter((x) => x && typeof x.receipt_id === "string" && x.item && typeof x.item.id === "string") } : {}),   // ARCH1
      ...(def.outputs?.plan && typeof def.outputs.plan.plan_id === "string" && typeof def.outputs.plan.at === "string"
        ? { plan: { plan_id: def.outputs.plan.plan_id, at: def.outputs.plan.at } } : {}),   // n225
      ...(Array.isArray(def.outputs?.products) ? { products: def.outputs.products.filter((x) => x && typeof x.id === "string" && typeof x.name === "string") } : {}),   // n222
      ...(Array.isArray(def.outputs?.shortcuts) ? { shortcuts: def.outputs.shortcuts.filter(isShortcutRecord) } : {}),   // MLB2
      ...(def.outputs?.folder && typeof def.outputs.folder.id === "string" && typeof def.outputs.folder.name === "string"
        ? { folder: { id: def.outputs.folder.id, name: def.outputs.folder.name,
          ...(typeof def.outputs.folder.workspace === "string" ? { workspace: def.outputs.folder.workspace } : {}) } } : {}),   // FOLDER1
      // UX1b: the count of Select tables now is kept across openings (it was dropped here, so the bound reset on every open)
      ...(typeof def.outputs?.agent_tables?.tries === "number" && Number.isFinite(def.outputs.agent_tables.tries) && def.outputs.agent_tables.tries >= 0
        ? { agent_tables: { tries: Math.floor(def.outputs.agent_tables.tries), at: String(def.outputs.agent_tables.at ?? "") } } : {}),
      // POL1: Onto's once-per-Create cheer memory (cheer.ts) is kept across openings; it was dropped here, so a milestone
      // cheered again on every open. Only the Create id and the milestone names; readCheered filters unknown names on read.
      ...(def.outputs?.cheered && typeof def.outputs.cheered.create === "string" && Array.isArray(def.outputs.cheered.said)
        ? { cheered: { create: def.outputs.cheered.create, said: def.outputs.cheered.said.filter((m): m is string => typeof m === "string") } } : {}),
      // DPO1: About this data product is kept across openings (only text fields within their limits; nothing typed, nothing kept)
      ...(cleanAbout(def.outputs?.about) ? { about: cleanAbout(def.outputs?.about) } : {}),
    },
    review: def.review,
  };
}

/** The parts Fabric returned (getItemDefinition) as a definition. Unknown parts (.platform and others) are ignored. */
export function fromParts(parts: DefinitionPart[] | undefined): ModelDefinition {
  if (!parts || parts.length === 0) return emptyDefinition();
  const read = <T>(path: string): T | undefined => {
    const p = parts.find((x) => x.path === path);
    if (!p) return undefined;
    try {
      return decodeJson<T>(p.payload);
    } catch {
      throw new DefinitionError(`${path} is not valid JSON`);
    }
  };
  const item = read<ItemSettings>(PARTS.item);
  const source = read<SourceDefinition>(PARTS.source);
  const outputs = read<OutputsDefinition>(PARTS.outputs);
  const review = read<ReviewFile>(PARTS.review);
  versionOf(item, PARTS.item);
  versionOf(source, PARTS.source);
  versionOf(outputs, PARTS.outputs);
  if (item && item.format !== undefined && item.format !== ITEM_FORMAT) {
    throw new DefinitionError(`item.json is not a ${ITEM_FORMAT} definition`);
  }
  if (review && review.format !== "krusgraph-review") {
    throw new DefinitionError("review.json is not a Krusgraph review file");
  }
  const out = migrate({ item: item as ItemSettings, source, outputs: outputs as OutputsDefinition, review });
  let scan: ScanFile | undefined;                        // PRESCAN1: absent, as before, without a scan.json
  try { scan = cleanScan(read<ScanFile>(PARTS.scan)); } catch { scan = undefined; }   // a broken scan.json never blocks opening
  return scan ? { ...out, scan } : out;
}

// ------------------------------------------------------------------ review helpers ------------------------------------

const ORDER: Record<ReviewStatus, number> = { open: 0, proposed: 1, accepted: 2, rejected: 3 };

/** List-first review: open items first, then what is still only proposed, then decided ones; keys before relationships. */
export function sortForReview(items: ReviewItem[]): ReviewItem[] {
  return [...items].sort(
    (a, b) =>
      ORDER[a.review] - ORDER[b.review] ||
      (a.type === b.type ? 0 : a.type === "key" ? -1 : 1) ||
      a.id.localeCompare(b.id)
  );
}

/** The rule pill: K for a key rule (K0-K6), R for a relationship rule (R0-R6, confirmed). */
export function rulePill(item: ReviewItem): "K" | "R" {
  return item.type === "key" ? "K" : "R";
}

export function describe(item: ReviewItem): string {
  if (item.type === "key") return `${item.table}: ${item.columns.join(" + ")}`;
  return `${item.source}.${item.columns.join("+")} → ${item.target}.${(item.target_columns ?? []).join("+")}`;
}

/** The review with one item's decision changed; the engine re-reads the decisions when the item is re-opened or built. */
export function decide(review: ReviewFile, id: string, status: ReviewStatus, reason = ""): ReviewFile {
  if (!review.items.some((it) => it.id === id)) throw new DefinitionError(`no item ${id} in the review`);
  return { ...review, items: review.items.map((it) => (it.id === id ? { ...it, review: status, reason } : it)) };
}

/**
 * SR6a: one SAP finding of the review file, as fabric_backend/sap_review.py writes it (`findings`, beside `items`): a
 * rule from SAP's dictionary, customizing or process flow, counted on the rows, for a person to decide on. Its decision
 * is kept in review.json like the items' and carried to the next review; it changes nothing that is built.
 */
export interface Finding {
  id: string;
  rule: string;
  sentence: string;
  number: number;
  source: string;
  choices?: { accepted?: string; rejected?: string };
  contract_id?: string;
  review: ReviewStatus;
  reason?: string;
  /** an F finding kept from an earlier check because this one did not count the process flow */
  carried?: string;
}

export function findingsOf(review?: ReviewFile | null): Finding[] {
  const f = (review as { findings?: unknown } | null | undefined)?.findings;
  return Array.isArray(f) ? (f as Finding[]) : [];
}

/** SR6a: the review with one finding's decision changed (A rule here, Not a rule here, or Undo). The items, the
 * matches and the links stay as they are. An id that is not a finding of this review changes nothing. */
export function decideFinding(review: ReviewFile, id: string, status: Extract<ReviewStatus, "accepted" | "rejected" | "proposed">): ReviewFile {
  const found = findingsOf(review);
  if (!found.some((f) => f.id === id)) return review;
  return { ...review, findings: found.map((f) => (f.id === id ? { ...f, review: status, reason: "" } : f)) };
}

export function counts(review: ReviewFile | undefined): Record<ReviewStatus, number> & { keys: number; relationships: number } {
  const c = { open: 0, proposed: 0, accepted: 0, rejected: 0, keys: 0, relationships: 0 };
  for (const it of review?.items ?? []) {
    c[it.review] += 1;
    if (it.type === "key") c.keys += 1;
    else c.relationships += 1;
  }
  return c;
}
