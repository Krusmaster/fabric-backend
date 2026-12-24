/**
 * Calls the Krusgraph engine API (fabric_backend/workload_api.py) with a token the Fabric host issues for the
 * workload's own Entra app. The engine exchanges it on-behalf-of the signed-in user, so every read and every created
 * item runs with the user's own Fabric permissions.
 *
 * Configuration (workload/Workload/.env.dev, see docs/WORKLOAD-DEV.md):
 *   KRUSGRAPH_ENGINE_URL    the engine's base URL; empty in development, where the dev server forwards /workload/v1
 *                           to the local Python server (devServer/webpack.dev.js)
 *   KRUSGRAPH_ENGINE_SCOPE  <the workload app's Application ID URI>/user_impersonation
 *
 * Hosted (n168, https://workload.krusgraph.com): the image is built with both empty. The editor then calls
 * /workload/v1 on its own host, and the scope comes from <meta name="krusgraph-engine-scope"> that the server writes
 * into index.html from its own KRUSGRAPH_WORKLOAD_APP_ID_URI (fabric_backend/workload_host.py), so a new Entra app needs
 * no new image.
 */
import type { Landing } from "./afterMirroring";
import type { ReadOnlySource, SapOffer } from "./sourceWords";
import { WorkloadClientAPI } from "@ms-fabric/workload-client";
import { PlanMark, ReviewFile } from "./ModelItemDefinition";
import { MapData } from "./cardMap";
import { CheckTotals } from "./modelWords";
import { getWorkloadName } from "../../controller/ConfigurationController";
import type { WaitKind, WaitSignal } from "./waitWords";
import type { RolesCard } from "./roleWords";
import type { SharedCustomerAnswer } from "./matchWords";
import type { CrossLinksAnswer } from "./linkWords";
import type { DocumentLinksAnswer } from "./documentLinkWords";
import type { SinceLast } from "./sinceLast";

export interface EngineError {
  error: string;
  kind: string;
  hint?: string;
  /** kind upgrade (entitlements.py, billing.py): the Marketplace offer */
  upgrade_url?: string;
  /** WB8: the request's correlation id, the reference support looks up in the engine's log */
  correlation_id?: string;
}

/** WB8 (requirement 2.4): the header the engine logs on every line of a request (workload_api.CORRELATION_HEADER). */
export const CORRELATION_HEADER = "x-krusgraph-correlation-id";

/** A fresh id per engine call: the browser's UUID, or 32 random hex characters where randomUUID is missing. */
export function newCorrelationId(): string {
  const c = (globalThis as { crypto?: Crypto }).crypto;
  if (c && typeof c.randomUUID === "function") return c.randomUUID();
  const b = new Uint8Array(16);
  if (c && typeof c.getRandomValues === "function") c.getRandomValues(b);
  else for (let i = 0; i < b.length; i++) b[i] = Math.floor(Math.random() * 256);
  return Array.from(b, (x) => x.toString(16).padStart(2, "0")).join("");
}

export interface ReviewAnswer {
  review: ReviewFile;
  /** CS1: what changed since the item's saved review.json (fabric_backend/since_last.py); absent from an older engine */
  since_last?: SinceLast;
  summary: string;
  attention: string[];
  counts: { keys: number; relationships: number; review: Record<string, number>; open_questions: number };
  /** n173: the MCP Apps cards' map of the review (workload_api.map_of) */
  map?: MapData;
  note: string;
  /** n175: the schema typed differed from the lakehouse's only by case ("Shop" typed, "shop" read); every query used `used`. */
  schema_used?: SchemaUsed;
  /** n201: the item type the engine read (Lakehouse, Warehouse, SQLDatabase, MirroredDatabase) */
  source_kind?: string;
  /** AM1 (I-41): what landed the tables, a hint shown and never applied (fabric_backend/landing.py) */
  landing?: Landing;
  /** n201: a read-only source: where the build writes, and what mirroring delivers */
  read_only?: ReadOnlySource;
  /** n201: the SAP pack's keys and links in this review, each "from the SAP pack" with its public sources */
  sap?: SapOffer;
  /** n222: domain_draft's proposal as suggested data products (workload_api.suggest_products); null if not made */
  suggested_products?: SuggestedProducts | null;
  /** TBL1: a lakehouse's tables its SQL analytics endpoint does not show yet; absent for other sources and older engines */
  table_gap?: TableGap;
  /** TBL1: the outcome of Sync SQL endpoint, only on the review the button asked for */
  sql_endpoint_sync?: SqlEndpointSync;
}

/** n222: one link that crosses to another suggestion: this one provides the key, or consumes the other's. */
export interface ProductInterface {
  product: string;
  id: string;
  link: string;
  rule: string;
}

export interface SuggestedProduct {
  id: string;
  name: string;
  tables: string[];
  /** the rule that grouped the tables */
  rule: string;
  name_reason: string;
  /** per table: why it is in this suggestion */
  why: Record<string, string>;
  interface: { provides: ProductInterface[]; consumes: ProductInterface[] };
  /** the keys and links inside, each with its rule and the check's verdict */
  evidence: string[];
}

export interface SuggestedProducts {
  products: SuggestedProduct[];
  /** GOLD2: why there is no suggestion (workload_api.no_products_reason), when there is none */
  why_none?: string;
  unassigned: { table: string; reason: string }[];
  checked: boolean;
  from: string;
  note: string;
}

/** n222: a ticked suggestion on the dry run (or Create): its tables, interface and the build's items. */
export interface ChosenProductAnswer {
  id: string;
  name: string;
  tables?: string[];
  interface?: { provides: ProductInterface[]; consumes: ProductInterface[] };
  items?: { output?: string; type: string; name: string; would?: string }[];
  gone?: boolean;
  words: string;
}

export interface SchemaUsed {
  asked: string;
  used: string;
  note: string;
}

/** n173: /workload/v1/check, the review checked against the rows. */
export interface CheckAnswer extends ReviewAnswer {
  check: CheckTotals & {
    failed: { id: string; type: "key" | "relationship"; verdict: string; orphans?: number; duplicates?: number; nulls?: number }[];
  };
  questions: { about: string; question: string }[];
}

/** The person's own answers to Thinker's questions, sent with /review. */
export interface Corrections {
  keys?: Record<string, string[]>;
  confirmed?: { source: string; source_cols: string[]; target: string; target_cols: string[] }[];
  /** TBL1: only when the person pressed Sync SQL endpoint: Fabric syncs the SQL analytics endpoint, then the review reads */
  sync_sql_endpoint?: true;
}

/** TBL1 (fabric_backend/table_gap.py): Fabric's own list of the lakehouse's tables against what its SQL analytics endpoint
 * showed. gap: Delta tables not visible yet (missing); not_tables: entries under Tables/ that are not Delta tables;
 * skipped: a lakehouse with schemas (Fabric's list does not cover it); not_read: the list could not be read. */
export interface TableGap {
  state: "gap" | "not_tables" | "no_gap" | "skipped" | "not_read";
  words: string[];
  missing?: string[];
  not_tables?: { name: string; why: string }[];
  /** SEE1: shortcuts under Tables/ whose target could not be read as a Delta table */
  unreachable_shortcuts?: string[];
  /** SEE1: each cause by name: not_synced, shortcut_unreachable, folder_no_delta, file_not_delta, other_schema */
  causes?: { cause: string; words: string; names: string[] }[];
  /** the explicit action, whenever something is missing; absent when nothing is */
  offer?: { label: string; does: string; delegated_scope: string; role: string };
}

/** TBL1: how the Sync SQL endpoint the person pressed went (synced, accepted, or failed with error, kind and hint). */
export interface SqlEndpointSync {
  state: "synced" | "accepted" | "failed";
  words?: string;
  error?: string;
  kind?: string;
  hint?: string;
}

