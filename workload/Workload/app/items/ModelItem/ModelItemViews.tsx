/**
 * The five views of the Krusgraph editor: empty state, review, choose outputs, preview (dry run), result.
 * n174: every output the MCP tools build (KINDS in buildWords.ts), one dry-run card each, the data product, the data flow
 * (FlowView.tsx), and the result with Open in Fabric and the portal steps left per item.
 * Copy follows the site: plain words, numbers only from the engine's answers, no claims about speed or compliance.
 * n173: the review shows the map (the MCP Apps cards' drawing, cardMap.ts) or the list, each row's check state
 * (green passed, red failed with its orphans or duplicates, grey not checked), Onto, Thinker and Builder in their own
 * colours with the site's figures, Thinker's questions with their choices inline, and Accept all. Words: modelWords.ts.
 */
import { RunNow } from "./RunNowView";
import { CsnChooser, SapDemo, SapDemoAnswer, SapFields } from "./SapViews";
import { FindingCards } from "./FindingsView";
import { openFindings } from "./findingWords";
import { CrossLinksLine, DocumentLinkCards, DocumentLinkCheckLine, DocumentLinksLine, LinkCards, LinkCheckLine, MatchCards, MatchCheckLine, MultiDemo,
  MultiDemoAnswer, SharedCustomerLine } from "./MatchesView";
import { matchesOf } from "./matchWords";
import { LandingHint } from "./AfterMirroringViews";
import { AFTER_MIRRORING_BUTTON, AFTER_MIRRORING_LINE, Landing, afterMirroringSteps } from "./afterMirroring";
import { CsnUpload } from "./csnUpload";
import { SEVERAL_LINE } from "./lakehouseWords";
import { EMPTY_LAKEHOUSE, ReadOnlySource, SapOffer, docsLink, everySchemaEmpty, isReadOnly, restType, sapMark, schemaChoiceLines, schemaOptions, schemaProblem, sourceButton, sourceNotes, targetButton, targetLine, tickedSchemas } from "./sourceWords";
import { ModelDiffList } from "./ModelDiffList";
import { diffShown } from "./modelDiff";
import React, { useState } from "react";
import {
  Badge,
  Body1,
  Button,
  Caption1,
  Card,
  Checkbox,
  DrawerBody,
  DrawerFooter,
  DrawerHeader,
  DrawerHeaderTitle,
  Field,
  Input,
  Link,
  MessageBar,
  MessageBarActions,
  MessageBarBody,
  OverlayDrawer,
  Popover,
  PopoverSurface,
  PopoverTrigger,
  Radio,
  RadioGroup,
  Spinner,
  Subtitle2,
  Switch,
  Tab,
  TabList,
  Title3,
} from "@fluentui/react-components";
import { CheckmarkCircle20Filled, Dismiss24Regular, ErrorCircle20Filled, Open24Regular, Warning20Filled } from "@fluentui/react-icons";
import { ItemEditorEmptyView } from "../../components/ItemEditor";
import { SelfCheck, SelfCheckAnswer } from "./SelfCheck";
import { AppChoices, BuildCard, DataFlow, DataProduct, EngineError, JobsCard, ManyAnswer, NoFact, OutputKind, PipelineRun, SchemasAnswer } from "./engineClient";
import {
  AppApi, AppDesign, AppPackageRecord, AppPreflight, APP_BEFORE_CREATE, BUILT_APP_NOTE, BUILT_APP_UNKNOWN, CHART_TYPE_WORDS, EDIT_NOTE, EDIT_TITLE, GROUPS, PREVIEW_NOTE, apiLines, builtChoices,
  builtWithoutPackage, chartTypes, choiceLines, designLines, editHref, featureOff, isApp, movePage, optionsOf, packageHref,
  pagesInOrder, preflightWords, readAppRecord, setAccent, setChartType, tickWarning, ticked, toggle,
} from "./appWords";
import {
  CreatedItem,
  OutputChoice,
  OutputsDefinition,
  ProductDefinition,
  ReviewFile,
  ReviewItem,
  MAX_SCHEMAS,
  ReviewStatus,
  SCHEMA_SEP,
  SourceDefinition,
  schemaWords,
  schemasOf,
  sortForReview,
} from "./ModelItemDefinition";
import {
  KINDS,
  KindInfo,
  OpenLink,
  cardFacts,
  cardProblem,
  cardTitle,
  choiceProblems,
  kindInfo,
  nameAction,
  nameLabel,
  needsChoice,
  noFactOf,
  refreshWords,
  openLinks,
  previewLine,
  resultLine,
  validName,
} from "./buildWords";
import { FlowView, PlanMap } from "./lazyParts";
import { ProofStrip } from "./proofStrip";   // PERF1: without the next steps (nextParts.tsx)   // n223: loaded when first shown
import { BUILD_IN_WORDS, BuildIn, buildIn, buildInLine, crossWorkspace, defaultLakehouseName, placeLine, targetRequest, validLakehouseName } from "./buildPlace";
import { builtOn, defaultsLine, notCheckedLine } from "./ed1Words";
import { ChosenProductsView } from "./SuggestedProductsView";
import { progressLabel } from "./createRun";
import { NEXT_CREATE, NEXT_CREATE_HINT } from "./createConfirm";
import { AgentChoices, AgentPanel, JobsPanel, PipelineChoices } from "./JobsViews";
import { RolesPanel } from "./RolesView";
import { AfterRunActions } from "./AfterRunActions";
import { agentOf, jobsOf, portalSteps, scheduleProblems } from "./jobsWords";
import { ICON_SIZE, KIND_TYPE, NOTICES, altBeside, itemIcon } from "./fabricIcons";
import { TypeIcon, TypeName } from "./itemIcons";
import { ONTO_EMPTY, DEFAULT_BUILD, FIRST_LINE, PIPELINE_PARTS, FootAct, FootChoice, ReviewPart, reviewFoot } from "./stepWords";
import { FootBar } from "./FootBar";

import { DRY_RUN_WORDS, dryRunState, isSuggestedSet, needsYou, outputSentence, summarySet, summaryTitle } from "./outputSummary";
import {
  APP_STEPS_TITLE, CardState, FINISH_CSS, LastCreate, STATE_MARK, banner, cardState, itemTypeLabel, keepUpToDate, nextSteps,
  readLastCreate, running, stepsTitle,
} from "./createWords";
import { MapData } from "./cardMap";
import { MASCOT_CSS } from "./cardMap.generated";
import { MascotSays } from "./mascotFigure";
import { pipelineCheer } from "./cheer";
import { CheerLine } from "./cheerView";
import { AgentGuide } from "./CopilotStep";
import { OntoWait } from "./OntoWait";
import { VerifyButton } from "./verifyBuilt";
import {
  Blocker, SharedError, createBlocker, earlierLabel, finishLabel, isWaiting, itemStatus, ownerLine, planLine, retryState, sameErrorLine,
  sharedErrors, splitBuilds, toFinish,
} from "./ed2Create";
import { FileActions } from "./fileOffer";   // WB10: downloads that work inside Fabric's frame
import { Wait, newWait } from "./waitWords";
import {
  CheckState,
  Choice,
  acceptAllTargets,
  checkLines,
  checkState,
  checkText,
  dryRunCheckLine,
  itemText,
  questions,
  ruleMeaning,
  sayings,
  summaryLines,
  totalsOf,
  holdsText,
  rejectedHoldingText,
  rejectedRowText,
} from "./modelWords";

/** F1: the empty view's sentence ("SAP via SAP Datasphere among it" read as a slip). */
/** SC1: why Find keys and relationships waits: no schema chosen yet (the request would have none to send). */
export const NO_SCHEMA_LINE = "Tick a schema above first; Krusgraph reads the tables of the schemas you tick.";

export const CHOOSE_SOURCE_WORDS =
  "Krusgraph reads the table and column names of a lakehouse, a warehouse, a SQL database or a mirrored database " +
  "(data mirrored into Fabric, for example SAP through SAP Datasphere) and proposes keys and relationships, each with the " +
  "rule that found it. Nothing is created until you choose Create.";

export type MascotKind = "onto" | "thinker" | "builder";
import "./ModelItem.scss";

/** n223: a wait in a view, drawn by the one loading component (OntoWait.tsx): Onto, the step, the slow line after 10 s
 * and the offer after 30 s. A plain label still works (a wait that started now, nothing known yet). */
export function Busy(props: { label?: string; wait?: Wait; mascotsOn?: boolean; onCancel?: () => void; skeleton?: number | false }) {
  const [since] = useState(() => Date.now());   // a label alone: its wait started when it was first shown
  const wait = props.wait ?? newWait(props.label ?? "Working…", since, { steps: [] });
  return (
    <div className="krusgraph-view">
      <OntoWait wait={wait} mascotsOn={props.mascotsOn} onCancel={props.onCancel} skeleton={props.skeleton} />
    </div>
  );
}

/** WB7: a Create refused for the licence (kind upgrade) gets the offer as a link, not only as text in the hint: no dead
 * end. Only an https address is linked; the dry run stays one click away. */
export function upgradeLink(error?: EngineError): string | undefined {
  const url = error?.kind === "upgrade" ? error.upgrade_url : undefined;
  return url && url.startsWith("https://") ? url : undefined;
}

/** W1: a hint's docs address ("Step by step: https://…/docs#first-time-errors") as a link; the text reads the same. */
export function HintText({ hint }: { hint: string }) {
  const url = docsLink(hint);
  if (!url) return <>{hint}</>;
  const at = hint.indexOf(url);
  return (
    <>
      {hint.slice(0, at)}
      <Link href={url} target="_blank" rel="noopener noreferrer">{url}</Link>
      {hint.slice(at + url.length)}
    </>
  );
}

/** WB8, AT1 (2.4): the request's correlation id, the one thing support needs to find the engine's log lines of it. */
export function Reference({ id }: { id?: string | string[] }) {
  const ids = (Array.isArray(id) ? id : id ? [id] : []).filter((x) => !!x);
  if (ids.length === 0) return null;
  return (
    <span className="kg-reference">
      {" "}Reference for support: {ids.map((x, n) => <React.Fragment key={x}>{n ? ", " : ""}<code>{x}</code></React.Fragment>)}
    </span>
  );
}

export function ErrorBar({ error }: { error?: EngineError }) {
  if (!error) return null;
  const offer = upgradeLink(error);
  return (
    // U2: multiline, as an engine's error is often a few sentences (and the reflow measure needs no ResizeObserver)
    <MessageBar intent={offer ? "warning" : "error"} layout="multiline">
      <MessageBarBody>
        {error.error}
        {error.hint ? <> <HintText hint={error.hint} /></> : ""}
        <Reference id={error.correlation_id} />
      </MessageBarBody>
      {offer && (
        <MessageBarActions>
          <Link href={offer} target="_blank" rel="noopener noreferrer">Subscribe in Microsoft Marketplace</Link>
        </MessageBarActions>
      )}
    </MessageBar>
  );
}

// ------------------------------------------------------------------ 1. empty state ----------------------------------

/** n179: the schema, chosen from the lakehouse's own list (exact names, with their tables); a text field only when the
 * list could not be read, with the reason. */
