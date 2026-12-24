/**
 * MLB1 and MLB2 (docs/SMOOTH/MULTI-SOURCE-WORKLOAD.md, round MLB; the founder's decisions of 1 and 10 December 2026): the
 * words of several lakehouses on Choose a source. Each line is at most 25 words (PRINCIPLES.md). The shortcuts' own lines come from the
 * engine (fabric_backend/shortcut_plan.py) and are shown as they are.
 */
import type { ShortcutPlanAnswer } from "./engineClient";
import type { SourceDefinition } from "./ModelItemDefinition";

export const ADD_LAKEHOUSE = "Add a lakehouse";
export const ADD_TITLE = "Choose lakehouses to combine with this one. Any workspace you can read; lakehouses with schemas only.";
export const PRODUCT_TITLE = "Choose the lakehouse, with schemas, where the lakehouses meet as schemas";
export const DRY_RUN_SHORTCUTS = "Dry run the shortcuts";
/** MLB2: the dry run's Create, offered only when the engine says it can go ahead (create.ready, with a confirm code). */
export const CREATE_SHORTCUTS = "Create the shortcuts";
export const CREATING_SHORTCUTS = "Creating the shortcuts, then waiting until Fabric lists them (up to a minute) before one plan over them…";
export const CREATE_OFF = "Create the shortcuts is off:";
/** MLB2: after the shortcuts exist, the item's source is the product lakehouse with their schemas. */
export function combinedLine(product: string, schemas: number): string {
  return `This item now reads ${product}: ${schemas} ${schemas === 1 ? "schema" : "schemas"}, one plan. Find keys next.`;
}
export const NEW_PRODUCT = "Use a new lakehouse";
export const CHANGE = "Change";
export const REMOVE = "Remove";
/** Find keys waits while several lakehouses are chosen: the plan over them needs the shortcuts (round MLB2 makes them). */
export const SEVERAL_LINE = "Several lakehouses: keys are found once the shortcuts exist. Dry run the shortcuts, then Create them.";
/** A lakehouse without schemas: Learn documents no schema shortcut from one (the engine's LINES.source_flat). */
export const FLAT_SOURCE = "No schemas: Fabric documents no schema shortcut from a lakehouse without schemas. Choose one with schemas.";
export const NOT_LAKEHOUSE = "Only a lakehouse can be added: schema shortcuts point at lakehouse schemas.";
export const FULL = "At most 10 lakehouses and 10 schemas in all: one shortcut each, and a lakehouse holds at most 10.";

/** FIX1: under a lakehouse of another workspace than the item's, at the point of adding. Krusgraph reads lakehouses apart
 * through no other route: a plan is one SQL connection, and the engine writes no three-part names across items
 * (docs/MULTI-SOURCE.md); a schema shortcut puts them in one lakehouse, in any workspace. */
export function otherWorkspaceLine(workspaceName?: string): string {
  const where = workspaceName ? `another workspace, ${workspaceName}` : "another workspace";
  return `In ${where}: it joins this one only through a schema shortcut in the lakehouse where they meet.`;
}

/** FIX1: what the engine said when the picker's ids pointed elsewhere (another workspace, a SQL endpoint's id). */
export function locatedLine(name: string, words: string): string {
  return `${name || "This lakehouse"}: ${words}`;
}

/** The default name of a new product lakehouse: `<item>_product` (shortcut_plan.new_product_name). */
export function newProductName(itemName: string | undefined): string {
  let base = String(itemName ?? "").trim().replace(/[^A-Za-z0-9_]/g, "_").replace(/_+/g, "_").replace(/^_|_$/g, "") || "krusgraph";
  if (!/^[A-Za-z]/.test(base)) base = `lh_${base}`;
  return `${base.slice(0, 114)}_product`;
}

/** Where the lakehouses meet, in one line: the person's choice, else the last dry run's, else what the dry run will do. */
export function productLine(source: SourceDefinition, answer?: ShortcutPlanAnswer): string {
  const p = source.product;
  if (p?.create) return `Combined in a new lakehouse, ${p.displayName}, made on Create.`;
  if (p) return `Combined in ${p.displayName}.`;
  const a = answer?.product;
  if (a?.create) return `Combined in a new lakehouse, ${a.name}, made on Create.`;
  if (a) return `Combined in ${a.name}${a.suggested ? ", suggested by its name" : ""}.`;
  return "Combined in a lakehouse named as a product, if there is one; else in a new one.";
}

/** The count line under several lakehouses: "3 lakehouses, 4 schemas: one shortcut each." */
export function countLine(lakehouses: number, schemas: number): string {
  return `${lakehouses} lakehouses, ${schemas} ${schemas === 1 ? "schema" : "schemas"}: one shortcut each.`;
}