export interface LeftOut {
  id: string;
  what: string;
  because: string;
}

export interface BuildAnswer {
  dry_run: boolean;
  output: "graphql";
  summary: string;
  name?: string;
  exists?: boolean;
  would?: "create" | "update";
  changes?: Record<string, unknown[]>;
  checks_passed?: string[];
  not_checked?: string;
  /** n173: the review's own check against the rows, so the dry run says what passed */
  row_check?: CheckTotals;
  skipped_relationships?: unknown[];
  left_out_by_review: LeftOut[];
  note?: string;
  created?: { type: string; id: string; name: string; workspace: string }[];
  endpoint?: string;
  portal_steps?: string[];
  result?: { status: string; id?: string };
}

// ------------------------------------------------------------------ n174: every output ---------------------------------

export type OutputKind =
  | "silver_notebook"
  | "gold_views"
  | "pipeline"
  | "semantic_model"
  | "report"
  | "graphql"
  | "ontology"
  | "data_agent"
  | "rayfin_app";

/** One chosen output: its kind and the name of the item; a report may name an existing semantic model. */
export interface OutputRequest {
  kind: OutputKind;
  name: string;
  model?: string;
  /** n181: the App's ticked options (ids from its dry run); absent: the defaults */
  app?: AppChoices;
  /** n185: the pipeline's Run once and Schedule, both off unless ticked */
  jobs?: PipelineJobs;
  /** n185: the data agent's layer and its Publish / Microsoft 365 Copilot ticks, both off unless ticked */
  agent?: AgentOptions;
  /** BL58 (BL46): the semantic model's ticked row-level security roles, by column; sent only when one is ticked */
  roles?: string[];
}

/** n185: a schedule as the engine takes it (pipeline_jobs.schedule_spec). */
export interface ScheduleChoice {
  every: "day" | "hours";
  at: string;
  hours?: number;
  time_zone: string;
  /** YYYY-MM-DD; absent: tomorrow */
  start?: string;
}

export interface PipelineJobs {
  run_once: boolean;
  schedule: ScheduleChoice | null;
}

export interface AgentOptions {
  layer: "silver" | "gold" | "source";
  publish: boolean;
  copilot: boolean;
}

/** n185: one activity of a pipeline run (pipeline_jobs.activities). */
export interface RunActivity {
  activity: string;
  status: "Succeeded" | "Failed" | "Running";
  seconds?: number | null;
  duration?: string;
  error?: string;
}

/** n185: a pipeline run as the card shows it (pipeline_jobs.read_run / wait_run / start_run). */
export interface PipelineRun {
  status: "Running" | "Succeeded" | "Failed" | "NotStarted" | "Unknown";
  /** Fabric's own status of the job instance (NotStarted: queued, InProgress, Completed, Failed, ...) */
  fabric_status?: string;
  run_id?: string;
  started?: string;
  duration?: string;
  why?: string;
  note?: string;
  still_running?: boolean;
  links?: { run?: string; pipeline?: string };
  activities?: RunActivity[];
  kind?: string;
  scope?: string;
  manual?: string[];
}

export interface ScheduleResult {
  status: "Succeeded" | "Failed";
  mode?: "created" | "updated";
  id?: string;
  next_run?: string;
  next_run_words?: string;
  words?: string;
  note?: string;
  why?: string;
  kind?: string;
  others_untouched?: number;
}

/** n185: the pipeline card's Run once and Schedule (workload_api._jobs_card). */
export interface JobsCard {
  run_once: boolean;
  schedule: ScheduleChoice | null;
  permission: { granted: boolean | null; scope: string; or: string; why?: string; entra_steps?: string[]; az?: string; consent_note?: string; manual?: string[] };
  words: string[];
  run?: PipelineRun;
  schedule_result?: ScheduleResult;
}

export interface CopilotRequirement {
  requirement: string;
  status: "ok" | "missing" | "unverified";
  detail: string;
  doc: string;
}

/** n185: the data agent card's layer, examples and publishing (workload_api.agent_card). */
export interface AgentCard {
  layer: AgentOptions["layer"];
  layer_words?: string;
  publish: boolean;
  copilot: boolean;
  where_examples: string;
  selection?: { layer: string; schema: string; selected: number | null; deselected: number; one_layer: boolean; words: string;
    /** W2: the layer's table count, the tables the data source's tree did not list (yet), and the bounded wait after the run */
    total?: number; missing?: string[]; own_deselected?: number;
    waited?: { attempts: number; seconds: number; missing: string[]; refresh?: { status: string; http?: number; why?: string; doc?: string } } };
  examples?: { status: string; count?: number; valid?: number; invalid?: number; validating?: number; invalid_examples?: { question: string; reason?: string }[];
    /** n197: not_checked: why (the run writes the tables) */
    words?: string; rechecked?: number;
    /** n209: examples Fabric could not connect for, sent once more and still not checked: never invalid */
    not_checked?: number; not_checked_examples?: { question: string; reason?: string }[]; not_checked_words?: string };
  words?: string[];
  decision?: { publish: boolean; state: "draft" | "waiting" | "publish"; why: string };
  published?: boolean;
  copilot_preflight?: { requirements: CopilotRequirement[]; missing: number; unverified: number; words: string; step: string };
  copilot_step?: string;
}

/** n181: what the App (Rayfin, preview) shows, as option ids (rayfin_app.options). n189: which filters, each chart's
 * type, the order of the pages and the accent; absent: the defaults. */
export interface AppChoices {
  kpis: string[];
  tables: string[];
  charts: string[];
  filters?: string[];
  chart_types?: Record<string, AppChartType>;
  page_order?: string[];
  accent?: string;
}

export type AppChartType = "bar" | "line" | "table";

export interface CreatedRef {
  type: string;
  id: string;
  name: string;
  workspace: string;
  /** the output that made it (an OutputKind; a string so outputs.json's items fit) */
  output?: string;
  label?: string;
  /** n180: the plan it was built from; outputs.json keeps it */
  plan?: PlanMark;
  /** n185: a data agent Krusgraph published in Fabric */
  published?: boolean;
}

/** n180: an existing item was built from another plan, or by Krusgraph before plans were recorded. */
export interface BuiltFrom {
  status: "different" | "unknown";
  was: PlanMark | null;
  now: PlanMark;
  /** "built from a different plan (schema Shop, 6 links; now shop, 7 links)" or "built by Krusgraph, plan unknown (…)" */
  words: string;
}

/** n180: what an existing item holds, read from its definition; only what was read (an absent count is not zero). */
export interface ExistingCounts {
  cells?: number;
  views?: number;
  pages?: number;
  visuals?: number;
  tables?: number;
  relationships?: number;
  data_sources?: number;
  questions?: number;
}

/** An output the engine did not call its tool for (a name taken by someone else, a missing permission), or the
 * consent the dry run already sees: error, kind and, for consent, the scope and the Entra steps. */
export interface Refusal extends EngineError {
  scope?: string;
  missing?: string[];
  entra_steps?: string[];
  existing?: { type: string; id: string; name: string };
}