export function SchemaChoice(props: {
  schema: string;
  schemas: { loading: boolean; list?: SchemasAnswer; error?: EngineError; wait?: Wait };
  onSchemaChange: (schema: string) => void;
  mascotsOn?: boolean;
  /** W13: the source's name, for the no-access sentence */
  sourceName?: string;
  /** W1: the error bar above already says the lakehouse is empty */
  emptyShown?: boolean;
}) {
  const { loading, list, error } = props.schemas;
  // n223: a list kept in the item shows at once while it is read again; without one, the wait is Onto's line
  if (loading && !list) return <Busy wait={props.schemas.wait} label="Reading the lakehouse's schemas…" skeleton={2} mascotsOn={props.mascotsOn} />;
  if (error && !schemaProblem(error, props.sourceName ?? "").typeIt) {
    // W13: no access is not fixed by typing a schema: say what to ask for (the field would only lead to the same 403)
    return (
      <MessageBar intent="warning" role="alert">
        <MessageBarBody>{schemaProblem(error, props.sourceName ?? "").line}</MessageBarBody>
      </MessageBar>
    );
  }
  if (error || !list) {
    return (
      <Field label="Schema" hint={error ? schemaProblem(error, props.sourceName ?? "").line : "Choose a lakehouse first"}>
        <Input value={props.schema} disabled={!error} onChange={(_, d) => props.onSchemaChange(d.value)} />
      </Field>
    );
  }
  // W1: system schemas (_rsc, sys, ...) are left out; source schemas first, Krusgraph's own marked and after them
  const options = schemaOptions(list);
  if (everySchemaEmpty(list)) {
    // W1: one plain sentence instead of a list of greyed schemas (and, on Find keys, an error naming only dbo); the
    // editor's error bar says the same with the docs link once the review was tried, so it is not shown twice
    return props.emptyShown ? null : (
      <MessageBar intent="warning" data-w1="empty-lakehouse">
        <MessageBarBody>{EMPTY_LAKEHOUSE}</MessageBarBody>
      </MessageBar>
    );
  }
  if (!options.length) return <Caption1>{list.note}</Caption1>;
  // MLA: checkboxes; the ticked schemas are planned together (the request sends them joined by "+", schemaChoiceLines)
  const chosen = tickedSchemas(props.schema, options);
  const full = chosen.length >= MAX_SCHEMAS;
  const flip = (name: string, on: boolean) => {
    const next = options.map((o) => o.schema).filter((n) => (n === name ? on : chosen.includes(n)));
    props.onSchemaChange(next.join(SCHEMA_SEP));
  };
  const lines = schemaChoiceLines(chosen, options);
  return (
    <Field label="Schemas" hint={list.preselect ? "The only schema with tables is selected." : "Tick the schemas to plan."}>
      <div role="group" aria-label="Schemas" className="kg-schema-list">
        {options.map((x) => (
          <Checkbox key={x.schema} value={x.schema} checked={chosen.includes(x.schema)} data-own={x.own} label={x.label}
            disabled={x.tables === 0 || (full && !chosen.includes(x.schema))}
            onChange={(_, d) => flip(x.schema, !!d.checked)} />
        ))}
      </div>
      {lines.map((l) => <Caption1 as="p" key={l.kind} role="status" data-mla={l.kind}>{l.text}</Caption1>)}
    </Field>
  );
}

/** n179: the delegated permissions an output needs, folded: the text is kept for whoever sets up Entra. */
export function PermissionsNote({ needs, extra }: { needs: string[]; extra?: string }) {
  if (!needs.length) return null;
  return (
    <details className="krusgraph-permissions">
      <summary>
        <Caption1>Permissions</Caption1>
      </summary>
      <Caption1>
        Needs the delegated permission {needs.join(", and ")}.{extra ? ` ${extra}` : ""}
      </Caption1>
    </details>
  );
}

export function EmptyView(props: {
  source?: SourceDefinition;
  schema: string;
  schemas: { loading: boolean; list?: SchemasAnswer; error?: EngineError; wait?: Wait };
  onSchemaChange: (schema: string) => void;
  onChooseLakehouse: () => void;
  /** AM1 (U-26): the after-mirroring path: the picker for mirrored databases only */
  onChooseMirror?: () => void;
  mascotsOn?: boolean;
  /** n201: a read-only source's target lakehouse */
  onChooseTarget?: () => void;
  onReview: () => void;
  /** WB9: the pilot's self-check, when the item's workspace is known */
  onSelfCheck?: () => Promise<SelfCheckAnswer>;
  /** W1: the error bar already shows the empty-lakehouse sentence */
  emptyShown?: boolean;
  /** MLB1: the lakehouses added to this one (LakehousesView), under its schemas */
  more?: React.ReactNode;
  /** MLB1: several lakehouses are chosen: Find keys waits until the shortcuts exist */
  several?: boolean;
}) {
  const { source } = props;
  const readOnly = !!source && isReadOnly(source.itemType);
  return (
    <ItemEditorEmptyView
      title="Choose a source"
      description={FIRST_LINE}
      customContent={
        <div className="krusgraph-empty-form">
          {props.mascotsOn !== false && (
            // WB6 (F7): Onto and one plain sentence instead of the kit's check-mark picture; the figure is decorative,
            // the sentence is text. With the mascots off, the title and first line above say the same.
            <section className="kg-empty-onto" aria-label="Onto">
              <style>{MASCOT_CSS}</style>
              <ul className="krusgraph-mascots"><MascotSays kind="onto" pose="explain" text={ONTO_EMPTY} /></ul>
            </section>
          )}
          <details className="kg-how">
            <summary><Caption1>What Krusgraph reads, and what it changes</Caption1></summary>
            <Caption1 as="p">{CHOOSE_SOURCE_WORDS}</Caption1>
          </details>
          <Button appearance={source ? "secondary" : "primary"} onClick={props.onChooseLakehouse}
            icon={source ? <TypeIcon type={restType(source.itemType)} beside={sourceButton(source)} /> : undefined}>
            {sourceButton(source)}
          </Button>
          {props.onChooseMirror && restType(source?.itemType) !== "MirroredDatabase" && (
            <section className="kg-after-mirroring" aria-label="After mirroring">
              <Button appearance="secondary" onClick={props.onChooseMirror} data-am1="mirror">{AFTER_MIRRORING_BUTTON}</Button>
              <Caption1 as="p">{AFTER_MIRRORING_LINE}</Caption1>
            </section>
          )}
          {source && <SchemaChoice schema={props.schema} schemas={props.schemas} onSchemaChange={props.onSchemaChange} mascotsOn={props.mascotsOn}
            sourceName={source.displayName} emptyShown={props.emptyShown} />}
          {source && props.schemas.loading && props.schemas.list && (
            <Caption1 role="status">The schemas kept in this item are shown; reading them again…</Caption1>
          )}
          {props.more}
          {readOnly && (
            <>
              <Body1>{targetLine(source, source.target)}</Body1>
              <Button appearance="secondary" onClick={props.onChooseTarget}
                icon={<TypeIcon type="Lakehouse" beside={targetButton(source.target)} />}>{targetButton(source.target)}</Button>
            </>
          )}
          {props.several && <Caption1 as="p" role="status" data-mlb="several">{SEVERAL_LINE}</Caption1>}
          <Button appearance={source && !props.several ? "primary" : "secondary"} disabled={!source || !!props.several || !props.schema.trim() || (props.schemas.loading && !props.schemas.list) ||
            (!!props.schemas.error && !schemaProblem(props.schemas.error, source.displayName).typeIt)} onClick={props.onReview}>
            Find keys and relationships
          </Button>
          {source && !props.schema.trim() && !props.schemas.loading && !props.schemas.error && (
            <Caption1 as="p" role="status" data-sc1="no-schema">{NO_SCHEMA_LINE}</Caption1>
          )}
          <SelfCheck send={props.onSelfCheck} />
        </div>
      }
    />
  );
}

// ------------------------------------------------------------------ the mascots (n173) -----------------------------

// W3: MascotSays lives in mascotFigure.tsx (the cheer line uses it too, without importing this file); kept exported here
export { MascotSays };

export function Mascots(props: { on: boolean; onToggle: () => void; children: React.ReactNode; plain: string[] }) {
  return (
    <section className="krusgraph-mascots-wrap" aria-label="What Onto, Thinker and Builder say">
      <style>{MASCOT_CSS}</style>
      <Switch checked={props.on} onChange={props.onToggle} label={props.on ? "Mascots: on" : "Mascots: off"} />
      {props.on ? (
        <ul className="krusgraph-mascots">{props.children}</ul>
      ) : (
        props.plain.filter(Boolean).map((line) => <Body1 key={line}>{line}</Body1>)
      )}
    </section>
  );
}

// ------------------------------------------------------------------ 2. review ---------------------------------------

const STATUS_LABEL: Record<ReviewStatus, string> = {
  open: "Waiting for you",
  proposed: "Suggested",
  accepted: "Accepted",
  rejected: "Rejected",
};

const CHECK_BADGE: Record<CheckState, { color: "success" | "danger" | "warning" | "informative"; label: string }> = {
  passed: { color: "success", label: "Passed" },
  failed: { color: "danger", label: "Failed" },
  stale: { color: "warning", label: "Check again" },
  not_checked: { color: "informative", label: "Not checked" },
};

/** U2 (backlog U-04, docs/WORKLOAD-UX-DESIGN.md 4.2): the rule that produced a key or a link opens in a popover, which a
 * tap on a phone and Enter or Space on a keyboard open, where a tooltip could only be hovered. Its name starts with the
 * rule as shown (WCAG 2.5.3). */
export function RulePill({ rule }: { rule: string }) {
  return (
    <Popover withArrow positioning="below-start">
      <PopoverTrigger disableButtonEnhancement>
        <button type="button" className="krusgraph-pill-button" aria-label={`${rule}: the rule that found it`} data-rule={rule}>
          <Badge appearance="tint" color={rule.startsWith("K") ? "brand" : "informative"} className="krusgraph-pill">
            {rule}
          </Badge>
        </button>
      </PopoverTrigger>
      <PopoverSurface className="krusgraph-rule-popover" aria-label={`Rule ${rule}`}>
        <Body1 as="p"><strong>{rule}</strong>: {ruleMeaning(rule)}</Body1>
      </PopoverSurface>
    </Popover>
  );
}

/** One key or link. U2: Accept and Reject only on Decide, next to the evidence (the check's words and badge). */
function ReviewRow(props: { item: ReviewItem; onDecide: (id: string, status: ReviewStatus) => void; sap?: SapOffer; decide?: boolean }) {
  const { item } = props;
  const st = checkState(item);
  const pack = sapMark(props.sap, item.id);                      // n201: "from the SAP pack", with the pack's sources
  const holds = holdsText(item);                                 // n209: a link the rows hold says so next to Reject
  const lost = rejectedRowText(item);
  return (
    <li className={`krusgraph-row krusgraph-row-${item.review} krusgraph-check-${st}${props.decide ? "" : " krusgraph-row-read"}`} data-id={item.id} data-check={st}>
      <RulePill rule={item.rule} />
      <div className="krusgraph-row-what">
        <Body1>{itemText(item)}</Body1>
        <Caption1 className="krusgraph-row-check">{checkText(item)}</Caption1>
        {pack && (
          <Caption1 className="krusgraph-row-pack" data-from="sap-pack">
            {pack.text}{" "}
            {pack.sources.map((src, i) => (
              <React.Fragment key={src.url + i}>
                {i > 0 && "; "}
                <a href={src.url} target="_blank" rel="noreferrer">{src.title}</a>
              </React.Fragment>
            ))}
          </Caption1>
        )}
      </div>
      <Badge appearance="filled" color={CHECK_BADGE[st].color} className="krusgraph-check-badge">
        {CHECK_BADGE[st].label}
      </Badge>
      <Caption1 className="krusgraph-row-status">{STATUS_LABEL[item.review]}</Caption1>
      {/* U2: one primary per screen: a decision shows as pressed (aria-pressed and a check mark), never as a primary */}
      {props.decide && (
        <>
          <Button size="small" appearance={item.review === "accepted" ? "outline" : "secondary"} icon={item.review === "accepted" ? <CheckmarkCircle20Filled /> : undefined}
            aria-pressed={item.review === "accepted"} onClick={() => props.onDecide(item.id, "accepted")}>
            Accept
          </Button>
          <Button size="small" appearance={item.review === "rejected" ? "outline" : "secondary"} icon={item.review === "rejected" ? <Dismiss24Regular /> : undefined}
            aria-pressed={item.review === "rejected"} onClick={() => props.onDecide(item.id, "rejected")}>
            Reject
          </Button>
        </>
      )}
      {props.decide && holds && <Caption1 className="krusgraph-row-holds" data-holds="true">{holds}</Caption1>}
      {lost && (
        <MessageBar intent="warning" className="krusgraph-row-lost"><MessageBarBody>{lost}</MessageBarBody></MessageBar>
      )}
    </li>
  );
}

