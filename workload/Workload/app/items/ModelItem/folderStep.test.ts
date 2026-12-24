// FOLD2: every step of one Create sends the folder id the earlier step answered with (folderStep.ts).
import { describe, expect, it } from "vitest";
import type { SourceRequest } from "./engineClient";
import { stepSource } from "./folderStep";

const FOLDER = "ffffffff-0000-0000-0000-000000000001";
const src = (folder?: SourceRequest["folder"]): SourceRequest =>
  ({ workspace: "w", source: "s", source_name: "lh", schema: "dbo", ...(folder ? { folder } : {}) }) as SourceRequest;

describe("the folder of each Create step", () => {
  it("a later step sends the id the first step answered with", () => {
    expect(stepSource(src({ name: "krusgraph_cert" }), { id: FOLDER, name: "krusgraph_cert" }).folder)
      .toEqual({ name: "krusgraph_cert", id: FOLDER });
  });
  it("the first step, with nothing kept yet, sends the name only", () => {
    expect(stepSource(src({ name: "krusgraph_cert" }), undefined).folder).toEqual({ name: "krusgraph_cert" });
    expect(stepSource(src({ name: "krusgraph_cert" }), { id: null, name: "krusgraph_cert" }).folder).toEqual({ name: "krusgraph_cert" });
  });
  it("an id already in the request is kept", () => {
    expect(stepSource(src({ name: "a", id: "x" }), { id: FOLDER }).folder).toEqual({ name: "a", id: "x" });
  });
  it("a request without a folder gets none", () => {
    expect(stepSource(src(), { id: FOLDER }).folder).toBeUndefined();
  });
});