export interface BuildCard {
  output: OutputKind;
  /** n179, Create one output per request: waiting, running, done, or lost (the browser did not get the answer).
   * n197: running carries the operation's own state while Fabric makes it wait (`progress`). */
  status?: "waiting" | "running" | "done" | "lost";
  /** n197: while running: waiting for capacity (Fabric throttles) or still running in Fabric, in words */
  progress?: { state: "running" | "waiting_capacity" | "pending_fabric"; words?: string; capacity_app?: string };
  /** n197: the operation of this step (a reopened item reads it again) */
  operation_id?: string;
  /** n197: held back until the pipeline's run has succeeded (the report, with Run once ticked) */
  after_run?: "waiting" | "stopped";
  /** n197: why it was held back or stopped, in plain words */
  after_run_words?: string;
  /** FOLDER1: an item that cannot go in the folder (the ontology: Fabric's Create Ontology takes no folder) */
  folder_note?: string;
  /** n179: every item of the output was already in the workspace from an earlier Create; nothing was written */
  already_built?: boolean;
  /** n209: what Create does (or did) for this output, the same word in the dry run and in Create (workload_api.decision_of) */
  decision?: { action: "skip" | "choose" | "refuse" | "error" | "update" | "create"; words: string };
  label: string;
  type: string;
  name: string;
  dry_run: boolean;
  would: "create" | "update";
  updates_in_place: boolean;
  permissions: { needs: string[]; missing: string[] | null; execute: string };
  model?: string;
  refusal?: Refusal;
  consent?: Refusal;
  /** the MCP tool's own answer to the same arguments */
  answer?: Record<string, any> & { error?: string; kind?: string; hint?: string; entra_steps?: string[] };
  created?: CreatedRef[];
  portal_steps?: string[];
  /** n180: built from another plan or plan unknown; the person chooses (choices), nothing was written */
  built_from?: BuiltFrom;
  choices?: ("update" | "new_name")[];
  /** n180: the items already in the workspace (to open them); not counted as built from this plan */
  existing_items?: CreatedRef[];
  existing?: ExistingCounts;
  /** n180: an Update's dry run: what its Create sends back in `confirm` */
  confirm_update?: string;
  /** n180: the one refresh of a semantic model this Create made (planned in the dry run) */
  refresh?: ModelRefresh;
  /** n184: the report's visuals in the dry run this Create followed (createWords.visualCount), set by createEach */
  dry_run_visuals?: number;
  /** n185: the pipeline's Run once and Schedule */
  jobs?: JobsCard;
  /** n185: the data agent's layer and publishing */
  agent?: AgentCard;
  /** ED2: the semantic model's one line: what it reads */
  reads?: string;
  /** BL58 (BL46, workload_api.role_card): the row-level security roles the model's dry run proposes, off by default */
  roles?: RolesCard;
}

/** n180 (workload_api.refresh_new_model): planned in the dry run; refreshed, refreshing (still running when the wait
 * ended), failed with Fabric's reason, or not_run (the permission it needs, with the Entra steps). */
export interface ModelRefresh {
  status: "planned" | "refreshed" | "refreshing" | "failed" | "not_run";
  reason?: string;
  note?: string;
  scope?: string;
  entra_steps?: string[];
  hint?: string;
}

export interface FlowNode {
  id: string;
  column: "bronze" | "silver" | "gold" | "built" | "pipeline";
  label: string;
  lines: string[];
  pills: string[];
  built: boolean;
  code: string | null;
  language?: string;
  code_title?: string;
  under?: "silver" | "gold" | "built";
  table?: string;
  notebook?: string;
  kind_label?: string;
  exists?: boolean;
}

export interface FlowEdge {
  from: string;
  to: string;
  label?: string;
  rule?: string;
  built: boolean;
}

export interface DataFlow {
  columns: { id: string; title: string }[];
  nodes: FlowNode[];
  edges: FlowEdge[];
  pipeline: { name: string; steps: string[] } | null;
  notes: string[];
  said: string;
}

export interface DataProduct {
  name: string;
  owner: string | null;
  owner_note: string;
  plan: { plan_id?: string; schema_fingerprint?: string; review_version?: number };
  source: { lakehouse: string; schema: string };
  items: (CreatedRef & { would?: "create" | "update" })[];
  domains: { name: string; tables: string[]; why: string }[];
  unassigned: string[];
  from: string;
}

/** n221: where the build's outputs go: the workspace, whose it is (this item's or the source's) and the words the dry
 * run's first line starts with */
/** FOLDER1: the workspace folder of this Krusgraph item's build: reuse (exists), create (the dry run), created or reused
 * (Create), or root (no folder: the items go to the top of the workspace, and error/kind/hint say why) */
export interface BuildFolder {
  name: string;
  id: string | null;
  action: "reuse" | "create" | "created" | "reused" | "root";
  how?: string;
  words: string;
  error?: string;
  kind?: string;
  hint?: string;
}

export interface BuildPlace {
  workspace_id: string;
  name: string;
  where: "item" | "source";
  cross: boolean;
  source_workspace_id?: string;
  words: string;
}

/** GOLD2: why the plan has no fact table and what gold holds instead (gold.no_fact_reason), on the gold views' and the
 * pipeline's answer. */
export interface NoFact {
  kind: "no_fact";
  words: string;
  why: string[];
  fix: string[];
  tables?: number;
  keyed?: number;
  links?: number;
  entity_views?: string[];
}

export interface ManyAnswer {
  dry_run: boolean;
  /** BL54 in the editor (W1): the dry run's line on workspace roles (proposed, nothing written; workspace_access.dry_run_line) */
  access?: string;
  /** BL54 in the editor (W1): the dry run's line on the data contract, when the build has a data product */
  contract?: string;
  /** n201: the lakehouse a read-only source's silver, gold and check are written to, and how it was chosen. n221: also
   * the lakehouse of the build's workspace when the source is in another one (how: made or create, workspace_id) */
  target?: { lakehouse: string; id: string; how: "chosen" | "default" | "made" | "create"; words: string; workspace_id?: string };
  build_in?: BuildPlace;
  /** FOLDER1: the folder the items go to, or why they go to the top of the workspace */
  folder?: BuildFolder;
  /** n221: the lakehouse Create made first, when the person ticked it */
  lakehouse_made?: { id: string; name: string; workspace: string; made: boolean };
  /** ED2: the lakehouse silver and gold go to, named and checked against the workspace before Create: "Create will make
   * the lakehouse shop_lh for silver and gold." (use: one of that name is there; asked/taken_by: the name moved) */
  lakehouse?: { name: string; action: "use" | "make"; words: string; rule?: string; asked?: string; taken_by?: string };
  /** ED2: a Create step that stopped before any output (the lakehouse could not be made): the reason, once */
  error?: string;
  kind?: string;
  hint?: string;
  /** WB8, AT1 (2.4): with error, the request's Reference for support */
  correlation_id?: string;
  outputs: BuildCard[];
  order: OutputKind[];
  left_out_by_review: LeftOut[];
  row_check?: CheckTotals;
  product?: DataProduct;
  /** n222: the ticked suggested data products */
  products?: ChosenProductAnswer[];
  flow?: DataFlow | null;
  refused: number;
  /** MLC / MLC2: the Customer shared across the systems, from the accepted links only, and what Create builds of it */
  shared_customer?: SharedCustomerAnswer;
  /** MLD: the accepted links between schemas Create builds (rule X3) */
  cross_links?: CrossLinksAnswer;
  /** DEC1: the bridges Create builds from the accepted links between documents (document_links.dry_run) */
  document_links?: DocumentLinksAnswer;
  /** n180: outputs whose existing items wait for Update or a new name */
  to_decide?: number;
  note: string;
  created?: CreatedRef[];
}

export interface SourceRequest {
  workspace: string;
  source: string;
  source_name: string;
  schema: string;
  /** n201: a read-only source (a mirrored database, a warehouse, a SQL database): the lakehouse the build writes to,
   * null for the default (the first lakehouse of the workspace); review and check ignore it. n221: workspace, where the
   * outputs go (this item's by default), and create_lakehouse, a lakehouse Create may make there */
  target?: { lakehouse: string | null; workspace?: string; where?: "item" | "source"; create_lakehouse?: string };
  /** WB2 (#54): the lakehouse schemas of the silver tables and the gold views; left out for silver and gold. The same
   * request goes to the dry run and to Create, so the semantic model, ontology and data agent read where the silver
   * notebook, gold views and pipeline write. */
  silver_schema?: string;
  gold_schema?: string;
  /** WB5: a CSN file chosen in the editor; the engine uses it like a CSN in the lakehouse's Files, for this call only */
  csn_upload?: { name: string; csn: Record<string, unknown> };
  /** FOLDER1: the folder this Krusgraph item builds into: its display name, and the folder id an earlier Create used
   * (outputs.json `folder`); the engine finds or makes it and puts what it creates there */
  folder?: { name: string; id?: string };
}

