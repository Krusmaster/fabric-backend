import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { LandingHint } from "./AfterMirroringViews";
import { EmptyView, ReviewView } from "./ModelItemViews";
import { AFTER_MIRRORING_BUTTON, Landing, MIRROR_PICKER_TYPES, afterMirroringSteps, landingView } from "./afterMirroring";
import { PICKER_TYPES, restType } from "./sourceWords";

// The engine's answer.landing on the SAP-shaped mirror without MANDT (tests/fixtures/landing/shapes.json,
// mirrored_sap_without_mandt), as fabric_backend/landing.py writes it.
const MIRROR: Landing = {
  words: "These look like mirrored SAP tables without MANDT; mirroring through SAP Datasphere or another tool cannot be told from the names.",
  shapes: [
    { shape: "mirrored_database", words: "a mirrored database", tables: ["KNA1", "MARA", "VBAK", "VBAP"] },
    { shape: "sap", words: "SAP tables without MANDT", tables: ["KNA1", "MARA", "VBAK", "VBAP"], client: "without" },
  ],
  ambiguous: [],
  applied: false,
  note: "A hint from the item type and the table and column names only; it was shown, not applied: the plan's keys and links are the same without it. Check against the rows decides.",
  pack: { suggested: "sap", engine: "sap", words: "The sap pack fits these tables, and it is the one the plan reads." },
  metadata: { kind: "CSN", state: "optional", words: "Optional: a CSN file from SAP Datasphere ...; choose the CSN file in the Krusgraph Model (a mirrored database has no Files area of its own). Without it the SAP pack's keys are used." },
  unverified: ["How a mirrored database lays out its Tables folder per schema is not documented by Microsoft and has not been read on a real mirror (Unverified)."],
};

describe("AM1 (U-26): the after-mirroring path", () => {
  it("asks the picker for mirrored databases only, names the engine maps to MirroredDatabase", () => {
    expect(MIRROR_PICKER_TYPES.every((t) => PICKER_TYPES.includes(t))).toBe(true);
    expect(MIRROR_PICKER_TYPES.map((t) => restType(t))).toEqual(["MirroredDatabase", "MirroredDatabase", "MirroredDatabase"]);
    expect(AFTER_MIRRORING_BUTTON).toBe("After mirroring: choose a mirrored database");
  });

  it("shows the shape in plain words, the pack, the optional CSN and what is unverified", () => {
    const v = landingView(MIRROR)!;
    expect(v.headline).toMatch(/^These look like mirrored SAP tables without MANDT/);
    expect(v.lines[0]).toContain("sap pack");
    expect(v.csn?.state).toBe("optional");
    expect(v.unverified[0]).toContain("Unverified");
    const html = renderToStaticMarkup(<LandingHint landing={MIRROR} />);
    expect(html).toContain("These look like mirrored SAP tables without MANDT");
    expect(html).toContain("shown, not applied");
    expect(html).not.toContain("Ambiguous");
  });

  it("lists what is ambiguous on its own and keeps it out of the headline", () => {
    const amb: Landing = { ...MIRROR, words: "These look like mirrored SAP tables. Ambiguous: VBAK carry MANDT and KNA1 do not.",
      ambiguous: [{ shape: "sap", tables: ["VBAK", "KNA1"], why: "VBAK carry MANDT and KNA1 do not." }] };
    const v = landingView(amb)!;
    expect(v.headline).toBe("These look like mirrored SAP tables.");
    expect(v.ambiguous).toEqual(["VBAK carry MANDT and KNA1 do not."]);
    expect(renderToStaticMarkup(<LandingHint landing={amb} />)).toContain("Ambiguous, so nothing was picked");
  });

  it("says nothing when the engine said nothing", () => {
    expect(landingView(undefined)).toBeUndefined();
    expect(renderToStaticMarkup(<LandingHint landing={null} />)).toBe("");
  });

  it("walks mirrored database, pack, optional CSN, check, dry run, create", () => {
    const src = { itemType: "MirroredDatabase", displayName: "sap_mirror" };
    const first = afterMirroringSteps({});
    expect(first.map((s) => s.label)).toEqual(["Mirrored database", "Pack by key columns", "CSN file", "Check", "Dry run", "Create"]);
    expect(first[0].state).toBe("now");
    const reviewed = afterMirroringSteps({ source: src, landing: MIRROR });
    expect(reviewed.map((s) => s.state)).toEqual(["done", "done", "optional", "now", "ahead", "ahead"]);
    expect(reviewed[0].detail).toContain("sap_mirror: These look like mirrored SAP tables without MANDT");
    expect(reviewed[1].detail).toContain("The sap pack");
    const built = afterMirroringSteps({ source: src, landing: MIRROR, csnChosen: true, checked: true, previewed: true, built: true });
    expect(built.map((s) => s.state)).toEqual(["done", "done", "done", "done", "done", "done"]);
    const html = renderToStaticMarkup(<LandingHint landing={MIRROR} steps={reviewed} />);
    expect(html).toContain('aria-current="step"');
    expect(html).toContain("Pack by key columns");
  });

  it("offers the path on the first screen, and not once a mirrored database is chosen", () => {
    const base = { version: 1, platform: "fabric" as const, workspaceId: "ws", itemId: "md", displayName: "sap_mirror", schema: "dbo" };
    const props = { schema: "dbo", schemas: { loading: false }, onSchemaChange: () => {}, onChooseLakehouse: () => {},
      onChooseMirror: () => {}, onChooseTarget: () => {}, onReview: () => {} };
    const first = renderToStaticMarkup(<EmptyView {...props} />);
    expect(first).toContain(AFTER_MIRRORING_BUTTON);
    expect(first).toContain('data-am1="mirror"');
    const mirror = renderToStaticMarkup(<EmptyView {...props} source={{ ...base, itemType: "MirroredDatabase" }} />);
    expect(mirror).not.toContain(AFTER_MIRRORING_BUTTON);
    const without = renderToStaticMarkup(<EmptyView {...props} onChooseMirror={undefined} />);
    expect(without).not.toContain(AFTER_MIRRORING_BUTTON);
  });

  it("shows the landing and the steps in the review of a mirrored database, and only the landing elsewhere", () => {
    const review = { format: "krusgraph-review", version: 1, plan_id: "p1", source: { schema: "dbo" }, items: [] as unknown[], open_questions: [] as unknown[] };
    const view = (itemType: string) => renderToStaticMarkup(
      <ReviewView review={review as never} answered={{}} map={undefined as never} checking={false} mascotsOn={false}
        source={{ version: 1, platform: "fabric", workspaceId: "ws", itemId: "md", displayName: "sap_mirror", schema: "dbo", itemType } as never}
        onToggleMascots={() => {}} onDecide={() => {}} onAcceptAll={() => {}} onCheck={() => {}} onChoice={() => {}} landing={MIRROR} />);
    const mirror = view("MirroredDatabase");
    expect(mirror).toContain("These look like mirrored SAP tables without MANDT");
    expect(mirror).toContain("After mirroring, step by step");
    const lake = view("Lakehouse");
    expect(lake).toContain("These look like mirrored SAP tables without MANDT");
    expect(lake).not.toContain("After mirroring, step by step");
  });
});