// n223: the map (planMapView.tsx) loads when a review first shows it: lazyParts.PlanMap

/**
 * The review, as two screens (U2, backlog U-04, docs/WORKLOAD-UX-DESIGN.md 4.2 and 4.3):
 * - part "map", step 2 Check: the map with Onto's totals, Thinker's questions and the check that ran on its own after
 *   Find keys; the list beside the map says the same in words, without Accept and Reject;
 * - part "decide", step 3 Decide: what the check proved (tiles, Thinker's result, the proof strip), and every key and link
 *   with its evidence and its own Accept and Reject. The primary, in the foot bar, is Accept all that passed, which also
 *   starts the dry run; when something failed and still waits, Review the ones that failed.
 * Each screen has one primary action, in the foot bar (FootBar.tsx).
 */
export function ReviewView(props: {
  source: SourceDefinition;
  review: ReviewFile;
  map?: MapData;
  answered: Record<string, string>;
  checking: boolean;
  mascotsOn: boolean;
  onToggleMascots: () => void;
  onDecide: (id: string, status: ReviewStatus) => void;
  onAcceptAll: (onlyPassed: boolean) => void;
  onCheck: () => void;
  onChoice: (choice: Choice) => void;
  /** n201: a read-only source, and the SAP pack's items with their sources */
  readOnly?: ReadOnlySource;
  sap?: SapOffer;
  /** AM1 (I-41, U-26): what landed the tables, shown and never applied; on a mirrored database, the path's steps too */
  landing?: Landing;
  /** W13: the step after the review, the dry run (U2: Next: Dry run on Decide when nothing waits) */
  onNext?: () => void;
  /** WB5: the CSN file chosen in the editor, and choosing or removing one */
  csn?: CsnUpload;
  onCsn?: (v: CsnUpload | null) => void;
  /** WB5: Load SAP demo data (shown when the review found no SAP tables) */
  onSapDemo?: (dryRun: boolean, confirm?: string) => Promise<SapDemoAnswer>;
  /** U2: which screen: the map (step 2, Check; the default) or the evidence with Accept (step 3, Decide) */
  part?: ReviewPart;
  /** U2: going between the two screens (the foot bar's Next: Decide and Back) */
  onPart?: (part: ReviewPart) => void;
  /** U2: Back from the map, to the source */
  onBack?: () => void;
  /** U2: Accept all that passed, then the dry run, in one click (the editor keeps both in one step) */
  onAcceptAndDryRun?: () => void;
  /** MLC: a tap on a link between systems (Accept the link, Keep them apart, Undo) */
  onMatch?: (id: string, status: "accepted" | "rejected" | "proposed") => void;
  /** MLC: Load the multi-system demo (shown with several schemas ticked and no links between systems counted) */
  onMultiDemo?: (dryRun: boolean, confirm?: string) => Promise<MultiDemoAnswer>;
  /** MLD: a tap on a link between schemas (Accept the link, Leave it out, Undo) */
  onLink?: (id: string, status: "accepted" | "rejected" | "proposed") => void;
  /** DEC1: a tap on a link between two systems' documents (Accept the link, Leave it out, Undo) */
  onDocumentLink?: (id: string, status: "accepted" | "rejected" | "proposed") => void;
  /** SR6a: a tap on an SAP finding (A rule here, Not a rule here, Undo); kept in the review, nothing built changes */
  onFinding?: (id: string, status: "accepted" | "rejected" | "proposed") => void;
}) {
  const part: ReviewPart = props.part ?? "map";
  const [tab, setTab] = useState<"map" | "list">("map");
  const [onlyFailed, setOnlyFailed] = useState(false);
  const listRef = React.useRef<HTMLDetailsElement>(null);
  const notes = sourceNotes(props.readOnly, props.sap);
  const items = sortForReview(props.review.items);
  const say = sayings(props.review, props.answered);
  const qs = questions(props.review, props.answered);
  const totals = totalsOf(props.review);
  const toAccept = acceptAllTargets(props.review, true).length;
  const failedCount = totals.keys.failed + totals.relationships.failed;
  const failedOpen = props.review.items.filter((it) => checkState(it) === "failed" && (it.review === "proposed" || it.review === "open")).length;
  const notChecked = notCheckedLine(props.review?.items as never, totals.checked);
  const foot = reviewFoot(part, { checked: totals.checked, toAccept, failedOpen, findingsOpen: props.onFinding ? openFindings(props.review) : 0 });
  const tables = Object.keys(((props.review?.snapshot as { tables?: object }) ?? {}).tables ?? {}).length || (props.map?.tables?.length ?? 0);
  const keys = props.review.items.filter((it) => it.type === "key").length;
  const links = props.review.items.length - keys;
  const act = (a: FootAct) => () => {
    if (a === "check") props.onCheck();
    else if (a === "decide") props.onPart?.("decide");
    else if (a === "dry_run") props.onNext?.();
    else if (a === "accept") (props.onAcceptAndDryRun ?? (() => props.onAcceptAll(true)))();
    else if (a === "failed") {
      setOnlyFailed(true);
      if (listRef.current) listRef.current.open = true;
      setTimeout(() => listRef.current?.querySelector<HTMLElement>("summary")?.focus(), 0);
    }
  };
  const button = (c: FootChoice) => ({ label: c.label, onClick: act(c.act), id: c.act,
    disabled: props.checking || (c.act === "dry_run" && !props.onNext) || (c.act === "decide" && !props.onPart) });
  const shownItems = onlyFailed ? items.filter((it) => checkState(it) === "failed") : items;
  const title = part === "map" ? "Check: the map" : "Decide: what the rows proved";
  return (
    <div className="krusgraph-view" data-part={part}>
      <Title3 as="h1" className="kg-step-title">{title}</Title3>
      <Caption1 as="p" className="kg-step-source">{props.source.displayName} / {schemaWords(props.source.schema)}</Caption1>
      {part === "map" ? (
        <Mascots on={props.mascotsOn} onToggle={props.onToggleMascots} plain={[...summaryLines(props.review), ...checkLines(props.review)]}>
          <MascotSays kind="onto" text={say.onto} pose={say.glad ? "celebrate" : "explain"} glad={say.glad} />
        </Mascots>
      ) : (
        <Mascots on={props.mascotsOn} onToggle={props.onToggleMascots}
          plain={[...summaryLines(props.review), ...checkLines(props.review), say.thinker ?? ""]}>
          <MascotSays kind="onto" text={say.onto} pose={say.glad ? "celebrate" : "explain"} glad={say.glad} />
          <MascotSays kind="thinker" text={say.thinker} pose={failedCount ? "notice" : totals.checked ? "calm" : "think"} />
        </Mascots>
      )}
      {part === "map" && notes.length > 0 && (
        <section className="krusgraph-source-notes" aria-label="About this source">
          {notes.map((line) => <Body1 key={line}>{line}</Body1>)}
        </section>
      )}
      {part === "map" && (
        <LandingHint landing={props.landing} steps={restType(props.source.itemType) === "MirroredDatabase"
          ? afterMirroringSteps({ source: { itemType: "MirroredDatabase", displayName: props.source.displayName }, landing: props.landing,
            csnChosen: !!props.csn, checked: !!totals.checked })
          : undefined} />
      )}
      {part === "map" && <SapFields sap={props.sap} />}
      {part === "map" && props.onCsn && <CsnChooser csn={props.csn} disabled={props.checking} onCsn={props.onCsn} />}
      {part === "map" && !props.sap && props.onSapDemo && <SapDemo send={props.onSapDemo} />}
      {part === "map" && <MatchCheckLine review={props.review} />}
      {part === "map" && <LinkCheckLine review={props.review} />}
      {part === "map" && <DocumentLinkCheckLine review={props.review} />}
      {part === "map" && props.onMultiDemo && schemasOf(props.source).length > 1 && !matchesOf(props.review).length && (
        <MultiDemo send={props.onMultiDemo} />
      )}

      {part === "map" && (
        <ul className="kg-proof kg-map-tiles" aria-label="What I found">
          {tables > 0 && <li><strong>{tables}</strong><Caption1>{tables === 1 ? "table" : "tables"}</Caption1></li>}
          <li><strong>{keys}</strong><Caption1>{keys === 1 ? "key" : "keys"}</Caption1></li>
          <li><strong>{links}</strong><Caption1>{links === 1 ? "link" : "links"}</Caption1></li>
        </ul>
      )}

      {part === "decide" && totals.checked > 0 && (
        <div className="krusgraph-legend" aria-label="What the check found">
          <Badge appearance="filled" color={totals.keys.passed + totals.relationships.passed ? "success" : "informative"}>
            {totals.keys.passed + totals.relationships.passed} passed
          </Badge>
          <Badge appearance="filled" color={failedCount ? "danger" : "informative"}>{failedCount} failed</Badge>
          <Badge appearance="filled" color="informative">
            {totals.keys.not_checked + totals.relationships.not_checked + totals.keys.stale + totals.relationships.stale} not checked
          </Badge>
          {/* U2: the check again, next to what it found (secondary; the words the after-Create guidance names) */}
          <Button appearance="secondary" disabled={props.checking} onClick={props.onCheck} data-u2="check-again">
            Check against the rows again
          </Button>
        </div>
      )}

      {/* ED1: which items the check did not count, and why, in one line */}
      {notChecked && <Caption1 as="p" data-ed1="not-checked">{notChecked.text}{notChecked.again ? " Krusgraph checks them again on its own." : ""}</Caption1>}
      {part === "decide" && totals.checked > 0 && <ProofStrip review={props.review} />}
      {part === "decide" && props.onMatch && <MatchCards review={props.review} onDecide={props.onMatch} disabled={props.checking} />}
      {part === "decide" && props.onLink && <LinkCards review={props.review} onDecide={props.onLink} disabled={props.checking} />}
      {part === "decide" && props.onDocumentLink && (
        <DocumentLinkCards review={props.review} onDecide={props.onDocumentLink} disabled={props.checking} />
      )}
      {part === "decide" && props.onFinding && <FindingCards review={props.review} onDecide={props.onFinding} disabled={props.checking} />}

      {/* U2: Thinker's questions are decisions, so they are on Decide, right under Thinker's "left for you, below" */}
      {part === "decide" && qs.length > 0 && (
        <section aria-label="Thinker's questions">
          <ul className="krusgraph-mascots">
            {qs.map((q) => (
              <MascotSays key={q.about} kind="thinker" text={props.mascotsOn ? q.text : undefined} pose="think">
                {!props.mascotsOn && <Body1>{q.text}</Body1>}
                <div className="krusgraph-choices">
                  {q.choices.slice(0, 8).map((c) => (
                    <Button key={c.label} size="small" onClick={() => props.onChoice(c)}>
                      {c.label}
                    </Button>
                  ))}
                </div>
              </MascotSays>
            ))}
          </ul>
        </section>
      )}

      {rejectedHoldingText(props.review) && (
        <MessageBar intent="warning" data-lost="relationships">
          <MessageBarBody>{rejectedHoldingText(props.review)}</MessageBarBody>
        </MessageBar>
      )}
      {part === "map" ? (
        <>
          <TabList selectedValue={tab} onTabSelect={(_, d) => setTab(d.value as "map" | "list")} aria-label="Map or list">
            <Tab value="map">Map</Tab>
            <Tab value="list">List ({items.length})</Tab>
          </TabList>
          {tab === "map" ? (
            <PlanMap map={props.map} review={props.review} />
          ) : (
            <section aria-label="Keys and links">
              <ul className="krusgraph-list">
                {items.map((it) => (
                  <ReviewRow key={it.id} item={it} onDecide={props.onDecide} sap={props.sap} />
                ))}
              </ul>
            </section>
          )}
        </>
      ) : (
        <details className="kg-decide-list" ref={listRef} open={onlyFailed || totals.checked === 0 || undefined}>
          <summary>
            {onlyFailed ? `Show the ${shownItems.length} that failed, one by one` : `Show the ${items.length}, one by one`}
          </summary>
          {onlyFailed && (
            <Button appearance="subtle" onClick={() => setOnlyFailed(false)} data-u2="show-all">Show all {items.length}</Button>
          )}
          <section aria-label="Keys and links">
            <ul className="krusgraph-list">
              {shownItems.map((it) => (
                <ReviewRow key={it.id} item={it} onDecide={props.onDecide} sap={props.sap} decide />
              ))}
            </ul>
          </section>
        </details>
      )}
      <FootBar
        hint={foot.hint}
        back={part === "decide" ? (props.onPart ? { onClick: () => props.onPart?.("map") } : undefined) : props.onBack ? { onClick: props.onBack } : undefined}
        secondary={foot.secondary.map(button)}
        primary={button(foot.primary)}
      />
    </div>
  );
}