export class EngineCallError extends Error {
  constructor(public readonly answer: EngineError, public readonly status: number) {
    super(answer.error);
  }
}

/** n179: the answer to a request that never came back. The browser says only "Failed to fetch" (a closed connection, a
 * network change, the server restarting) or the editor stopped waiting; the server may still have done the work. */
export function lostAnswer(route: string, seconds: number, aborted: boolean): EngineError {
  return {
    error: aborted
      ? `No answer from the Krusgraph engine after ${seconds} s; the editor stopped waiting.`
      : `The connection to the Krusgraph engine closed after ${seconds} s without an answer ("Failed to fetch").`,
    kind: "no_answer",
    hint:
      route === "build"
        ? "It may still be running in Fabric. Reopen the item in a minute and choose Create again: what is already built is shown as built and skipped, and only the rest is tried."
        : "Check the connection and try again. If Krusgraph keeps loading, ask IT to allow workload.krusgraph.com and krusgraph.com (krusgraph.com/it#network).",
  };
}

/** n197: no request to the engine is held open longer than this. The founder's live Create of 10 November 2026 met the
 * old 230 s wait (set under Azure Container Apps' 240 s ingress timeout) on the report and "Failed to fetch" on a phone:
 * now each request answers at once (202 and an operation id, `Prefer: respond-async`) and the editor reads the
 * operation (POST /workload/v1/operation) until it ends, each read a short request of its own. */
export const REQUEST_WAIT_MS = 30_000;
/** kept for the callers that name it: every request now waits at most REQUEST_WAIT_MS */
export const BUILD_WAIT_MS = REQUEST_WAIT_MS;
/** between two reads of an operation: quick at first, then every few seconds. n223: the first read comes after 300 ms,
 * not a full second: a review or a schema list that the engine answers in half a second no longer waits a second
 * before the editor sees it (the reads at 0.3, 1.0, 2.0 and 3.5 s, then as before). */
export const OPERATION_POLL_MS = [300, 700, 1_000, 1_500, 2_000, 3_000, 5_000];
/** how long the editor reads one operation before it says "still working; reopen the item": a Create step may wait
 * for capacity (about twenty minutes) and for Fabric's long-running operations (twenty more) */
export const OPERATION_MAX_MS = 50 * 60_000;
/** reads in a row that may answer 404 before the operation counts as lost (another replica, see call) */
export const NOT_FOUND_READS = 20;

/** n197: a background operation as POST /workload/v1/operation answers it (fabric_backend/operations.py). */
export interface OperationState {
  operation_id: string;
  id: string;
  route: string;
  status: "running" | "waiting_capacity" | "pending_fabric" | "done" | "lost";
  started?: string;
  updated?: string;
  output?: OutputKind;
  item?: string;
  create?: string;
  http?: number;
  progress?: { words?: string; capacity_app?: string; attempt?: number; wait?: number;
    /** n223: a step with a known number of parts (the check: keys and links counted) */
    done?: number; total?: number; unit?: string };
  lost?: string;
  answer?: any;
}

export interface CallOptions {
  /** called once with the operation's id, as soon as the engine has it (to keep it in the item) */
  onStarted?: (operationId: string) => void;
  /** called with each state read while it runs (waiting for capacity, still running in Fabric) */
  onProgress?: (state: OperationState) => void;
  /** read this operation instead of sending the request again (a reopened item resumes its Create) */
  resume?: string;
  maxWaitMs?: number;
  sleep?: (ms: number) => Promise<void>;
  /** n223: what the step is waiting on, for the editor's loading words (waitWords.ts): the engine has it running (and
   * what it is doing), Fabric's capacity is busy (429), a Fabric operation is still running, a read did not get through */
  onWait?: (w: WaitSignal) => void;
  /** n223: stop waiting for a read-only step (Cancel): the reads stop and the call rejects with kind "cancelled" */
  signal?: AbortSignal;
}

/** n223: the wait a read-only route is in once the engine has it running: review, check and schemas only read the
 * source's SQL analytics endpoint; the others do more than one thing, so only "the engine is working on it". */
export function routeWait(route: string): WaitKind {
  return route === "review" || route === "check" || route === "schemas" ? "sql" : "engine";
}

/** n223: what an operation's state says the step is waiting on. */
export function waitOf(route: string, state: Pick<OperationState, "status" | "progress">): WaitSignal {
  const p = state.progress ?? {};
  const progress = typeof p.done === "number" && typeof p.total === "number" && p.total > 0
    ? { done: p.done, total: p.total, unit: p.unit || "done" } : undefined;
  const kind: WaitKind = state.status === "waiting_capacity" ? "capacity" : state.status === "pending_fabric" ? "fabric" : routeWait(route);
  return { kind, ...(p.words ? { words: p.words } : {}), ...(progress ? { progress } : {}) };
}

/** n223: the answer of a step the person cancelled (only read-only steps offer it): nothing in Fabric changed. */
export function cancelled(): EngineCallError {
  return new EngineCallError({ error: "Cancelled: nothing in Fabric changed.", kind: "cancelled" }, 0);
}

/** n197: the answer of an operation the engine lost (its replica stopped): like a lost request, the step is tried again. */
export function lostOperation(state: OperationState): EngineError {
  return {
    error: state.lost || "The Krusgraph engine stopped working on this step.",
    kind: "no_answer",
    hint: "It may still have been made in Fabric. Try again: an item this Create sent is adopted when it is there, and only the rest is made.",
  };
}

/** n176: of several scopes, the one whose URI names this workload as a whole path part, else the first. */
export function pickScope(scopes: string[], workloadName?: string): string {
  const list = scopes.map((s) => s.trim()).filter((s) => s.length > 0);
  if (workloadName) {
    const mine = list.find((s) => s.split("/").includes(workloadName));
    if (mine) {
      return mine;
    }
  }
  return list[0] ?? "";
}

/**
 * The scope to ask the Fabric host for: the build's KRUSGRAPH_ENGINE_SCOPE, else the hosting server's meta tags. While
 * Org.Krusgraph and Krusgraph.Modeler both run (n176) the server lists every scope in krusgraph-engine-scopes and the
 * editor takes the one of its own workload; krusgraph-engine-scope (one value) is the older form.
 */
export function engineScope(
  built: string | undefined,
  doc?: { querySelector(selector: string): Element | null },
  workloadName?: string
): string {
  if (built) {
    return built;
  }
  const many = (doc?.querySelector('meta[name="krusgraph-engine-scopes"]')?.getAttribute("content") || "").split(/\s+/);
  const picked = pickScope(many, workloadName);
  if (picked) {
    return picked;
  }
  const meta = doc?.querySelector('meta[name="krusgraph-engine-scope"]');
  return (meta?.getAttribute("content") || "").trim();
}

export type Fetch = (url: string, init: RequestInit) => Promise<Response>;

type Route = "review" | "check" | "build" | "schemas" | "shortcuts/plan" | "shortcuts/create" | "pipeline-run" | "operation" | "product" | "health" | "access" | "drawio" | "verify" | "catalog" | "file" | "starter" | "analysis" | "run" | "sap-demo" | "multi-demo" | "selfcheck" | "agent-publish" | "lifecycle" | "cleanup" | "scan";

