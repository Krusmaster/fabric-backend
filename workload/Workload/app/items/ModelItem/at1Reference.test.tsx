// AT1 (attestation 2.3 and 2.4): every error the editor shows after a request to the engine carries the Reference for
// support of that request, also when the request ran as a background operation (Prefer: respond-async: the error comes
// back on a later poll, which has its own id) and on a Create's cards; and an Entra policy refusal (kind mfa) shows the
// editor's words, which the engine sends (fabric_backend/workload_api.py EDITOR_HINTS; tests/test_at1_support_reference.py).
import React from "react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { CORRELATION_HEADER, EngineCallError, verify, withReference } from "./engineClient";
import type { BuildCard, OutputKind } from "./engineClient";
import { ErrorBar, Reference } from "./ModelItemViews";
import { cardProblem } from "./buildWords";
import { sharedErrors } from "./ed2Create";

const client = { auth: { acquireFrontendAccessToken: async () => ({ token: "t" }) } } as never;
const MFA_HINT = "Your organisation's sign-in policy (Conditional Access, for example multifactor authentication) asked for a " +
  "sign-in step that the Krusgraph editor cannot ask Fabric for.";
const MFA = { error: "Your organisation's sign-in policy blocked the token exchange (Entra AADSTS50076).", kind: "mfa", hint: MFA_HINT };

function card(kind: OutputKind, extra: Partial<BuildCard> = {}): BuildCard {
  return { output: kind, label: kind, type: "", name: `shop_${kind}`, dry_run: false, would: "create", updates_in_place: true,
    permissions: { needs: [], missing: null, execute: "" }, status: "done", ...extra } as BuildCard;
}

/** The engine as it answers a background request: 202 at once, then the operation's state on each poll. */
function engine(state: (first: string) => Record<string, unknown>) {
  const sent: string[] = [];
  const fetchImpl = async (url: string, init: RequestInit) => {
    const cid = (init.headers as Record<string, string>)[CORRELATION_HEADER];
    sent.push(cid);
    const poll = url.endsWith("/operation");
    const json = poll ? state(sent[0]) : { operation_id: "op1", id: "op1", status: "running" };
    return new Response(JSON.stringify(json), { status: poll ? 200 : 202, headers: { [CORRELATION_HEADER]: cid } });
  };
  return { sent, fetchImpl };
}

async function failure(state: (first: string) => Record<string, unknown>) {
  const e = engine(state);
  const err = (await verify(client, {}, e.fetchImpl, { sleep: async () => {}, maxWaitMs: 60_000 }).catch((x) => x)) as EngineCallError;
  expect(err).toBeInstanceOf(EngineCallError);
  expect(e.sent.length).toBeGreaterThanOrEqual(2);
  expect(new Set(e.sent).size).toBe(e.sent.length);           // the poll has an id of its own
  return { err, first: e.sent[0] };
}

describe("AT1: the reference of a background operation's error", () => {
  beforeEach(() => { process.env.KRUSGRAPH_ENGINE_SCOPE = "api://x/user_impersonation"; });
  afterEach(() => { delete process.env.KRUSGRAPH_ENGINE_SCOPE; });

  it("is the engine's: the request that started the operation, not the poll", async () => {
    const { err, first } = await failure((f) => ({ operation_id: "op1", status: "done", http: 401, answer: { ...MFA, correlation_id: f } }));
    expect(err.answer.correlation_id).toBe(first);
    expect(err.answer.kind).toBe("mfa");
    expect(err.answer.hint).not.toContain("MCP client");
  });

  it("is the first request's when the engine's answer has none (an engine before AT1)", async () => {
    const { err, first } = await failure(() => ({ operation_id: "op1", status: "done", http: 401, answer: MFA }));
    expect(err.answer.correlation_id).toBe(first);
  });

  it("is the first request's when the operation was lost", async () => {
    const { err, first } = await failure(() => ({ operation_id: "op1", status: "lost", lost: "The engine stopped working on this step." }));
    expect(err.answer.kind).toBe("no_answer");
    expect(err.answer.correlation_id).toBe(first);
  });

  it("never replaces one the answer has, and adds none without an id", () => {
    expect(withReference({ error: "x", kind: "mfa", correlation_id: "engine-id-1" }, "first-id-123").correlation_id).toBe("engine-id-1");
    expect(withReference({ error: "x", kind: "mfa" })).toEqual({ error: "x", kind: "mfa" });
  });
});

describe("AT1: the reference is shown wherever the error is", () => {
  it("in the error bar, with the editor's mfa words", () => {
    const html = renderToStaticMarkup(<ErrorBar error={{ ...MFA, correlation_id: "abc12345" }} />);
    expect(html).toContain("Reference for support");
    expect(html).toContain("abc12345");
    expect(html).toContain("cannot ask Fabric");
  });

  it("on a Create's card: its own reference, else the whole answer's", () => {
    expect(cardProblem(card("report", { refusal: { ...MFA, correlation_id: "card-ref-1" } }))?.reference).toBe("card-ref-1");
    expect(cardProblem(card("report", { answer: { ...MFA, correlation_id: "answer-ref" } }))?.reference).toBe("answer-ref");
    expect(cardProblem(card("report", { refusal: MFA }))?.reference).toBeUndefined();
  });

  it("on an error said once for several cards: each card's reference", () => {
    const shared = sharedErrors([card("silver_notebook", { refusal: { ...MFA, correlation_id: "ref-a-1234" } }),
      card("gold_views", { refusal: { ...MFA, correlation_id: "ref-b-1234" } })]);
    expect(shared[0].references).toEqual(["ref-a-1234", "ref-b-1234"]);
    const html = renderToStaticMarkup(<Reference id={shared[0].references} />);
    expect(html).toContain("ref-a-1234");
    expect(html).toContain("ref-b-1234");
    expect(renderToStaticMarkup(<Reference id={undefined} />)).toBe("");
  });
});