// ------------------------------------------------------------------ 3. choose outputs (n174: every output) ----------

/** n221: where the outputs are built. This item's workspace is the default, so a Model in a new workspace builds its
 * own data product there; the source's workspace builds beside the source, as before n221. ED1 (the founder, 21 November
 * 2026): one line says where silver and gold go (placeLine, the same targetRequest the dry run sends); the workspace, the
 * lakehouse and its name are under Change. In another workspace with no lakehouse chosen, Create makes one named after
 * the source (or uses it when it is there): no checkbox. */
export function BuildInChoice(props: {
  source: SourceDefinition;
  itemWorkspaceId?: string;
  onBuildIn: (patch: { buildIn?: BuildIn; createLakehouse?: string | null }) => void;
  onChooseTarget?: () => void;
  /** ED1: Change is open */
  open?: boolean;
  /** ED2: the data product's or the item's name, which the default lakehouse is named after */
  named?: string;
}) {
  const { source } = props;
  const cross = crossWorkspace(source, props.itemWorkspaceId);
  const t = targetRequest(source, props.itemWorkspaceId, props.named);
  const make = source.createLakehouse ?? (cross ? defaultLakehouseName(source.displayName, props.named) : undefined);
  return (
    <section className="krusgraph-build-in" aria-label="Build in">
      <Body1 data-ed1="place">{placeLine(source, props.itemWorkspaceId, props.named)}</Body1>
      {props.open && (
        <div className="kg-change" aria-label="Where it is built">
          <Field label="Build in">
            <RadioGroup layout="horizontal" value={buildIn(source)} onChange={(_, d) => props.onBuildIn({ buildIn: d.value as BuildIn })}>
              {(["item", "source"] as BuildIn[]).map((w) => <Radio key={w} value={w} label={BUILD_IN_WORDS[w]} />)}
            </RadioGroup>
          </Field>
          <Caption1 as="p">{buildInLine(source, props.itemWorkspaceId)}</Caption1>
          {cross && props.onChooseTarget && (
            <Button size="small" appearance="secondary" onClick={props.onChooseTarget}>
              {source.target ? `Lakehouse for silver and gold: ${source.target.displayName}` : "Choose another lakehouse for silver and gold"}
            </Button>
          )}
          {cross && !t.lakehouse && make !== undefined && (
            <Field label="Name of the lakehouse Create makes" validationState={validLakehouseName(make) ? "none" : "error"}
              validationMessage={validLakehouseName(make) ? undefined : "Letters, digits and underscores, starting with a letter"}>
              <Input value={make} onChange={(_, d) => props.onBuildIn({ createLakehouse: d.value })} />
            </Field>
          )}
        </div>
      )}
    </section>
  );
}

/** GOLD2 (a tester's run of 18 December 2026: an empty gold schema and nothing said): why the plan has no fact table,
 * what gold holds instead and what would change it (gold.no_fact_reason), as a warning; Create stays possible. */
export function NoFactNote(props: { noFact?: NoFact; place: string }) {
  const n = props.noFact;
  if (!n) return null;
  return (
    <MessageBar intent="warning" layout="multiline" aria-label="No fact table" data-gold2={props.place}>
      <MessageBarBody>
        {n.words}
        {n.why.length > 0 && (
          <ul className="krusgraph-list" aria-label="Why">
            {n.why.map((w) => <li key={w}>{w}</li>)}
          </ul>
        )}
        {n.fix.length > 0 && (
          <ul className="krusgraph-list" aria-label="What changes it">
            {n.fix.map((w) => <li key={w}>{w}</li>)}
          </ul>
        )}
      </MessageBarBody>
    </MessageBar>
  );
}