/** n197: send the request in the background (202 and an operation id) and read the operation until it ends; an engine
 * that answers at once (200, an older server, or no store for operations) is taken as it answers. */
async function call<T>(
  workloadClient: WorkloadClientAPI,
  route: Route,
  body: object,
  waitMs = REQUEST_WAIT_MS,
  fetchImpl: Fetch = (u, i) => fetch(u, i),
  opts: CallOptions = {}
): Promise<T> {
  const sleep = opts.sleep ?? ((ms: number) => new Promise<void>((r) => setTimeout(r, ms)));
  const stop = () => { if (opts.signal?.aborted) throw cancelled(); };
  stop();
  let first: any;
  let cid: string | undefined;   // AT1 (2.4): the request's correlation id, the reference of every error of its operation
  if (opts.resume) {
    first = { operation_id: opts.resume, status: "running" };
  } else {
    first = await callOnce<any>(workloadClient, route, body, Math.min(waitMs || REQUEST_WAIT_MS, REQUEST_WAIT_MS), fetchImpl,
      route !== "operation" && route !== "pipeline-run", opts.signal);
    stop();
    if (first) {
      cid = first.__cid;
      delete first.__cid;
    }
    if (!first || first.__status !== 202) {
      if (first) delete first.__status;
      return first as T;
    }
  }
  const id: string = first.operation_id;
  opts.onStarted?.(id);
  opts.onWait?.(waitOf(route, first));
  const until = Date.now() + (opts.maxWaitMs ?? OPERATION_MAX_MS);
  let n = 0;
  let misses = 0;
  let notFound = 0;
  while (Date.now() < until) {
    await sleep(OPERATION_POLL_MS[Math.min(n++, OPERATION_POLL_MS.length - 1)]);
    stop();
    let state: OperationState;
    try {
      state = await callOnce<OperationState>(workloadClient, "operation", { operation_id: id }, REQUEST_WAIT_MS, fetchImpl, false, opts.signal);
    } catch (e) {
      stop();
      // a phone asleep, a network change, a busy engine: reading again is always safe. A 404 can be the other replica
      // of an engine that keeps operations in memory (one replica per read); after NOT_FOUND_READS in a row it is lost.
      if (e instanceof EngineCallError && e.status === 404 && ++notFound >= NOT_FOUND_READS) {
        throw new EngineCallError(withReference(lostOperation({ lost: "The Krusgraph engine no longer knows this step." } as OperationState), cid), 0);
      }
      misses++;
      if (misses >= 2) opts.onWait?.({ kind: "network" });
      continue;
    }
    notFound = 0;
    misses = 0;
    if (state.status === "done") {
      const http = state.http ?? 200;
      if (http >= 400 || state.answer?.error) throw new EngineCallError(withReference(state.answer as EngineError, cid), http);
      return state.answer as T;
    }
    if (state.status === "lost") throw new EngineCallError(withReference(lostOperation(state), cid), 0);
    opts.onProgress?.(state);
    opts.onWait?.(waitOf(route, state));
  }
  throw new EngineCallError(withReference({
    error: `The Krusgraph engine is still working on this ${route === "build" ? "step" : "request"}` + (misses ? " (the last reads did not get through)" : "") + ".",
    kind: "no_answer",
    hint: "Nothing is lost: reopen the item later and it shows where it is, or choose Try again.",
  }, cid), 0);
}

/** AT1 (2.4): an error of a background operation carries the correlation id of the request that started it (the engine
 * puts it in the operation's answer; the editor adds it when the engine did not, or when the operation was lost), so the
 * Reference for support leads to that request's lines in the engine's log, not to a poll's. */
export function withReference(answer: EngineError, cid?: string): EngineError {
  if (!cid || !answer || typeof answer !== "object" || answer.correlation_id) return answer;
  return { ...answer, correlation_id: cid };
}

/** n223: the engine's token, asked of the Fabric host once and kept until five minutes before it expires. Every request
 * asked again before, the operation's reads too (a review with five reads asked six times); each ask is a round trip
 * through the Fabric host's frame. A token whose expiry cannot be read is not kept. */
const TOKEN_MARGIN_MS = 5 * 60_000;
const tokens = new WeakMap<object, Map<string, { token: string; exp: number }>>();

export function tokenExpiry(token: string): number | undefined {
  try {
    const part = token.split(".")[1];
    if (!part) return undefined;
    const b64 = part.replace(/-/g, "+").replace(/_/g, "/").padEnd(Math.ceil(part.length / 4) * 4, "=");
    const text = typeof atob === "function" ? atob(b64) : Buffer.from(b64, "base64").toString("binary");
    const exp = JSON.parse(text).exp;
    return typeof exp === "number" ? exp * 1000 : undefined;
  } catch {
    return undefined;
  }
}

export async function engineToken(workloadClient: WorkloadClientAPI, scope: string, now: () => number = Date.now): Promise<string> {
  const byScope = tokens.get(workloadClient as object) ?? new Map<string, { token: string; exp: number }>();
  const kept = byScope.get(scope);
  if (kept && kept.exp - TOKEN_MARGIN_MS > now()) return kept.token;
  const { token } = await workloadClient.auth.acquireFrontendAccessToken({ scopes: [scope] });
  const exp = tokenExpiry(token);
  if (exp && exp - TOKEN_MARGIN_MS > now()) {
    byScope.set(scope, { token, exp });
    tokens.set(workloadClient as object, byScope);
  } else {
    byScope.delete(scope);
  }
  return token;
}

/** n223: forget the kept token (the engine answered 401: the token was revoked or the session changed). */
export function forgetToken(workloadClient: WorkloadClientAPI): void {
  tokens.delete(workloadClient as object);
}

async function callOnce<T>(
  workloadClient: WorkloadClientAPI,
  route: Route,
  body: object,
  waitMs: number,
  fetchImpl: Fetch,
  background: boolean,
  cancel?: AbortSignal
): Promise<T> {
  const scope = engineScope(process.env.KRUSGRAPH_ENGINE_SCOPE, typeof document === "undefined" ? undefined : document,
    getWorkloadName());
  if (!scope) {
    throw new EngineCallError({ error: "No engine scope: set KRUSGRAPH_ENGINE_SCOPE in the workload's .env file, or KRUSGRAPH_WORKLOAD_APP_ID_URI on the hosting server", kind: "server_config" }, 0);
  }
  const token = await engineToken(workloadClient, scope);
  const base = (process.env.KRUSGRAPH_ENGINE_URL || "").replace(/\/$/, "");
  const started = Date.now();
  const abort = typeof AbortController === "undefined" ? undefined : new AbortController();
  const timer = waitMs && abort ? setTimeout(() => abort.abort(), waitMs) : undefined;
  const onCancel = () => abort?.abort();
  cancel?.addEventListener?.("abort", onCancel);
  let response: Response;
  const cid = newCorrelationId();
  try {
    response = await fetchImpl(`${base}/workload/v1/${route}`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json", [CORRELATION_HEADER]: cid, ...(background ? { Prefer: "respond-async" } : {}) },
      body: JSON.stringify(body),
      ...(abort ? { signal: abort.signal } : {}),
    });
  } catch (e) {
    if (cancel?.aborted) throw cancelled();
    // n179: "Failed to fetch" carries no reason; say what it means for this request instead
    throw new EngineCallError({ ...lostAnswer(route, Math.round((Date.now() - started) / 1000), !!abort?.signal.aborted), correlation_id: cid }, 0);
  } finally {
    if (timer) clearTimeout(timer);
    cancel?.removeEventListener?.("abort", onCancel);
  }
  let answer: unknown;
  try {
    answer = await response.json();
  } catch {
    answer = { error: `The engine answered ${response.status} without JSON`, kind: "unexpected" };
  }
  if (!response.ok || (answer as EngineError).error) {
    if (response.status === 401) forgetToken(workloadClient);
    const err = answer as EngineError;
    throw new EngineCallError({ ...err, correlation_id: err.correlation_id || response.headers?.get?.(CORRELATION_HEADER) || cid }, response.status);
  }
  if (background) {
    (answer as any).__status = response.status;
    (answer as any).__cid = response.headers?.get?.(CORRELATION_HEADER) || cid;
  }
  return answer as T;
}

