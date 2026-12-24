/**
 * AM1 (backlog U-26, 30 November 2026): the "after mirroring" path in the Model item. Krusgraph runs after the tool that
 * mirrored the tables into Fabric: the person picks the mirrored database, the engine names what landed the tables
 * (fabric_backend/landing.py, answer.landing: "These look like mirrored SAP tables without MANDT") and which pack fits
 * by its key columns, a CSN file is optional, then Check, Dry run and Create as on every other path. Pure, no React.
 *
 * The landing is a hint the engine shows and never applies: the review's keys and links are the same without it, and the
 * person accepts or rejects each as before. Nothing here decides anything; it puts the engine's words in order.
 */

/** The picker names that are a mirrored database: the REST name and the workload client's two candidates (sourceWords
 * PICKER_TYPES; the dialog's name for a mirrored database is not documented, Unverified). */
export const MIRROR_PICKER_TYPES = ["MirroredDatabase", "MountedRelationalDatabase", "mounted-warehouse"];

export const AFTER_MIRRORING_BUTTON = "After mirroring: choose a mirrored database";
export const AFTER_MIRRORING_TITLE = "Choose the mirrored database Krusgraph should read";
export const AFTER_MIRRORING_LINE =
  "Already mirrored SAP or another system into Fabric? Choose the mirrored database: Krusgraph says what the tables look " +
  "like, picks the pack by their key columns, and checks them on the rows before anything is built.";

/** answer.landing, as the engine sends it (landing.detect). */
export interface LandingShape {
  shape: string;
  words: string;
  tables: string[];
  evidence?: string[];
  client?: string;
}

export interface LandingMetadata {
  kind: string;
  state: "in use" | "optional";
  words: string;
}

export interface Landing {
  words: string;
  shapes: LandingShape[];
  ambiguous: { shape: string; tables: string[]; why: string }[];
  applied: false;
  note: string;
  pack?: { suggested: string | null; engine: string | null; words: string };
  metadata?: LandingMetadata | LandingMetadata[];
  unverified?: string[];
}

export interface LandingView {
  headline: string;
  lines: string[];
  ambiguous: string[];
  unverified: string[];
  note: string;
  csn?: LandingMetadata;
}

function metadataList(m?: LandingMetadata | LandingMetadata[]): LandingMetadata[] {
  return !m ? [] : Array.isArray(m) ? m : [m];
}

/** The landing in the order the review shows it: the sentence (without the ambiguous part, which is listed on its own),
 * the pack, the metadata, what is ambiguous and what is unverified. Undefined when the engine said nothing. */
export function landingView(landing?: Landing | null): LandingView | undefined {
  if (!landing || typeof landing.words !== "string" || !landing.words) return undefined;
  const headline = landing.words.split(" Ambiguous: ")[0];
  const meta = metadataList(landing.metadata);
  const lines = [
    ...(landing.pack?.words ? [landing.pack.words] : []),
    ...meta.map((m) => m.words),
  ];
  return {
    headline,
    lines,
    ambiguous: (landing.ambiguous ?? []).map((a) => a.why),
    unverified: landing.unverified ?? [],
    note: landing.note,
    csn: meta.find((m) => m.kind === "CSN"),
  };
}

export type PathState = "done" | "now" | "ahead" | "optional";

export interface PathStep {
  label: string;
  state: PathState;
  detail: string;
}

/** The after-mirroring path as a checklist: the mirrored database, the pack by its key columns, the optional CSN file,
 * then Check, Dry run and Create (the editor's own steps). `at` is how far the item got. */
export function afterMirroringSteps(at: {
  source?: { itemType?: string; displayName: string };
  landing?: Landing | null;
  csnChosen?: boolean;
  checked?: boolean;
  previewed?: boolean;
  built?: boolean;
}): PathStep[] {
  const mirror = at.source?.itemType === "MirroredDatabase";
  const view = landingView(at.landing);
  const pack = at.landing?.pack;
  const packName = pack?.engine ?? pack?.suggested;
  const csnInUse = at.csnChosen || view?.csn?.state === "in use";
  const steps: PathStep[] = [
    {
      label: "Mirrored database",
      state: mirror ? "done" : "now",
      detail: mirror ? `${at.source!.displayName}${view ? `: ${view.headline}` : ""}` : "Choose the mirrored database.",
    },
    {
      label: "Pack by key columns",
      state: view ? "done" : "ahead",
      detail: !view ? "After the review: the pack whose key columns the tables carry."
        : packName ? `The ${packName} pack${pack?.engine ? " (in the review, from the pack, each with its source)" : " fits, as a suggestion"}.`
        : "No pack fits these tables; the name rules plan them.",
    },
    {
      label: "CSN file",
      state: csnInUse ? "done" : "optional",
      detail: csnInUse ? "In use: its keys and links come first in the review." : "Optional. Without it the pack's keys are used.",
    },
    { label: "Check", state: at.checked ? "done" : view ? "now" : "ahead", detail: "Counts every key and link on the mirrored rows, read-only." },
    { label: "Dry run", state: at.previewed ? "done" : at.checked ? "now" : "ahead", detail: "Says what Create would make, and in which lakehouse." },
    { label: "Create", state: at.built ? "done" : at.previewed ? "now" : "ahead", detail: "Builds only what you chose; the mirror is only read." },
  ];
  return steps;
}
