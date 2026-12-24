// FOLDER1 (18 December 2026): what a Krusgraph item builds goes in a workspace folder named after it. The engine finds
// or makes the folder (fabric_backend/folders.py); the editor says where the items go and keeps the folder's id in
// outputs.json, so a renamed item keeps its folder.
import { describe, expect, it } from "vitest";
import { folderWords, previewLine, resultLine } from "./buildWords";
import { emptyDefinition, fromParts, toParts } from "./ModelItemDefinition";
import type { ManyAnswer } from "./engineClient";

const FOLDER = "ffffffff-0000-0000-0000-000000000001";

function answer(extra: Partial<ManyAnswer>): ManyAnswer {
  return { dry_run: true, outputs: [], order: [], left_out_by_review: [], refused: 0, ...extra } as unknown as ManyAnswer;
}

describe("the build's folder", () => {
  it("the dry run names the folder Create makes or reuses", () => {
    const made = answer({ folder: { name: "Krusgraph1", id: null, action: "create", words: "Create makes the folder Krusgraph1 and puts the items in it." } });
    expect(folderWords(made)).toBe("Create makes the folder Krusgraph1 and puts the items in it. ");
    const card = { output: "semantic_model", name: "m", would: "create" } as unknown as ManyAnswer["outputs"][number];
    expect(previewLine({ ...made, outputs: [card] })).toContain("Create makes the folder Krusgraph1");
    const there = answer({ folder: { name: "Krusgraph1", id: FOLDER, action: "reuse", words: "Create puts the items in the folder Krusgraph1 (exists)." } });
    expect(folderWords(there)).toContain("(exists)");
  });

  it("no folder: the line says why and what to do", () => {
    const root = answer({ folder: { name: "Krusgraph1", id: null, action: "root", words: "The items go to the top of the workspace.",
      kind: "consent", hint: "Create a folder named Krusgraph1 at the top of the workspace in Fabric." } });
    expect(folderWords(root)).toBe("The items go to the top of the workspace. Create a folder named Krusgraph1 at the top of the workspace in Fabric. ");
    expect(folderWords(answer({}))).toBe("");
  });

  it("the result after Create says where the items are", () => {
    const a = answer({ dry_run: false, created: [{ type: "Notebook", id: "n1", name: "x", workspace: "w" }] as never,
      folder: { name: "Krusgraph1", id: FOLDER, action: "created", words: "Made the folder Krusgraph1; the items are in it." } });
    expect(resultLine(a)).toContain("Made the folder Krusgraph1; the items are in it.");
  });

  it("outputs.json keeps the folder's id across a save and a reload", () => {
    const d = emptyDefinition();
    const saved = { ...d, outputs: { ...d.outputs, folder: { id: FOLDER, name: "Krusgraph1", workspace: "w1" } } };
    expect(fromParts(toParts(saved)).outputs.folder).toEqual({ id: FOLDER, name: "Krusgraph1", workspace: "w1" });
    const bad = { ...d, outputs: { ...d.outputs, folder: { id: 7, name: "Krusgraph1" } as never } };
    expect(fromParts(toParts(bad)).outputs.folder).toBeUndefined();
  });
});