/** n197: the operations of the item's latest Create, each with its state and, once done, its answer (a reopened item
 * shows the same run and goes on with it). */
export function itemOperations(
  workloadClient: WorkloadClientAPI,
  itemId: string,
  fetchImpl?: Fetch
): Promise<{ item: string; create: string | null; operations: OperationState[] }> {
  return call(workloadClient, "operation", { item_id: itemId }, REQUEST_WAIT_MS, fetchImpl);
}

export function review(
  workloadClient: WorkloadClientAPI,
  source: SourceRequest,
  previous?: ReviewFile,
  corrections: Corrections = {},
  opts: CallOptions = {}
): Promise<ReviewAnswer> {
  // CS1: since_last asks for what changed since the saved review.json (absent from the answer without a saved one)
  return call<ReviewAnswer>(workloadClient, "review", { ...source, previous: previous ?? null, ...corrections, ...(previous ? { since_last: true } : {}) }, REQUEST_WAIT_MS, undefined, opts);
}

/** Counts the review's keys and relationships in the rows (validate_plan's queries). Read-only; changes nothing. */
export function check(workloadClient: WorkloadClientAPI, source: SourceRequest, reviewFile: ReviewFile, opts: CallOptions = {}): Promise<CheckAnswer> {
  return call<CheckAnswer>(workloadClient, "check", { ...source, review: reviewFile, since_last: true }, REQUEST_WAIT_MS, undefined, opts);
}

export function build(
  workloadClient: WorkloadClientAPI,
  source: SourceRequest,
  name: string,
  reviewFile: ReviewFile,
  dryRun: boolean
): Promise<BuildAnswer> {
  return call<BuildAnswer>(workloadClient, "build", {
    ...source,
    name,
    review: reviewFile,
    outputs: ["graphql"],
    dry_run: dryRun,
  });
}

/** n179: the source's schemas with their table counts, to choose from (the schema is never typed). */
export interface SchemasAnswer {
  schemas: { schema: string; tables: number }[];
  preselect: string | null;
  note: string;
  /** MLB1: only when asked (with_kind), for a lakehouse added to several: its type and whether it has schemas */
  item_type?: string;
  schemas_enabled?: boolean;
  /** FIX1: with with_kind, the workspace the lakehouse is in */
  workspace_id?: string;
  /** FIX1: found elsewhere than the request said (another workspace, or the lakehouse of a SQL endpoint's id) */
  located?: { workspace_id: string; item_id: string; name?: string; how: string[]; words: string };
}

export function schemas(
  workloadClient: WorkloadClientAPI,
  source: { workspace: string; source: string; source_name: string; with_kind?: boolean; workspace_name?: string },
  opts: CallOptions = {}
): Promise<SchemasAnswer> {
  return call<SchemasAnswer>(workloadClient, "schemas", source, REQUEST_WAIT_MS, undefined, opts);
}

/** MLB1: one proposed schema shortcut (fabric_backend/shortcut_plan.plan). */
export interface ShortcutEntry {
  name: string;
  path: string;
  state: "create" | "reused" | "in_place";
  source: { workspace_id: string; workspace: string; lakehouse: string; item_id: string; schema: string; tables?: number | null };
  target: { oneLake: { workspaceId: string; itemId: string; path: string } };
  clash?: string;
}

/** MLB1: the shortcuts' dry run (POST /workload/v1/shortcuts/plan). Read-only: nothing is created. */
export interface ShortcutPlanAnswer {
  shortcuts: ShortcutEntry[];
  refused: { workspace_id?: string; item_id?: string; lakehouse?: string; reason: string }[];
  clashes: { name: string; why: string }[];
  product: { workspace_id?: string; item_id?: string; name: string; create?: boolean; suggested?: boolean; refused?: string; error?: string };
  schema: string;
  scope: { needs: string; granted: boolean };
  conflict_policy: "Abort";
  deletes: 0;
  create: { ready: boolean; why: string[] };
  plan: { possible: boolean; why: string };
  lines: { kind: string; text: string }[];
  dry_run: true;
  note: string;
  /** MLB2: what Create the shortcuts sends back; null while Create is off (create.why says why) */
  confirm?: string | null;
}

export interface ShortcutPlanRequest {
  workspace: string;
  source: string;
  source_name: string;
  sources: { workspace: string; source: string; source_name: string; schemas: string[]; workspace_name?: string }[];
  /** null: the lakehouse rule L2 suggests, or a new one; "new": a new one */
  product: { workspace: string; source: string; source_name: string } | "new" | null;
  item_name?: string;
}

export function shortcutsPlan(workloadClient: WorkloadClientAPI, body: ShortcutPlanRequest, fetchImpl?: Fetch): Promise<ShortcutPlanAnswer> {
  return callOnce<ShortcutPlanAnswer>(workloadClient, "shortcuts/plan", body, REQUEST_WAIT_MS, fetchImpl ?? ((u, i) => fetch(u, i)), false);
}

/** MLB2: one shortcut Create made, kept in outputs.json's `shortcuts` (never a token). */
export interface ShortcutMade {
  type: "Shortcut";
  id: string;
  name: string;
  workspace: string;
  output: "shortcut";
  path: string;
  target: { oneLake: { workspaceId: string; itemId: string; path: string } };
  /** MLF: the source's names (workspace, lakehouse, schema), for the Data product page; absent in records made before */
  source?: { workspace: string; lakehouse: string; schema: string };
}

/** MLB2: Create the shortcuts (POST /workload/v1/shortcuts/create with dry_run false and the dry run's confirm). */
export interface ShortcutCreateAnswer {
  product: { workspace_id: string; item_id: string; name: string; made: boolean };
  created: ShortcutMade[];
  exists: string[];
  conflict_policy: "Abort";
  deletes: 0;
  /** the schemas joined by "+", and the product as the item's source from now on; absent when the plan could not run */
  schema?: string;
  source?: { workspace: string; source: string; source_name: string; schema: string };
  plan?: { possible: boolean; schema?: string; tables?: number; by_schema?: Record<string, number>; why?: string; error?: string };
  lines: { kind: string; text: string }[];
}

/** MLB2: Create the shortcuts the dry run showed, in the background (it waits until Fabric lists them, up to a minute or
 * more); never a delete. An error answer (consent, a 409, the confirm) comes back as EngineCallError. */
export function shortcutsCreate(workloadClient: WorkloadClientAPI, body: ShortcutPlanRequest & { confirm: string }, opts: CallOptions = {}, fetchImpl?: Fetch): Promise<ShortcutCreateAnswer> {
  return call<ShortcutCreateAnswer>(workloadClient, "shortcuts/create", { ...body, dry_run: false }, REQUEST_WAIT_MS, fetchImpl, opts);
}

/** n179: Create of one output (only: [its kind]; skip_built: already built is shown as built, not written again). */
export function buildOne(
  workloadClient: WorkloadClientAPI,
  source: SourceRequest,
  output: OutputRequest,
  all: OutputRequest[],
  reviewFile: ReviewFile,
  created: CreatedRef[],
  fetchImpl?: Fetch,
  extra: StepExtra = {},
  opts: CallOptions = {}
): Promise<ManyAnswer> {
  // every chosen output goes along (the pipeline runs the silver and gold notebooks chosen with it); `only` is built
  const outputs = all.map((o) => (o.kind === output.kind ? output : o));
  return call<ManyAnswer>(
    workloadClient,
    "build",
    { ...source, outputs, only: [output.kind], review: reviewFile, dry_run: false, product: null, created,
      skip_built: !(extra.after_run || extra.select_tables), ...extra },
    BUILD_WAIT_MS,
    fetchImpl,
    opts
  );
}