export function OutputsView(props: {
  choices: OutputChoice[];
  onChange: (choices: OutputChoice[]) => void;
  created: CreatedItem[];
  product: { on: boolean; name: string };
  onProduct: (p: { on: boolean; name: string }) => void;
  stored?: ProductDefinition;
  onOpen: (item: OpenLink["item"]) => void;
  onPreview: () => void;
  /** n185: the last dry run said the sign-in cannot run or schedule pipelines: the two choices are shown disabled */
  jobsBlocked?: JobsCard["permission"];
  /** n221: Build in (this item's workspace by default) and the lakehouse for silver and gold there */
  source?: SourceDefinition;
  itemWorkspaceId?: string;
  onBuildIn?: (patch: { buildIn?: BuildIn; createLakehouse?: string | null }) => void;
  onChooseTarget?: () => void;
  /** n222: the suggested data products panel, shown before Preview */
  extra?: React.ReactNode;
  /** GOLD2: why there is no data product suggestion, said outside the More outputs fold */
  noSuggestion?: string;
  /** GOLD2: the last dry run found no fact table: said above the outputs */
  noFact?: NoFact;
  /** ED1: Change on the report's "Built on": a picker of the semantic models in the workspace (no free text) */
  onPickModel?: () => void;
  /** ED1: Change open from the start (tests) */
  changeOpen?: boolean;
  /** SC1: the last dry run's diagram: the semantic model's "Built on" says what its box there says */
  flow?: DataFlow | null;
  /** ED2: the data product's owner: the one chosen, else the signed-in person (the same line as the dry run's) */
  owner?: string | null;
  /** U1: shown inside the dry run's Change drawer: no heading of its own (the drawer has it), the button says Dry run
   * again, and the fold of the names and settings says Show */
  inDrawer?: boolean;
}) {
  const [changing, setChanging] = React.useState(!!props.changeOpen);
  const pipe = props.choices.find((c) => c.type === "pipeline" && c.enabled);
  const problems = [...choiceProblems(props.choices, props.created), ...(pipe ? scheduleProblems(jobsOf(pipe).schedule) : [])];
  const productOk = !props.product.on || /^[A-Za-z0-9][A-Za-z0-9 _.-]{0,79}$/.test(props.product.name.trim());
  // SM3: ticking or unticking the pipeline ticks its silver and gold notebooks with it, as the chat's pipeline has them
  const set = (kind: string, patch: Partial<OutputChoice>) =>
    props.onChange(props.choices.map((c) => (c.type === kind ? { ...c, ...patch }
      : kind === "pipeline" && patch.enabled !== undefined && (PIPELINE_PARTS as readonly string[]).includes(c.type) ? { ...c, enabled: patch.enabled } : c)));
  // SM3: the three defaults first (stepWords.DEFAULT_BUILD), the other six under "More outputs"
  const isMain = (k: OutputKind) => (DEFAULT_BUILD as readonly string[]).includes(k);
  const main = DEFAULT_BUILD.map((d) => KINDS.find((k) => k.kind === d)!).filter(Boolean);
  const more = KINDS.filter((k) => !isMain(k.kind));
  const moreTicked = more.filter((k) => props.choices.find((x) => x.type === k.kind)?.enabled).length;
  // the fold opens when something other than the defaults (and the pipeline's own notebooks) is ticked, e.g. by a next step.
  // U1: not for the suggested set itself, so its ticks under the fold are counted on the summary, not all shown
  const pipeOn = !!props.choices.find((x) => x.type === "pipeline")?.enabled;
  const suggested = isSuggestedSet(props.choices.filter((c) => c.enabled).map((c) => c.type));
  // AG2: which outputs under the fold are ticked on their own (not as the pipeline's notebooks), as one key
  const extraTicked = more.filter((k) => props.choices.find((x) => x.type === k.kind)?.enabled
    && !(pipeOn && (PIPELINE_PARTS as readonly string[]).includes(k.kind))).map((k) => k.kind);
  const openMore = !suggested && extraTicked.length > 0;
  // AG2 (seen live in the Change drawer): the fold followed `openMore` on every render, so unticking the data agent (the
  // set no longer the suggested one) opened it with six more cards, and ticking it again closed it, which made the drawer
  // jump. Now the fold is the person's: it opens as before when the view opens, and afterwards only when an output under
  // it is ticked from outside (a next step); a tick or untick here never opens or closes it.
  const [moreOpen, setMoreOpen] = React.useState(openMore);
  const extraKey = extraTicked.join(",");
  const lastExtra = React.useRef(extraTicked);
  React.useEffect(() => {
    const before = lastExtra.current;
    lastExtra.current = extraTicked;
    if (openMore && extraTicked.some((k) => !before.includes(k))) setMoreOpen(true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [extraKey]);
  const card = (k: KindInfo) => {
          const c = props.choices.find((x) => x.type === k.kind);
          if (!c) return null;
          const act = nameAction(k.kind, c.name, props.created);
          const valid = validName(c.name);
          return (
            <section key={k.kind} className="krusgraph-output" aria-label={k.label}>
              <Checkbox checked={c.enabled} label={<ItemTitle kind={k.kind}>{k.label}</ItemTitle>}
                onChange={(_, d) => set(k.kind, { enabled: !!d.checked })} />
              <Caption1 as="p">{k.what}</Caption1>
              {k.kind === "rayfin_app" && (
                <Body1 className="krusgraph-app-before" data-say="builder"><strong>Builder:</strong> {APP_BEFORE_CREATE}</Body1>
              )}
              {c.enabled && (
                <>
                  {/* ED1: the name comes from the rule (<source>_<suffix>) and is shown; Change makes it a text box */}
                  {changing ? (
                    <Field label={nameLabel(k.label)} validationState={valid ? "none" : "error"}
                      validationMessage={valid ? undefined : "Letters, digits and underscores only"}>
                      <Input value={c.name} onChange={(_, d) => set(k.kind, { name: d.value })} />
                    </Field>
                  ) : (
                    <Caption1 as="p" data-ed1="name">Name: {c.name}{valid ? "" : " (letters, digits and underscores only: change it under Change)"}</Caption1>
                  )}
                  {act.action === "update" && <Badge appearance="tint" color="brand">Update: {act.reason}</Badge>}
                  {act.action === "new_name" && (
                    <div>
                      <Caption1>{act.reason} </Caption1>
                      <Button size="small" onClick={() => set(k.kind, { name: act.suggestion })}>
                        Use {act.suggestion}
                      </Button>
                    </div>
                  )}
                  {/* ED1: what it is built on, as a visible default (the report on the model above) */}
                  {(() => {
                    const b = builtOn(k.kind, props.choices, props.created, props.source?.displayName, props.flow);
                    return b ? <Caption1 as="p" data-ed1="built-on" className={b.missing ? "kg-missing" : undefined}>{b.text}</Caption1> : null;
                  })()}
                  {!changing && defaultsLine(k.kind, c) && <Caption1 as="p" data-ed1="defaults">{defaultsLine(k.kind, c)}</Caption1>}
                  {changing && k.kind === "report" && (
                    <div className="krusgraph-choices">
                      {props.onPickModel && <Button size="small" onClick={props.onPickModel}>Choose a semantic model in this workspace</Button>}
                      {c.model && <Button size="small" onClick={() => set(k.kind, { model: "" })}>Use the semantic model above</Button>}
                    </div>
                  )}
                  {changing && k.kind === "pipeline" && (
                    <PipelineChoices jobs={jobsOf(c)} blocked={props.jobsBlocked} onChange={(j) => set(k.kind, { jobs: j })} />
                  )}
                  {changing && k.kind === "data_agent" && <AgentChoices agent={agentOf(c)} onChange={(a) => set(k.kind, { agent: a })} />}
                  {changing && <PermissionsNote needs={k.needs} />}
                </>
              )}
            </section>
          );
  };
  return (
    <div className="krusgraph-view">
      {!props.inDrawer && <Title3>Choose what to build</Title3>}
      <Body1>
        {props.inDrawer
          ? "Tick what Create makes. Dry run again shows each; nothing is created until you choose Create."
          : "The pipeline, a semantic model and a data agent, as in Claude. Dry run shows each; nothing is created until you choose Create."}
      </Body1>
      {props.source && props.onBuildIn && (
        <BuildInChoice source={props.source} itemWorkspaceId={props.itemWorkspaceId} onBuildIn={props.onBuildIn}
          onChooseTarget={props.onChooseTarget} open={changing} named={props.product.name.trim() || undefined} />
      )}
      {/* ED1: one Change for every default on this step: where it is built, the names, the report's model, the
          pipeline's runs, the agent's layer and publishing, the permissions */}
      <div>
        <Button appearance="transparent" aria-expanded={changing} onClick={() => setChanging(!changing)}>
          {props.inDrawer ? (changing ? "Hide names and settings" : "Show names and settings") : changing ? "Done changing" : "Change"}
        </Button>
      </div>
      {props.stored && <ProductView product={props.stored} onOpen={props.onOpen} title="Data product built so far" />}
      <NoFactNote noFact={props.noFact} place="choose" />
      {props.noSuggestion && (
        <MessageBar intent="warning" layout="multiline" aria-label="No data product suggestion" data-gold2="no-suggestion">
          <MessageBarBody>{props.noSuggestion}</MessageBarBody>
        </MessageBar>
      )}
      <div className="krusgraph-outputs">
        {main.map(card)}
      </div>
      {/* SM3: the other six outputs, the data product and the suggested products under one fold */}
      <details className="kg-more-outputs" open={moreOpen}
        onToggle={(e) => { const open = (e.currentTarget as HTMLDetailsElement).open; if (open !== moreOpen) setMoreOpen(open); }}>
        <summary>More outputs{moreTicked ? ` (${moreTicked} ticked)` : ""}</summary>
      <div className="krusgraph-outputs">
        {more.map(card)}
      </div>
      <section className="krusgraph-output" aria-label="Data product">
        <Checkbox checked={props.product.on} label="Bundle them as one data product"
          onChange={(_, d) => props.onProduct({ ...props.product, on: !!d.checked })} />
        <Caption1>
          A name over what this build makes, kept as a record in this item: it creates nothing extra in Fabric (no item,
          view or domain). Fabric domains need a Fabric administrator. <span data-ed2="owner">{ownerLine(props.owner)}</span>
        </Caption1>
        {props.product.on && (
          <Field label="Name of the data product" validationState={productOk ? "none" : "error"}
            validationMessage={productOk ? undefined : "Letters, digits, spaces, '.', '_' or '-', at most 80"}>
            <Input value={props.product.name} onChange={(_, d) => props.onProduct({ ...props.product, name: d.value })} />
          </Field>
        )}
      </section>
      {props.extra}
      </details>
      {problems.map((p) => (
        <MessageBar key={p} intent="warning">
          <MessageBarBody>{p}</MessageBarBody>
        </MessageBar>
      ))}
      <div className={props.inDrawer ? "kg-drawer-primary" : undefined}>
        <Button appearance="primary" disabled={problems.length > 0 || !productOk} onClick={props.onPreview}>
          {props.inDrawer ? "Dry run again" : "Dry run"}
        </Button>
      </div>
      {!props.inDrawer && <AboutNotices />}
    </div>
  );
}

/** U1 (docs/WORKLOAD-UX-DESIGN.md 4.4): Change on the dry run opens what was the page "Choose what to build" in a drawer
 * at the end, full width on a narrow canvas. Escape or Close closes it (and Fluent gives the focus back to Change);
 * Dry run again inside it closes it with the new dry run. */
export function ChangeDrawer(props: { open: boolean; onClose: () => void; children: React.ReactNode }) {
  const narrow = useNarrow(640);
  return (
    <OverlayDrawer open={props.open} position="end" size={narrow ? "full" : "medium"} className="kg-change-drawer"
      onOpenChange={(_, d) => { if (!d.open) props.onClose(); }}>
      <DrawerHeader>
        <DrawerHeaderTitle action={<Button appearance="subtle" aria-label="Close" icon={<Dismiss24Regular />} onClick={props.onClose} />}>
          Choose what to build
        </DrawerHeaderTitle>
      </DrawerHeader>
      <DrawerBody>{props.children}</DrawerBody>
      <DrawerFooter>
        <AboutNotices />
      </DrawerFooter>
    </OverlayDrawer>
  );
}

/** Whether the window is at most `px` wide (the editor's own frame inside Fabric), followed as it changes. */
function useNarrow(px: number): boolean {
  const query = `(max-width: ${px}px)`;
  const read = () => typeof window !== "undefined" && typeof window.matchMedia === "function" && window.matchMedia(query).matches;
  const [narrow, setNarrow] = React.useState(read);
  React.useEffect(() => {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") return undefined;
    const m = window.matchMedia(query);
    const on = () => setNarrow(m.matches);
    m.addEventListener?.("change", on);
    return () => m.removeEventListener?.("change", on);
  }, [query]);
  return narrow;
}

// ------------------------------------------------------------------ the cards, the product -------------------------

function Problem({ card, shared }: { card: BuildCard; shared?: SharedError[] }) {
  const p = cardProblem(card);
  if (!p || featureOff(card)) return null;                  // n181: the App's admin card says it in full
  const same = shared ? sameErrorLine(card, shared) : undefined;   // ED2: the same error is said once, above the cards
  if (same) return <Body1 data-ed2="same-error">{same}</Body1>;
  if (isWaiting(card)) return <Body1 data-ed2="waiting">{p.error}</Body1>;   // ED2: "Waiting for silver", one line, not red
  const warn = !card.refusal && !card.answer?.error;
  return (
    <MessageBar intent={warn ? "warning" : "error"} layout="multiline">
      <MessageBarBody>
        {warn ? "Create would stop here: " : ""}
        {p.error}
        {p.hint ? ` ${p.hint}` : ""}
        <Reference id={p.reference} />
        {p.steps && p.steps.length > 0 && (
          <ol className="krusgraph-steps" aria-label="Steps in Entra">
            {p.steps.map((s) => (
              <li key={s}>{s}</li>
            ))}
          </ol>
        )}
      </MessageBarBody>
    </MessageBar>
  );
}

/** n180: what the person can do with a card built from another plan: Update (a dry run first) or a new name; and on
 * the Update's dry run, the update itself. */
export interface CardActions {
  onUpdate?: (card: BuildCard) => void;
  /** n197: send this card's step again (a red card, no answer, or held back by a failed run) */
  onRetry?: (card: BuildCard) => void;
  onNewName?: (card: BuildCard) => void;
  busy?: boolean;
  /** n181: the App's ticks as stored in outputs.json, and how to change them */
  appChoices?: AppChoices;
  onAppChoices?: (choices: AppChoices) => void;
  /** n209: the App's last package as outputs.json keeps it (appWords.readAppRecord), for an App already built */
  appRecord?: AppPackageRecord;
  /** ED2: errors several cards share, said once above them */
  shared?: SharedError[];
  /** BL58: the semantic model's ticked roles as stored in outputs.json, how to change them, and the dry run again */
  roles?: string[];
  onRoles?: (roles: string[]) => void;
  onDryRunAgain?: () => void;
  /** W2: the data agent's Select tables now (bounded by its tries) and the semantic model's Refresh now, after the run */
  onSelectTables?: (card: BuildCard) => void;
  selectTries?: number;
  onRefreshModel?: (card: BuildCard) => void;
  run?: PipelineRun;
}

/** n181: the App (Rayfin, preview): the preflight, the ticks, the pages, the read-only connector, the package. */
export function AppPanel(props: { card: BuildCard; saved?: AppChoices; onAppChoices?: (c: AppChoices) => void; record?: AppPackageRecord }) {
  const c = props.card;
  if (builtWithoutPackage(c)) return <BuiltAppPanel saved={props.saved} record={props.record} />;   // n209
  const off = featureOff(c);
  if (off) {
    return (
      <MessageBar intent="warning" layout="multiline" aria-label="Fabric App items are off">
        <MessageBarBody>
          {off.error} Setting: “{off.setting}”{off.where ? `, ${off.where}` : ""}.
          <ol className="krusgraph-steps" aria-label="Steps for a Fabric administrator">
            {off.steps.map((s) => (
              <li key={s}>{s}</li>
            ))}
          </ol>
        </MessageBarBody>
      </MessageBar>
    );
  }
  const a = c.answer as Record<string, any> | undefined;
  if (!a || a.error) return null;
  const opts = optionsOf(c);
  const now = ticked(c, props.saved);
  const changed = !!props.saved && JSON.stringify(props.saved) !== JSON.stringify(ticked(c));
  const api = a.api as AppApi | undefined;
  const href = packageHref(a.package);
  return (
    <div aria-label="App (Rayfin, preview)">
      <Badge appearance="tint" color="warning">Preview</Badge> <Caption1>{PREVIEW_NOTE}</Caption1>
      <Body1>{preflightWords(a.preflight as AppPreflight)}</Body1>
      {opts && GROUPS.filter((g) => opts[g.key]).map((g) => (
        <fieldset key={g.key} className="krusgraph-output">
          <legend>{g.title}</legend>
          {(opts[g.key] ?? []).map((o) => (
            <Checkbox key={o.id} label={`${o.label} (${o.why})`} checked={(now[g.key] ?? []).includes(o.id)} disabled={!props.onAppChoices}
              onChange={(_, d) => props.onAppChoices?.(toggle(now, g.key, o.id, !!d.checked))} />
          ))}
        </fieldset>
      ))}
      {opts && chartTypes(opts, now).length > 0 && (
        <fieldset className="krusgraph-output">
          <legend>Chart type</legend>
          {chartTypes(opts, now).map((ch) => (
            <Field key={ch.id} label={ch.label}>
              <RadioGroup layout="horizontal" value={ch.type} disabled={!props.onAppChoices}
                onChange={(_, d) => props.onAppChoices?.(setChartType(now, ch.id, d.value as "bar" | "line" | "table"))}>
                {ch.types.map((t) => <Radio key={t} value={t} label={CHART_TYPE_WORDS[t]} />)}
              </RadioGroup>
            </Field>
          ))}
        </fieldset>
      )}
      {opts && pagesInOrder(opts, now).length > 1 && (
        <fieldset className="krusgraph-output">
          <legend>Order of the pages</legend>
          <ol className="krusgraph-steps" aria-label="Pages, in order">
            {pagesInOrder(opts, now).map((pg, i, all) => (
              <li key={pg.id}>
                <Body1>{pg.label} </Body1>
                <Button size="small" appearance="subtle" aria-label={`Move ${pg.label} up`} disabled={!props.onAppChoices || i === 0}
                  onClick={() => props.onAppChoices?.(movePage(opts, now, pg.id, -1))}>Up</Button>
                <Button size="small" appearance="subtle" aria-label={`Move ${pg.label} down`} disabled={!props.onAppChoices || i === all.length - 1}
                  onClick={() => props.onAppChoices?.(movePage(opts, now, pg.id, 1))}>Down</Button>
              </li>
            ))}
          </ol>
        </fieldset>
      )}
      {opts?.accents && (
        <fieldset className="krusgraph-output">
          <legend>Colour accent</legend>
          <RadioGroup layout="horizontal" value={now.accent ?? "blue"} disabled={!props.onAppChoices} aria-label="Colour accent"
            onChange={(_, d) => props.onAppChoices?.(setAccent(now, d.value))}>
            {opts.accents.map((x) => (
              <Radio key={x.id} value={x.id} label={<span><span aria-hidden className="krusgraph-swatch" style={{ background: x.light }} /> {x.label}</span>} />
            ))}
          </RadioGroup>
        </fieldset>
      )}
      {tickWarning(c, props.saved) && <MessageBar intent="warning"><MessageBarBody>{tickWarning(c, props.saved)}</MessageBarBody></MessageBar>}
      {changed && <Caption1>Your choices are saved in this item; choose Preview again to see the pages with them.</Caption1>}
      <Subtitle2>Pages</Subtitle2>
      <ul className="krusgraph-list">
        {(a.pages ?? []).map((p: { id: string; title: string; shows: string[] }) => (
          <li key={p.id}><Body1>{p.title}: {p.shows.join(", ")}</Body1></li>
        ))}
      </ul>
      {a.design && (
        <>
          <Subtitle2>Look and layout</Subtitle2>
          <ul className="krusgraph-list" aria-label="Look and layout">
            {designLines(a.design as AppDesign).map((l) => (
              <li key={l}><Body1>{l}</Body1></li>
            ))}
          </ul>
        </>
      )}
      <Subtitle2>Connector and its GraphQL API</Subtitle2>
      <ul className="krusgraph-list">
        {apiLines(api).map((l) => (
          <li key={l}><Body1>{l}</Body1></li>
        ))}
      </ul>
      <Caption1>{a.why_not_published}</Caption1>
      <Subtitle2>{APP_STEPS_TITLE}</Subtitle2>
      {href && (
        <div className="krusgraph-actions">
          <FileActions file={{ filename: a.package.filename, mime: "application/zip", base64: a.package.zip_base64 }}
            label={`Download the package (${a.package.filename})`} copy={false} />
        </div>
      )}
      {a.one_command ? (
        <>
          <OneCommand oc={a.one_command} />
          <details>
            <summary>The same, one command at a time</summary>
            <ol className="krusgraph-steps" aria-label="Commands">
              {(a.commands ?? []).map((x: { step: string; command: string }) => (
                <li key={x.command}><Body1>{x.step}: </Body1><code>{x.command}</code></li>
              ))}
            </ol>
          </details>
        </>
      ) : (
        <ol className="krusgraph-steps" aria-label="Commands">
          {(a.commands ?? []).map((x: { step: string; command: string }) => (
            <li key={x.command}><Body1>{x.step}: </Body1><code>{x.command}</code></li>
          ))}
        </ol>
      )}
      {editHref(a.edit_yourself) && (
        <div className="krusgraph-actions" aria-label={EDIT_TITLE}>
          <FileActions file={{ filename: a.edit_yourself.file ?? "EDIT-WITH-AI.md", mime: "text/markdown", text: a.edit_yourself.markdown }}
            label={EDIT_TITLE} copyLabel="Copy the text" appearance="subtle" />
          <Caption1> {EDIT_NOTE}</Caption1>
        </div>
      )}
    </div>
  );
}

/** n209 (the founder's test of 10 November 2026): an App already built, reopened. The engine skips it (nothing written,
 * no package made again), so its card has no options: the choices it was built with, its pages, the package and the one
 * command come from outputs.json, read-only. Never "Tick at least one ..." for it. */
export function BuiltAppPanel(props: { saved?: AppChoices; record?: AppPackageRecord }) {
  const r = props.record;
  const chosen = builtChoices(props.saved, r);
  const href = packageHref(r?.package);
  if (!chosen) {
    return <Caption1>{BUILT_APP_UNKNOWN}</Caption1>;
  }
  return (
    <div aria-label="App (Rayfin, preview), built">
      <Badge appearance="tint" color="warning">Preview</Badge> <Caption1>{PREVIEW_NOTE}</Caption1>
      <Subtitle2>Built with these choices</Subtitle2>
      <ul className="krusgraph-list" aria-label="Choices">
        {choiceLines(chosen, r?.labels).map((l) => (
          <li key={l}><Body1>{l}</Body1></li>
        ))}
      </ul>
      {(r?.pages ?? []).length > 0 && (
        <>
          <Subtitle2>Pages</Subtitle2>
          <ul className="krusgraph-list">
            {(r?.pages ?? []).map((p) => (
              <li key={p.id}><Body1>{p.title}: {p.shows.join(", ")}</Body1></li>
            ))}
          </ul>
        </>
      )}
      {(href || r?.one_command) && <Subtitle2>{APP_STEPS_TITLE}</Subtitle2>}
      {href && r?.package && (
        <div className="krusgraph-actions">
          <FileActions file={{ filename: r.package.filename, mime: "application/zip", base64: r.package.zip_base64 }}
            label={`Download the package (${r.package.filename})`} copy={false} />
        </div>
      )}
      {r?.one_command && <OneCommand oc={r.one_command} />}
      <Caption1>{BUILT_APP_NOTE}</Caption1>
    </div>
  );
}

/** n197 (the founder's item 4): the App is published with one command in Azure Cloud Shell, copied with one button.
 * Microsoft documents no API for an App's pages or connector, so Krusgraph runs none; the command runs the package's
 * script (create, sign in, connector, unzip, publish), and holds no secret. */
export function OneCommand(props: { oc: { command: string; steps: string[]; why?: string } }) {
  const [copied, setCopied] = useState(false);
  const copy = async (): Promise<void> => {
    try {
      await navigator.clipboard.writeText(props.oc.command);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  };
  return (
    <section aria-label="Publish the App with one command">
      <ol className="krusgraph-steps">
        {props.oc.steps.map((x) => (
          <li key={x}><Body1>{x}</Body1></li>
        ))}
      </ol>
      <code className="krusgraph-one-command">{props.oc.command}</code>
      <div className="krusgraph-actions">
        <Button appearance="primary" onClick={(): void => void copy()}>{copied ? "Copied" : "Copy the command"}</Button>
      </div>
      {props.oc.why && <Caption1>{props.oc.why}</Caption1>}
    </section>
  );
}

/** n184 (addition 2): the mark on a card's title once Create answered for it: green created, amber created with a step
 * still to do (or waiting for a choice), red failed. The word is in the label for screen readers and in the tooltip. */
export function StateMark(props: { state?: CardState }) {
  if (!props.state || STATE_MARK[props.state].tone === "neutral") return null;
  const m = STATE_MARK[props.state];
  const Icon = m.tone === "success" ? CheckmarkCircle20Filled : m.tone === "danger" ? ErrorCircle20Filled : Warning20Filled;
  return (
    <span className={`krusgraph-mark krusgraph-mark-${m.tone}`} role="img" aria-label={m.label} title={m.label} data-state={props.state}>
      <Icon aria-hidden />
    </span>
  );
}

/** n184 (addition 2): the finish of a Create: the banner (with Onto and Builder celebrating, when the mascots are on and
 * every output is done), Next, and how to keep it up to date. From the live run, or from outputs.json when reopened. */
export function FinishView(props: { last: LastCreate; mascotsOn: boolean; timeZone?: string }) {
  const b = banner(props.last, props.timeZone);
  const next = nextSteps(props.last);
  const intent = b.tone === "success" ? "success" : b.tone === "danger" ? "error" : "warning";
  return (
    <section className={`krusgraph-finish krusgraph-finish-${b.tone}`} aria-label="Create is done" data-tone={b.tone}>
      <style>{FINISH_CSS}</style>
      {props.mascotsOn ? (
        <ul className={`krusgraph-mascots${b.glad ? " krusgraph-cheer" : ""}`}>
          <style>{MASCOT_CSS}</style>
          <MascotSays kind="onto" text={b.title} pose={b.glad ? "celebrate" : "notice"} glad={b.glad} />
          <MascotSays kind="builder" text={b.when} pose={b.glad ? "celebrate" : "point"} glad={b.glad} />
        </ul>
      ) : null}
      <MessageBar intent={intent} layout="multiline" className="krusgraph-banner">
        <MessageBarBody>
          <strong>{b.title}</strong> {b.when}
          {b.folder && <span className="krusgraph-banner-folder" data-ux1="folder"> {b.folder}</span>}
          {b.reasons.length > 0 && (
            <ul className="krusgraph-list" aria-label="What needs you">
              {b.reasons.map((r) => (
                <li key={r}>{r}</li>
              ))}
            </ul>
          )}
        </MessageBarBody>
      </MessageBar>
      {next.length > 0 && (
        <>
          <Subtitle2>Next</Subtitle2>
          <ol className="krusgraph-steps" aria-label="Next">
            {next.map((n) => (
              <li key={n}><Body1>{n}</Body1></li>
            ))}
          </ol>
        </>
      )}
      <Subtitle2>Keep it up to date</Subtitle2>
      <ul className="krusgraph-list" aria-label="Keep it up to date">
        {keepUpToDate(props.last).map((n) => (
          <li key={n}><Body1>{n}</Body1></li>
        ))}
      </ul>
    </section>
  );
}

/** n184: an output's title with the Fabric icon of the item type it creates at its left (fabricIcons.ts). */
export function ItemTitle(props: { kind?: string; children: React.ReactNode; label?: string }) {
  const icon = itemIcon(props.kind);
  // W13: the label's own words, when it is text, decide whether the icon's alt would repeat them (altBeside)
  const label = props.label ?? (typeof props.children === "string" ? props.children : undefined);
  return (
    <span className="krusgraph-item-title">
      {icon && <img className="krusgraph-item-icon" src={icon.src} alt={altBeside(icon.alt, label)} width={ICON_SIZE} height={ICON_SIZE} />}
      {props.children}
    </span>
  );
}

/** n184: the notices for Microsoft's icons and trademarks, under Choose what to build. */
export function AboutNotices() {
  return (
    <details className="krusgraph-notices">
      <summary>About and notices</summary>
      {NOTICES.map((n) => (
        <Caption1 key={n} as="p">{n}</Caption1>
      ))}
    </details>
  );
}

/** U1: an output's summary card on the dry run: the item type's icon, the label, the name, the state in a word, one
 * sentence, the problem (when there is one) and the security roles to tick; the full card behind Show details, open by
 * itself when the card needs you (outputSummary.needsYou). */
export function OutputCard(props: { card: BuildCard; onOpen?: (item: OpenLink["item"]) => void; fold?: boolean } & CardActions) {
  const c = props.card;
  const facts = cardFacts(c);
  const links = openLinks(c.created?.length ? c.created : c.existing_items ?? []);
  const choose = needsChoice(c);
  const confirm = c.dry_run && !!c.confirm_update && !c.refusal && !c.answer?.error;
  const refresh = refreshWords(c);
  const refused = !!(c.refusal || c.answer?.error) && !isWaiting(c);
  const retry = retryState(c);                                  // ED2: Try again only where a retry can work
  const modelDiff = diffShown(c.answer);
  const factList = facts.length > 0 && (
    <ul className="krusgraph-list">
      {facts.map((f) => (
        <li key={f}>
          <Body1>{f}</Body1>
        </li>
      ))}
    </ul>
  );
  const problem = <Problem card={c} shared={props.shared} />;
  const roles = c.output === "semantic_model" && (
    <RolesPanel card={c} saved={props.roles} onRoles={c.dry_run ? props.onRoles : undefined} onDryRunAgain={props.onDryRunAgain} busy={props.busy} />
  );
  const middle = (
    <>
      {c.reads && <Body1 data-ed2="reads">{c.reads}</Body1>}
      {c.folder_note && <Body1 data-folder1="note">{c.folder_note}</Body1>}
      {/* SD1: a model's dry run says what it would add, change and remove in the model of that name in Fabric */}
      {c.output === "semantic_model" && c.dry_run && modelDiff && <ModelDiffList diff={modelDiff} name={c.name} />}
      {isApp(c) && <AppPanel card={c} saved={props.appChoices} onAppChoices={props.onAppChoices} record={props.appRecord} />}
      {c.output === "gold_views" && <NoFactNote noFact={c.answer?.error ? undefined : c.answer?.no_fact} place="gold" />}
      {c.output === "pipeline" && <JobsPanel card={c} />}
      {/* W3: Onto cheers once per Create when the run this Create started succeeded */}
      {c.output === "pipeline" && <CheerLine milestone="pipeline_succeeded" place="pipeline" text={pipelineCheer(c)} />}
      {c.output === "data_agent" && <AgentPanel card={c} />}
      {!c.dry_run && (c.output === "data_agent" || c.output === "semantic_model") && (
        <AfterRunActions card={c} run={props.run} selectTries={props.selectTries} onSelectTables={props.onSelectTables}
          onRefreshModel={props.onRefreshModel} busy={props.busy} />
      )}
      {/* W3: Thinker's line without tables; once ready, Onto's cheer, Builder's advice and Make it available in Copilot */}
      {c.output === "data_agent" && <AgentGuide card={c} selectTries={props.selectTries} run={props.run} />}
    </>
  );
  const rest = (
    <>
      {refresh && (
        <MessageBar intent={c.refresh?.status === "refreshed" ? "success" : c.refresh?.status === "planned" || c.refresh?.status === "refreshing" ? "info" : "warning"} layout="multiline">
          <MessageBarBody>
            {refresh}
            {c.refresh?.entra_steps && c.refresh.entra_steps.length > 0 && (
              <ol className="krusgraph-steps" aria-label="Steps in Entra">
                {c.refresh.entra_steps.map((s) => (
                  <li key={s}>{s}</li>
                ))}
              </ol>
            )}
          </MessageBarBody>
        </MessageBar>
      )}
      {links.length > 0 && (
        <div className="krusgraph-actions">
          {links.map((l) => (
            <React.Fragment key={l.item.id}>
              {/* ED3: a new tab (U2: secondary, the screen has one primary); Run now beside a notebook or pipeline this Create made */}
              <Button appearance="secondary" icon={<Open24Regular />} onClick={() => props.onOpen?.(l.item)}>
                Open in Fabric: {l.label}
              </Button>
              <RunNow item={l.item} />
            </React.Fragment>
          ))}
        </div>
      )}
      {c.output !== "rayfin_app" && portalSteps(c).length > 0 && (
        <>
          <Caption1>{stepsTitle(c.output)}</Caption1>
          <ul className="krusgraph-list">
            {portalSteps(c).map((s) => (
              <li key={s}>
                <Body1>{s}</Body1>
              </li>
            ))}
          </ul>
        </>
      )}
      {c.status === "running" && <Spinner size="tiny" label={progressLabel(c)} />}
      {c.status === "running" && c.progress?.state === "waiting_capacity" && (
        <MessageBar intent="warning" layout="multiline" aria-label="Waiting for capacity">
          <MessageBarBody>
            {c.progress.words ?? "Waiting for capacity: Fabric is throttling the capacity; the step is tried again by itself."}{" "}
            {c.progress.capacity_app && <Link href={c.progress.capacity_app} target="_blank">The Capacity Metrics app</Link>}
          </MessageBarBody>
        </MessageBar>
      )}
      {c.status === "running" && c.progress?.state === "pending_fabric" && (
        <MessageBar intent="info" layout="multiline" aria-label="Still running in Fabric">
          <MessageBarBody>{c.progress.words ?? "Still running in Fabric; Krusgraph follows it."}</MessageBarBody>
        </MessageBar>
      )}
      {c.after_run_words && c.after_run === "waiting" && <Body1>{c.after_run_words}</Body1>}
      {c.already_built && <Body1>{c.dry_run ? "Already built from this plan; Create will skip it." :
        (c.answer?.note as string | undefined) ?? "Already in the workspace, built from this plan by an earlier Create; nothing was written again."}</Body1>}
      {!c.dry_run && props.onRetry && retry.can && (
        <div className="krusgraph-actions">
          <Button appearance="secondary" disabled={props.busy} onClick={() => props.onRetry?.(c)}>
            Try again
          </Button>
        </div>
      )}
      {!c.dry_run && !retry.can && retry.why && !isWaiting(c) && <Caption1 data-ed2="no-retry">{retry.why}</Caption1>}
      {choose && (
        <>
          <Body1>
            Nothing was written for it.{" "}
            {c.choices?.includes("update")
              ? "Update rebuilds it from this plan in place (you see a dry run first), or choose a new name to keep it as it is."
              : "A report is never updated in place: choose a new name to build one from this plan; this one stays as it is."}
          </Body1>
          <div className="krusgraph-actions">
            {c.choices?.includes("update") && props.onUpdate && (
              <Button appearance="secondary" disabled={props.busy} onClick={() => props.onUpdate?.(c)}>
                Update
              </Button>
            )}
            {props.onNewName && (
              <Button disabled={props.busy} onClick={() => props.onNewName?.(c)}>
                Choose a new name
              </Button>
            )}
          </div>
        </>
      )}
      {confirm && (
        <>
          <Body1>
            This is the dry run of the update{c.built_from ? ` of an item ${c.built_from.words}` : ""}: nothing was written yet.
          </Body1>
          {props.onUpdate && (
            <div className="krusgraph-actions">
              <Button appearance="secondary" disabled={props.busy} onClick={() => props.onUpdate?.(c)}>
                Update in Fabric
              </Button>
              {props.onNewName && (
                <Button disabled={props.busy} onClick={() => props.onNewName?.(c)}>
                  Choose a new name instead
                </Button>
              )}
            </div>
          )}
        </>
      )}
      <PermissionsNote
        needs={c.permissions.needs}
        extra={c.output === "semantic_model" ? "Create refreshes the model once (Dataset.ReadWrite.All); nothing else is run or scheduled." : c.output === "pipeline" && (c.jobs?.run_once || c.jobs?.schedule) ? `Run once and Schedule use ${c.jobs.permission.scope} (or ${c.jobs.permission.or}).` : c.output === "data_agent" && c.agent?.publish ? "Publishing uses the same permission as creating the agent." : "No run or schedule permission is used."}
      />
    </>
  );
  if (props.fold) {
    const state = DRY_RUN_WORDS[dryRunState(c)];
    const label = kindInfo(c.output)?.label ?? c.label;
    return (
      <section className={`krusgraph-output kg-summary-card${refused ? " refused" : ""}`} aria-label={`${label} ${c.name}`} data-output={c.output}>
        <div className="kg-summary-head">
          <ItemTitle kind={c.output} label={label}><Subtitle2>{label}</Subtitle2></ItemTitle>
          <Badge appearance="tint" color={state.color} data-u1="state">{state.word}</Badge>
        </div>
        <Caption1 as="p" data-u1="name">{c.name}</Caption1>
        <Body1 as="p" data-u1="sentence">{outputSentence(c)}</Body1>
        {problem}
        {roles}
        <details className="kg-card-details" open={needsYou(c) || undefined}>
          <summary>Show details</summary>
          {factList}
          {middle}
          {rest}
        </details>
      </section>
    );
  }
  return (
    <section className={`krusgraph-output${refused ? " refused" : ""}`} aria-label={cardTitle(c)} data-output={c.output}>
      <ItemTitle kind={c.output} label={cardTitle(c)}><Subtitle2>{cardTitle(c)}</Subtitle2><StateMark state={cardState(c)} /></ItemTitle>
      {factList}
      {problem}
      {middle}
      {roles}
      {rest}
    </section>
  );
}

/** n209: a dry run's data product item in the words its card uses: skipped and "Create will ask" are not "would be updated". */
export function productWould(x: { would?: string; decision?: string }): string {
  if (x.decision === "skip") return "already built from this plan, will be skipped";
  if (x.decision === "choose") return "built from another plan: Create will ask";
  return x.would === "update" ? "would be updated" : "would be created";
}

export function ProductView(props: {
  product: ProductDefinition | DataProduct;
  onOpen?: (item: OpenLink["item"]) => void;
  title?: string;
  /** ED2: the cards of this build, for each item's status; earlier builds come under one collapsed line */
  cards?: BuildCard[];
  /** ED2: Clean up earlier builds: the delete dry run of exactly these items (nothing is deleted without a confirm) */
  onCleanUp?: (ids: string[]) => void;
  busy?: boolean;
}) {
  const p = props.product;
  const items = p.items as (CreatedItem & { would?: string; output?: string; decision?: string; earlier?: boolean })[];
  const { now, earlier } = splitBuilds(items);
  const status = (x: (typeof items)[number]) => {
    if (x.would) return productWould(x);
    const c = props.cards?.find((k) => k.output === x.output);
    return c ? itemStatus(c) : "built";
  };
  const line = (x: (typeof items)[number]) => (
    <li key={x.id || `${x.output}:${x.name}`}>
      <Body1>
        <TypeName type={x.type || KIND_TYPE[x.output ?? ""]} text={itemTypeLabel(x.type, x.output)} /> {x.name}: {status(x)}
        {x.id && props.onOpen && (
          <>
            {" "}
            <Link as="button" onClick={() => props.onOpen?.(openLinks([x])[0].item)}>Open</Link>
          </>
        )}
      </Body1>
    </li>
  );
  const ids = earlier.map((x) => x.id).filter(Boolean) as string[];
  const plan = planLine(p.plan);
  return (
    <section className="krusgraph-product" aria-label={`Data product ${p.name}`}>
      <Caption1>{props.title ?? "Data product"}</Caption1>
      <Subtitle2>{p.name}</Subtitle2>
      <Body1>{ownerLine(p.owner)}{plan ? ` ${plan}` : ""}</Body1>
      <ul className="krusgraph-list" data-ed2="this-build">{now.map(line)}</ul>
      {earlier.length > 0 && (
        <details data-ed2="earlier">
          <summary>{earlierLabel(earlier.length)}</summary>
          <ul className="krusgraph-list">{earlier.map((x) => (
            <li key={x.id || `${x.output}:${x.name}`}><Body1><TypeName type={x.type || KIND_TYPE[x.output ?? ""]} text={itemTypeLabel(x.type, x.output)} /> {x.name}</Body1></li>
          ))}</ul>
          {props.onCleanUp && ids.length > 0 && (
            <div className="krusgraph-actions">
              <Button size="small" disabled={props.busy} onClick={() => props.onCleanUp?.(ids)}>Clean up earlier builds: see what would be deleted</Button>
            </div>
          )}
        </details>
      )}
      {p.domains.length > 0 && (
        <Caption1>
          {PRODUCTS_LINE}{p.domains.map((d) => `${d.name} (${d.tables.join(", ")})`).join("; ")}.
        </Caption1>
      )}
    </section>
  );
}

/** ED2: one name for the grouping everywhere (domains.data_products): the suggestions, the dry run and the result. */
export const PRODUCTS_LINE = "Data products Krusgraph proposes: ";

// ------------------------------------------------------------------ 4. preview (dry run) ----------------------------

export function PreviewView(props: {
  answer: ManyAnswer;
  /** UX1: Next: Create, which moves to the Create step and writes nothing (the Create step asks before it writes) */
  onNext: () => void;
  mascotsOn: boolean;
  appChoices?: AppChoices;
  onAppChoices?: (choices: AppChoices) => void;
  /** n209: the App's last package (outputs.json) */
  appRecord?: AppPackageRecord;
  /** n222: a Create is starting or running (or the editor is busy): the button says so instead of doing nothing */
  creating?: boolean;
  /** ED2: one line when the item's saved review was older than the one this dry run used */
  stale?: string;
  /** ED2: the one button that fixes what keeps Create off */
  onFixBlocker?: (b: Blocker) => void;
  /** BL58: the semantic model's ticked roles, how to change them, and the dry run again with them */
  roles?: string[];
  onRoles?: (roles: string[]) => void;
  onDryRunAgain?: () => void;
  /** U1: Change on the summary card opens the drawer with the choices (the editor's "outputs" state) */
  onChange?: () => void;
  /** U1: the Change drawer, rendered over this dry run when it is open */
  drawer?: React.ReactNode;
  /** U1: the drawer is open; when it closes, the focus goes back to Change (docs/WORKLOAD-UX-DESIGN.md section 9) */
  changeOpen?: boolean;
  /** AM1 (U-26): what landed the tables and the after-mirroring steps, beside the summary card */
  beside?: React.ReactNode;
  /** U2: Back in the foot bar, to Decide */
  onBack?: () => void;
}) {
  const a = props.answer;
  const changeRef = React.useRef<HTMLButtonElement>(null);
  const wasOpen = React.useRef(!!props.changeOpen);
  React.useEffect(() => {
    if (wasOpen.current && !props.changeOpen) setTimeout(() => changeRef.current?.focus(), 0);
    wasOpen.current = !!props.changeOpen;
  }, [props.changeOpen]);
  const checkLine = dryRunCheckLine(a.row_check);
  const builder = previewLine(a);
  const checked = !!a.row_check?.checked;
  const failed = checked ? a.row_check.keys.failed + a.row_check.relationships.failed : 0;
  const blocker = createBlocker(a);                            // ED2: Create stays off while a known blocker remains
  const canCreate = a.outputs.length > 0 && !blocker;
  return (
    <div className="krusgraph-view">
      <Title3>Dry run</Title3>
      {props.mascotsOn ? (
        <ul className="krusgraph-mascots">
          <style>{MASCOT_CSS}</style>
          <MascotSays kind="thinker" text={checkLine} pose={!checked ? "think" : failed ? "notice" : "heart"} glad={checked && !failed} />
          <MascotSays kind="builder" text={builder} pose="point" />
        </ul>
      ) : (
        <>
          <Body1>{checkLine}</Body1>
          <Body1>{builder}</Body1>
        </>
      )}
      {/* U1 (docs/WORKLOAD-UX-DESIGN.md 4.4): one summary card: how many outputs, the data product, the suggested set or
          your choice and what is left out, where silver and gold go, and Change (the drawer with the choices) */}
      <Card className="kg-dry-summary" appearance="outline" aria-label="What Create would make">
        <Subtitle2 as="h2" data-u1="summary">{summaryTitle(a)}</Subtitle2>
        <Body1 as="p" data-u1="set">{summarySet(a)}</Body1>
        {a.lakehouse && <Body1 as="p" data-ed2="lakehouse">{a.lakehouse.words}</Body1>}
        {a.shared_customer && <SharedCustomerLine shared={a.shared_customer} />}
        {a.cross_links && <CrossLinksLine links={a.cross_links} />}
        {a.document_links && <DocumentLinksLine links={a.document_links} />}
        <NoFactNote noFact={noFactOf(a.outputs)} place="summary" />
        {props.onChange && (
          <div>
            <Button ref={changeRef} appearance="secondary" aria-haspopup="dialog" aria-expanded={!!props.changeOpen} disabled={!!props.creating} onClick={props.onChange} data-u1="change">Change</Button>
          </div>
        )}
      </Card>
      {props.beside}
      {/* BL54 in the editor (W1): two short lines under the Builder's, as start_flow's dry run has them */}
      {a.access && <Caption1 as="p" block data-bl54="access">{a.access}</Caption1>}
      {a.contract && <Caption1 as="p" block data-bl54="contract">{a.contract}</Caption1>}
      {props.stale && <Caption1 data-ed2="stale">{props.stale}</Caption1>}
      <Body1>{a.note}</Body1>
      {/* U1: the data product's items and the suggested products are said once above; the list is one Show away */}
      {(a.product || (a.products ?? []).length > 0) && (
        <details className="kg-dry-product">
          <summary>Show the data product{a.product ? ` ${a.product.name}` : ""}</summary>
          {a.product && <ProductView product={a.product} title="Data product (dry run)" />}
          <ChosenProductsView products={a.products} />
        </details>
      )}
      {a.flow && <FlowView flow={a.flow} mascotsOn={props.mascotsOn} idPrefix="kg-flow-preview" />}
      <div className="kg-summary-cards">
        {a.outputs.map((c) => (
          <OutputCard key={c.output} card={c} fold appChoices={props.appChoices} onAppChoices={props.onAppChoices} appRecord={props.appRecord}
            roles={props.roles} onRoles={props.onRoles} onDryRunAgain={props.onDryRunAgain} busy={props.creating} />
        ))}
      </div>
      {a.left_out_by_review.length > 0 && (
        <details className="kg-left-out">
          <summary>Left out by your review ({a.left_out_by_review.length})</summary>
          <ul className="krusgraph-list">
            {a.left_out_by_review.map((x) => (
              <li key={x.id}>
                <Body1>
                  {x.what}: {x.because}
                </Body1>
              </li>
            ))}
          </ul>
        </details>
      )}
      {blocker && (
        <MessageBar intent="warning" layout="multiline" aria-label="Create is off" data-ed2="blocker">
          <MessageBarBody>{blocker.line}</MessageBarBody>
        </MessageBar>
      )}
      {/* U2: the one primary, in the foot bar; while a known blocker keeps Create off, the button that fixes it. UX1: the
          primary is Next: Create, which writes nothing; the Create step shows what will be written and asks first */}
      <FootBar
        hint={blocker ? `Create stays off until this is fixed${props.onFixBlocker ? `: ${blocker.button}` : ""}.` : NEXT_CREATE_HINT}
        back={props.onBack ? { onClick: props.onBack, disabled: !!props.creating } : undefined}
        secondary={blocker && props.onFixBlocker
          ? [{ label: NEXT_CREATE, onClick: props.onNext, disabled: true, id: "next" }] : []}
        primary={blocker && props.onFixBlocker
          ? { label: blocker.button, onClick: () => props.onFixBlocker?.(blocker), disabled: !!props.creating, id: "fix" }
          : { label: NEXT_CREATE, onClick: props.onNext, disabled: !canCreate || !!props.creating, id: "next" }}
      />
      {props.drawer}
    </div>
  );
}

// ------------------------------------------------------------------ 5. result ----------------------------------------

/** n209: the saved ticks and the package record of the App this card is for (outputs.json), for the result view. */
function appOf(outputs: OutputsDefinition, c: BuildCard): { appChoices?: AppChoices; appRecord?: AppPackageRecord } {
  if (!isApp(c)) return {};
  const ch = outputs.outputs.find((x) => x.type === "rayfin_app" && x.name === c.name);
  return { appChoices: ch?.app, appRecord: readAppRecord(ch?.app_package, c.name) };
}

export function ResultView(props: {
  answer?: ManyAnswer;
  outputs: OutputsDefinition;
  onOpen: (item: OpenLink["item"]) => void;
  mascotsOn: boolean;
  timeZone?: string;
  /** n197: send every red, unanswered or stopped card again */
  onCreateRest?: () => void;
  /** n197: one line when the saved state or the engine could not be read on reopening (Fabric busy) */
  notice?: string;
  /** ED2: Clean up earlier builds (the delete dry run first; nothing is deleted without the person's confirm) */
  onCleanUp?: (ids: string[]) => void;
} & CardActions) {
  const a = props.answer;
  const rest = a && !running(a.outputs) ? toFinish(a.outputs) : [];   // ED2: Fix and finish builds only what is missing
  const shared = a ? sharedErrors(a.outputs) : [];
  const live = !!a && (a.outputs.length === 0 || running(a.outputs));
  // n184: the finish, from outputs.json (the editor writes it as soon as every card has its answer, and reopening reads it)
  const last = live ? undefined : readLastCreate(props.outputs.last_create);
  const said = a ? resultLine(a) : "This item built these before. Open each in Fabric; choose outputs again to update them.";
  const stored = props.outputs.product;
  const earlier = openLinks(props.outputs.created);
  return (
    <div className="krusgraph-view">
      <Title3>Built in Fabric</Title3>
      {props.notice && (
        <MessageBar intent="warning" aria-label="Fabric is busy">
          <MessageBarBody>{props.notice}</MessageBarBody>
        </MessageBar>
      )}
      {rest.length > 0 && props.onCreateRest && (
        <div className="krusgraph-actions" data-ed2="finish">
          <Button appearance="primary" disabled={props.busy} onClick={() => props.onCreateRest?.()}>
            {finishLabel(rest.length)}
          </Button>
        </div>
      )}
      {a?.error && <MessageBar intent="error" layout="multiline"><MessageBarBody>{a.error}{a.hint ? ` ${a.hint}` : ""}<Reference id={a.correlation_id} /></MessageBarBody></MessageBar>}
      {shared.map((e) => (
        <MessageBar key={e.error} intent="error" layout="multiline" data-ed2="shared-error">
          <MessageBarBody>{`${e.labels.join(", ")}: ${e.error}${e.hint ? ` ${e.hint}` : ""}`}<Reference id={e.references} /></MessageBarBody>
        </MessageBar>
      ))}
      {last ? (
        <FinishView last={last} mascotsOn={props.mascotsOn} timeZone={props.timeZone} />
      ) : props.mascotsOn ? (
        <ul className="krusgraph-mascots">
          <style>{MASCOT_CSS}</style>
          <MascotSays kind="builder" text={said} pose="point" />
        </ul>
      ) : (
        <Body1>{said}</Body1>
      )}
      {/* n229: after every Create, and on reopening: read back what was built and compare it with the dry run, by rules */}
      {!live && <VerifyButton built={props.outputs.created.length + (props.outputs.shortcuts?.length ?? 0)} busy={props.busy} />}
      {stored && <ProductView product={stored} onOpen={props.onOpen} cards={a?.outputs} onCleanUp={props.onCleanUp} busy={props.busy} />}
      {a?.flow && <FlowView flow={a.flow} mascotsOn={false} idPrefix="kg-flow-result" />}
      {a ? (
        a.outputs.map((c) => (
          <OutputCard key={c.output} card={c} onOpen={props.onOpen} onUpdate={props.onUpdate} onNewName={props.onNewName} busy={props.busy}
            onRetry={props.onRetry} shared={shared} {...appOf(props.outputs, c)}
            onSelectTables={props.onSelectTables} selectTries={props.selectTries} onRefreshModel={props.onRefreshModel} run={props.run} />
        ))
      ) : (
        <section>
          <Subtitle2>Created items</Subtitle2>
          <div className="krusgraph-actions">
            {earlier.map((l) => (
              <React.Fragment key={l.item.id}>
                <Button appearance="secondary" icon={<Open24Regular />} onClick={() => props.onOpen(l.item)}>
                  Open in Fabric: {l.label}
                </Button>
                <RunNow item={l.item} />
              </React.Fragment>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
