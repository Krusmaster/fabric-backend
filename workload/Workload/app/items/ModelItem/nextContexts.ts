/**
 * PERF1: the contexts through which the editor gives the next steps their engine calls (the Data Science starter's dry
 * run and Create, WB10; the analyses, WB4). Their own small file, so ModelItemEditor.tsx provides them without loading
 * NextStepsView.tsx, which lazyParts.tsx loads when the next steps are first shown. NextStepsView.tsx re-exports them.
 */
import { createContext } from "react";
import type { AnalysisAnswer } from "./analysisPlan";
import type { CreatedItem } from "./ModelItemDefinition";

/** WB10 (#64): the Data Science starter's Dry run, then Create (POST /workload/v1/starter): the notebook in the item's
 * workspace, attached to the source lakehouse. Never run by Krusgraph. */
export interface StarterAnswer {
  would: "create" | "exists" | "created";
  name: string;
  words: string;
  confirm: string | null;
  created?: CreatedItem;
  /** ED3: the lakehouse the notebook is attached to (the data product's silver and gold), for Run now's preview */
  lakehouse_id?: string;
}
export interface StarterSource {
  run: (opts: { name: string; cells: string[]; dryRun: boolean; confirm?: string | null; output?: string }) => Promise<StarterAnswer>;
  onCreated?: (item: CreatedItem) => void;
}
export const StarterContext = createContext<StarterSource | undefined>(undefined);

/** WB4: the engine's analysis_plan on this item (POST /workload/v1/analysis). Read-only; set by the editor. */
export interface AnalysisSource {
  run: () => Promise<AnalysisAnswer>;
}
export const AnalysisContext = createContext<AnalysisSource | undefined>(undefined);