/** n197: what a Create step sends besides its output: the pipeline's schedules, the run's end (agent, report), the item
 * and the Create it belongs to, and outputs.json's pending items (adopted when Fabric finished them after a wait). */
export interface StepExtra {
  schedule_ids?: string[];
  after_run?: { status: string };
  item_id?: string;
  create_id?: string;
  pending?: PendingItem[];
  refresh_only?: boolean;
  /** W2: the agent card's Select tables now: the agent's step again, its tables waited for (bounded) and selected */
  select_tables?: boolean;
}

/** n197: an item a Create sent to Fabric, recorded before its answer (outputs.json pending). */
export interface PendingItem {
  output: string;
  type: string;
  name: string;
  at?: string;
}

/** n185: the pipeline run Create started, read once (POST /workload/v1/pipeline-run); the editor asks again until it ends. */
export function pipelineRun(
  workloadClient: WorkloadClientAPI,
  run: { workspace: string; pipeline_id: string; pipeline_name: string; run_id: string; started?: string },
  fetchImpl?: Fetch
): Promise<PipelineRun> {
  return call<PipelineRun>(workloadClient, "pipeline-run", run, REQUEST_WAIT_MS, fetchImpl);
}

/** n180: Update of one output built from another plan: dryRun true first (nothing is written; the card gives
 * confirm_update), then dryRun false with that confirmation, which the engine requires before it writes. */
export function updateOne(
  workloadClient: WorkloadClientAPI,
  source: SourceRequest,
  output: OutputRequest,
  all: OutputRequest[],
  reviewFile: ReviewFile,
  created: CreatedRef[],
  dryRun: boolean,
  confirm?: string,
  fetchImpl?: Fetch
): Promise<ManyAnswer> {
  return call<ManyAnswer>(workloadClient, "build", updateBody(source, output, all, reviewFile, created, dryRun, confirm), BUILD_WAIT_MS, fetchImpl);
}

export function updateBody(
  source: SourceRequest,
  output: OutputRequest,
  all: OutputRequest[],
  reviewFile: ReviewFile,
  created: CreatedRef[],
  dryRun: boolean,
  confirm?: string
): Record<string, unknown> {
  if (!dryRun && !confirm) throw new Error("An update is sent only after its dry run: confirm_update is missing.");
  const outputs = all.map((o) => (o.kind === output.kind ? output : o));
  return {
    ...source, outputs, only: [output.kind], review: reviewFile, dry_run: dryRun, product: null, created,
    update: [output.kind], ...(dryRun ? {} : { confirm: { [output.kind]: confirm } }),
  };
}

/** n179: after the outputs, the data product and the data flow of the whole Create, from the created ids (no tool runs). */
export function finish(
  workloadClient: WorkloadClientAPI,
  source: SourceRequest,
  outputs: OutputRequest[],
  reviewFile: ReviewFile,
  product: { name: string; owner?: string } | null,
  created: CreatedRef[]
): Promise<ManyAnswer> {
  return call<ManyAnswer>(workloadClient, "build", { ...source, outputs, review: reviewFile, dry_run: false, product, created, finish: true });
}

/** n174: several outputs in one call, each through its MCP tool (workload_api.run_build_many). `created` is
 * outputs.json's list: the items this Krusgraph item built and may update in place; anything else of the same name is refused. */
export function buildMany(
  workloadClient: WorkloadClientAPI,
  source: SourceRequest,
  outputs: OutputRequest[],
  reviewFile: ReviewFile,
  dryRun: boolean,
  product: { name: string; owner?: string } | null,
  created: CreatedRef[],
  pending: PendingItem[] = [],
  opts: CallOptions & { products?: { id: string; name: string }[] } = {}
): Promise<ManyAnswer> {
  // n209: the dry run sends outputs.json's pending list too, so it adopts exactly what Create would adopt (n207's rule)
  return call<ManyAnswer>(workloadClient, "build", {
    ...source,
    outputs,
    review: reviewFile,
    dry_run: dryRun,
    product,
    created,
    ...(pending.length ? { pending } : {}),
    ...(opts.products?.length ? { products: opts.products } : {}),   // n222: the ticked suggestions
  }, REQUEST_WAIT_MS, undefined, (({ products: _p, ...o }) => o)(opts));
}

/** n198: the Data product page (POST /workload/v1/product, fabric_backend/product_life.py): status, retire (a dry run
 * first; the real call sends its confirm and, for Delete from Fabric, the data product's name typed), leftovers, adopt. */
export function product<T>(workloadClient: WorkloadClientAPI, body: Record<string, unknown>, fetchImpl?: Fetch, opts: CallOptions = {}): Promise<T> {
  return call<T>(workloadClient, "product", body, REQUEST_WAIT_MS, fetchImpl, opts);
}

/** n198: n200's read-only health route, when the engine has it (docs/HEALTH.md); any refusal means "not checked yet". */
export async function health(workloadClient: WorkloadClientAPI, body: Record<string, unknown>, fetchImpl?: Fetch): Promise<Record<string, any> | null> {
  try {
    return await callOnce<Record<string, any>>(workloadClient, "health", body, REQUEST_WAIT_MS, fetchImpl ?? ((u, i) => fetch(u, i)), false);
  } catch {
    return null;
  }
}

/** n228: the map or the data flow the editor shows, as a draw.io file (POST /workload/v1/drawio, fabric_backend/drawio.py).
 * The engine turns the data sent into a file; it reads nothing in Fabric and writes nothing. */
export function drawio<T>(workloadClient: WorkloadClientAPI, body: object, fetchImpl?: Fetch): Promise<T> {
  return callOnce<T>(workloadClient, "drawio", body, REQUEST_WAIT_MS, fetchImpl ?? ((u, i) => fetch(u, i)), false);
}

/** n229: "Verify what was built" (POST /workload/v1/verify, fabric_backend/verify_build.py): the items this Krusgraph item built are
 * read back and compared with their dry run by rules, the report's cards are counted again from the rows, and the next
 * steps of the data product come with it. Read-only; it may read for a while, so it goes through the background path. */
export function verify<T>(workloadClient: WorkloadClientAPI, body: object, fetchImpl?: Fetch, opts: CallOptions = {}): Promise<T> {
  return call<T>(workloadClient, "verify", body, REQUEST_WAIT_MS, fetchImpl, opts);
}

/** CA1: "Publish to OneLake catalog" (POST /workload/v1/catalog, fabric_backend/catalog_publish): product cards, the diff
 * of what would be written as the signed-in user, and handover files. A dry run unless dry_run is false and the dry run's
 * confirm is sent back; the engine writes only in a workspace its operator allows. Counting may take a while. */
export function catalog<T>(workloadClient: WorkloadClientAPI, body: object, fetchImpl?: Fetch, opts: CallOptions = {}): Promise<T> {
  return call<T>(workloadClient, "catalog", body, REQUEST_WAIT_MS, fetchImpl, opts);
}

/** W3: the data agent card's "Make it available in Copilot" (POST /workload/v1/agent-publish, workload_api.run_agent_publish):
 * a dry run that reads the agent and Microsoft 365 Copilot's requirements; with dry_run false and the dry run's confirm,
 * publishing in Fabric once. Only ever sent on the person's click. */
