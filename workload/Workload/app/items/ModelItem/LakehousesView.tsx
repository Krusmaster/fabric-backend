/**
 * MLB1 (docs/SMOOTH/MULTI-SOURCE-WORKLOAD.md, round MLB): several lakehouses on Choose a source, the dry run only.
 *
 * Under the chosen lakehouse: Add a lakehouse opens Fabric's picker with several items selectable and workspace
 * navigation on. Each added lakehouse is one row with its schemas as MLA's checkboxes, and Remove; one without schemas
 * is shown with its reason and offers nothing to tick. With two or more, one line names where they meet (Change, or a
 * new lakehouse), and Dry run the shortcuts asks the engine (POST /workload/v1/shortcuts/plan, read-only) which schema
 * shortcuts Create would make. Nothing is created here: round MLB2 creates them.
 */
import React, { useEffect, useRef, useState } from "react";
import { Button, Caption1, MessageBar, MessageBarBody, Subtitle2 } from "@fluentui/react-components";
import { WorkloadClientAPI } from "@ms-fabric/workload-client";
import { callDatahubOpen, callDatahubOpenMany } from "../../controller/DataHubController";
import * as engine from "./engineClient";
import { EngineError, SchemasAnswer, ShortcutPlanAnswer } from "./engineClient";
import {
  LakehouseRef, MAX_LAKEHOUSES, SCHEMA_SEP, SourceDefinition, addedLakehouses, lakehouseSchemaCount, lakehousesOf, schemaParts, withLakehouses,
} from "./ModelItemDefinition";
import { ErrorBar, SchemaChoice } from "./ModelItemViews";
import { schemaToUse } from "./buildWords";
import {
  ADD_LAKEHOUSE, ADD_TITLE, CHANGE, DRY_RUN_SHORTCUTS, FLAT_SOURCE, FULL, NEW_PRODUCT, NOT_LAKEHOUSE, PRODUCT_TITLE, REMOVE, countLine,
  newProductName, productLine,
} from "./lakehouseWords";
import { restType } from "./sourceWords";

type ListState = { loading: boolean; list?: SchemasAnswer; error?: EngineError; refused?: string };