export function agentPublish<T>(workloadClient: WorkloadClientAPI, body: object, fetchImpl?: Fetch): Promise<T> {
  return callOnce<T>(workloadClient, "agent-publish", body, REQUEST_WAIT_MS, fetchImpl ?? ((u, i) => fetch(u, i)), false);
}

/** WB10 (#57): a file the editor offers, kept by the engine ten minutes behind a signed single-use link
 * (POST /workload/v1/file, fabric_backend/file_links.py); the editor opens the link with the host's openBrowserTab. */
export function file<T>(workloadClient: WorkloadClientAPI, body: object, fetchImpl?: Fetch): Promise<T> {
  return callOnce<T>(workloadClient, "file", body, REQUEST_WAIT_MS, fetchImpl ?? ((u, i) => fetch(u, i)), false);
}

/** WB10 (#64): the Data Science starter notebook, created in the item's workspace (POST /workload/v1/starter). A dry run
 * unless dry_run is false and the dry run's confirm is sent back; never run by Krusgraph, never overwriting. */
/** WB5: Load SAP demo data (POST /workload/v1/sap-demo, fabric_backend/workload_api.run_sap_demo): the sap_demo36
 * generator notebook, a dry run first, then Create with the dry run's confirm. Never run by Krusgraph. */
export function sapDemo<T>(workloadClient: WorkloadClientAPI, body: object, fetchImpl?: Fetch): Promise<T> {
  return callOnce<T>(workloadClient, "sap-demo", body, REQUEST_WAIT_MS, fetchImpl ?? ((u, i) => fetch(u, i)), false);
}

/** MLC: Load the multi-system demo (POST /workload/v1/multi-demo, fabric_backend/workload_api.run_multi_demo): the
 * multi_system_demo generator notebook, a dry run first, then Create with the dry run's confirm. Never run by Krusgraph. */
export function multiDemo<T>(workloadClient: WorkloadClientAPI, body: object, fetchImpl?: Fetch): Promise<T> {
  return callOnce<T>(workloadClient, "multi-demo", body, REQUEST_WAIT_MS, fetchImpl ?? ((u, i) => fetch(u, i)), false);
}

/** WB9: the pilot's self-check (POST /workload/v1/selfcheck, fabric_backend/workload_api.run_selfcheck): consent,
 * capacity, workspace access and a lakehouse, read as the signed-in user. Read only. */
export function selfcheck<T>(workloadClient: WorkloadClientAPI, body: object, fetchImpl?: Fetch): Promise<T> {
  return callOnce<T>(workloadClient, "selfcheck", body, REQUEST_WAIT_MS, fetchImpl ?? ((u, i) => fetch(u, i)), false);
}

export function starter<T>(workloadClient: WorkloadClientAPI, body: object, fetchImpl?: Fetch): Promise<T> {
  return callOnce<T>(workloadClient, "starter", body, REQUEST_WAIT_MS, fetchImpl ?? ((u, i) => fetch(u, i)), false);
}

/** ED3: Run now (POST /workload/v1/run, fabric_backend/workload_api.run_item): without run_id one run of a notebook or
 * pipeline Krusgraph created starts, as the signed-in user; with run_id its state is read (and, once it succeeded, the
 * output table's row count and first 10 rows when `preview` names it). Only ever sent on the person's click. */
export function runItem<T>(workloadClient: WorkloadClientAPI, body: object, fetchImpl?: Fetch): Promise<T> {
  return callOnce<T>(workloadClient, "run", body, REQUEST_WAIT_MS, fetchImpl ?? ((u, i) => fetch(u, i)), false);
}

/** WB4: Recommended analyses (POST /workload/v1/analysis, fabric_backend/workload_api.run_analysis): analysis_plan's
 * ranking of the SAP order-to-cash analyses on the item's reviewed plan, with the notebooks of the ready A7, A8 and A3.
 * Read-only (counts only); it counts rows, so it goes through the background path like the check. */
export function analysis<T>(workloadClient: WorkloadClientAPI, body: object, fetchImpl?: Fetch, opts: CallOptions = {}): Promise<T> {
  return call<T>(workloadClient, "analysis", body, REQUEST_WAIT_MS, fetchImpl, opts);
}

/** LC3: the Lifecycle tab (POST /workload/v1/lifecycle, fabric_backend/workload_api.run_lifecycle): one action on the
 * record /app's Lifecycle view keeps. Reading the tab (view) runs the report's rules, so it goes through the background
 * path; approve_state reads one item being written, a short read of its own. Writes only on approve_confirm and
 * approve_item, reject and undo_confirm, each after its own dry run or dialog. */
export function lifecycle<T>(workloadClient: WorkloadClientAPI, body: Record<string, unknown>, fetchImpl?: Fetch, opts: CallOptions = {}): Promise<T> {
  if (body.action === "approve_state") {
    return callOnce<T>(workloadClient, "lifecycle", body, REQUEST_WAIT_MS, fetchImpl ?? ((u, i) => fetch(u, i)), false);
  }
  return call<T>(workloadClient, "lifecycle", body, REQUEST_WAIT_MS, fetchImpl, opts);
}

/** SWV1: the Clean up tab (POST /workload/v1/cleanup, fabric_backend/guided_cleanup.py), on the item's own workspace.
 * Reading runs the cost sweep's rules, so it goes through the background path; writes only on confirm and undo_confirm,
 * each after its own dry run and typed words. The route exists only while KRUSGRAPH_SWEEP is on. */
export function cleanup<T>(workloadClient: WorkloadClientAPI, body: Record<string, unknown>, fetchImpl?: Fetch, opts: CallOptions = {}): Promise<T> {
  return call<T>(workloadClient, "cleanup", body, REQUEST_WAIT_MS, fetchImpl, opts);
}

/** PRESCAN1: the names pass's answer (POST /workload/v1/scan, fabric_backend/prescan.py). `scan` is what the item keeps
 * as scan.json; `hidden` counts saved sources this sign-in cannot list, which are left out. */
export interface ScanAnswer {
  scan: import("./ModelItemDefinition").ScanFile;
  hidden: number;
  read: number;
  tables: number;
  sources_listed: number;
  note: string;
}

/** PRESCAN1: the names pass over the item's own workspace (read true), or the saved scan.json shown again for the sources
 * this sign-in can list (read false). Only metadata is read; nothing is written to Fabric. */
export function scan(workloadClient: WorkloadClientAPI, body: { workspace: string; item_id?: string; read: boolean; resume_from?: number;
  previous?: import("./ModelItemDefinition").ScanFile | null }, opts: CallOptions = {}, fetchImpl?: Fetch): Promise<ScanAnswer> {
  return call<ScanAnswer>(workloadClient, "scan", body, REQUEST_WAIT_MS, fetchImpl, opts);
}

/** n213: the organisation's trial or subscription (POST /workload/v1/access, fabric_backend/billing.py). Opening the item
 * calls it, which is also what starts the 30-day trial. `words` is the one quiet line ("" when there is nothing to say). */
export interface AccessAnswer {
  state: string;
  words: string;
  days_left?: number;
  trial_ends?: string;
  offer_url?: string;
  notice?: string;
  /** SWV1: present only while the engine's Clean up view is on; `apply` says whether it may switch schedules */
  cleanup?: { apply: boolean };
  /** PRESCAN1: present only while the engine's KRUSGRAPH_PRESCAN is on: the names pass and its first screen */
  prescan?: { max_sources: number; max_tables: number };
}

export async function access(workloadClient: WorkloadClientAPI, fetchImpl?: Fetch): Promise<AccessAnswer | null> {
  try {
    return await callOnce<AccessAnswer>(workloadClient, "access", {}, REQUEST_WAIT_MS, fetchImpl ?? ((u, i) => fetch(u, i)), false);
  } catch {
    return null;   // an older engine without the route, or any refusal: no line, nothing else changes
  }
}