export function LakehousesView(props: {
  workloadClient: WorkloadClientAPI;
  source: SourceDefinition;
  /** the Krusgraph item's name (a new product lakehouse is `<name>_product`) and workspace (where a new one is made) */
  itemName?: string;
  itemWorkspaceId?: string;
  onSource: (change: (s: SourceDefinition) => SourceDefinition) => void;
}) {
  const { workloadClient, source } = props;
  const added = addedLakehouses(source);
  const [lists, setLists] = useState<Record<string, ListState>>({});
  const [plan, setPlan] = useState<{ loading: boolean; answer?: ShortcutPlanAnswer; error?: EngineError }>({ loading: false });
  const asked = useRef(new Set<string>());

  // each added lakehouse's schemas, read once (with whether it has schemas at all)
  useEffect(() => {
    for (const l of added) {
      if (asked.current.has(l.itemId)) continue;
      asked.current.add(l.itemId);
      setLists((x) => ({ ...x, [l.itemId]: { loading: true } }));
      engine.schemas(workloadClient, { workspace: l.workspaceId, source: l.itemId, source_name: l.displayName, with_kind: true })
        .then((list) => {
          const refused = list.item_type && list.item_type !== "Lakehouse" ? NOT_LAKEHOUSE : list.schemas_enabled === false ? FLAT_SOURCE : undefined;
          setLists((x) => ({ ...x, [l.itemId]: { loading: false, list, refused } }));
          if (refused) setSchemas(l.itemId, "");
          else if (!l.schemas.length) setSchemas(l.itemId, schemaToUse(list, undefined) ?? "");
        })
        .catch((e) => {
          const error = e instanceof engine.EngineCallError ? e.answer : { error: String(e?.message ?? e), kind: "unexpected" };
          setLists((x) => ({ ...x, [l.itemId]: { loading: false, error } }));
        });
    }
  }, [added.map((l) => l.itemId).join(",")]);   // eslint-disable-line react-hooks/exhaustive-deps

  function change(fn: (s: SourceDefinition) => SourceDefinition) {
    setPlan({ loading: false });                 // the last dry run was for other lakehouses
    props.onSource(fn);
  }

  function setSchemas(itemId: string, text: string) {
    change((s) => withLakehouses(s, addedLakehouses(s).map((l) => (l.itemId === itemId ? { ...l, schemas: schemaParts(text) } : l))));
  }

  async function add(): Promise<void> {
    const picked = await callDatahubOpenMany(workloadClient, ["Lakehouse"], ADD_TITLE);
    if (!picked.length) return;
    change((s) => {
      const now = addedLakehouses(s);
      const more: LakehouseRef[] = picked
        .filter((p) => p.id && (!p.type || restType(p.type) === "Lakehouse"))
        .map((p) => ({ workspaceId: p.workspaceId, itemId: p.id, displayName: p.displayName, schemas: [] as string[] }));
      return withLakehouses(s, [...now, ...more].slice(0, MAX_LAKEHOUSES - 1));
    });
  }

  function remove(itemId: string) {
    asked.current.delete(itemId);
    change((s) => withLakehouses(s, addedLakehouses(s).filter((l) => l.itemId !== itemId)));
  }

  async function chooseProduct(): Promise<void> {
    const picked = await callDatahubOpen(workloadClient, ["Lakehouse"], PRODUCT_TITLE, false);
    if (!picked) return;
    change((s) => ({ ...s, product: { workspaceId: picked.workspaceId, itemId: picked.id, displayName: picked.displayName } }));
  }

  function newProduct() {
    change((s) => ({ ...s, product: { workspaceId: props.itemWorkspaceId ?? s.workspaceId, displayName: newProductName(props.itemName), create: true } }));
  }

  async function dryRun(): Promise<void> {
    const all = lakehousesOf(source).filter((l) => !lists[l.itemId]?.refused);
    const p = source.product;
    setPlan({ loading: true });
    try {
      const answer = await engine.shortcutsPlan(workloadClient, {
        workspace: props.itemWorkspaceId ?? source.workspaceId,
        source: source.itemId,
        source_name: source.displayName,
        sources: all.map((l) => ({ workspace: l.workspaceId, source: l.itemId, source_name: l.displayName, schemas: l.schemas })),
        product: p?.create ? "new" : p?.itemId ? { workspace: p.workspaceId, source: p.itemId, source_name: p.displayName } : null,
        item_name: props.itemName,
      });
      setPlan({ loading: false, answer });
    } catch (e) {
      const error = e instanceof engine.EngineCallError ? e.answer : { error: String(e?.message ?? e), kind: "unexpected" };
      setPlan({ loading: false, error });
    }
  }

  const several = added.length > 0;
  const total = lakehouseSchemaCount(source);
  const usable = lakehousesOf(source).filter((l) => !lists[l.itemId]?.refused && l.schemas.length).length;
  const busy = added.some((l) => lists[l.itemId]?.loading) || plan.loading;
  const full = added.length >= MAX_LAKEHOUSES - 1 || total >= MAX_LAKEHOUSES;
  return (
    <section className="kg-lakehouses" aria-label="Lakehouses" data-mlb="lakehouses">
      {added.map((l) => {
        const st = lists[l.itemId] ?? { loading: true };
        return (
          <div key={l.itemId} className="kg-lakehouse-row" data-mlb="row" data-item={l.itemId}>
            <Subtitle2 as="h3">{l.displayName || l.itemId}</Subtitle2>
            {st.refused ? (
              <Caption1 as="p" role="status" data-mlb="refused">{st.refused}</Caption1>
            ) : (
              <SchemaChoice schema={l.schemas.join(SCHEMA_SEP)} schemas={st} onSchemaChange={(t) => setSchemas(l.itemId, t)} sourceName={l.displayName} />
            )}
            <Button appearance="subtle" size="small" onClick={() => remove(l.itemId)} data-mlb="remove">{REMOVE}</Button>
          </div>
        );
      })}
      <Button appearance="secondary" onClick={(): void => void add()} disabled={full} data-mlb="add">{ADD_LAKEHOUSE}</Button>
      {full && <Caption1 as="p" role="status">{FULL}</Caption1>}
      {several && (
        <>
          <Caption1 as="p" role="status" data-mlb="count">{countLine(added.length + 1, total)}</Caption1>
          <p className="kg-product-line" data-mlb="product">
            <Caption1>{productLine(source, plan.answer)}</Caption1>{" "}
            <Button appearance="transparent" size="small" onClick={(): void => void chooseProduct()} data-mlb="change">{CHANGE}</Button>
            {!source.product?.create && (
              <Button appearance="transparent" size="small" onClick={newProduct} data-mlb="new">{NEW_PRODUCT}</Button>
            )}
          </p>
          <Button appearance="primary" disabled={busy || usable < 2} onClick={(): void => void dryRun()} data-mlb="dry-run">{DRY_RUN_SHORTCUTS}</Button>
          {plan.error && <ErrorBar error={plan.error} />}
          {plan.answer && (
            <MessageBar intent={plan.answer.clashes.length || plan.answer.refused.length ? "warning" : "info"} data-mlb="answer">
              <MessageBarBody>
                {plan.answer.lines.map((x, i) => <Caption1 as="p" key={`${x.kind}-${i}`} data-mlb={x.kind}>{x.text}</Caption1>)}
              </MessageBarBody>
            </MessageBar>
          )}
        </>
      )}
    </section>
  );
}
