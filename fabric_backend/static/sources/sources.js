// CHKSRC1: /check for data in Snowflake, Databricks, MySQL or MariaDB (fabric_backend/check_sources/). The person chooses
// where the data is, runs two queries in their own tool and pastes the results; this file hands them to the engine in
// /check's own Web Worker and shows what it answers. It makes no request with them, keeps them in memory only, and writes
// every name as text (textContent), never as HTML. What is found, counted, said and proposed is the engine's.
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const box = $("sources"), pg = $("postgres"), drop = $("check-drop");
  if (!box) return;

  // check.js, which runs after this file, starts the one worker of the page: keep hold of it, then put Worker back.
  const Real = window.Worker;
  let worker = null, broken = false, seq = 0;
  const waiting = new Map();
  window.Worker = function (url, options) {
    window.Worker = Real;
    worker = new Real(url, options);
    worker.addEventListener("message", (e) => { const p = waiting.get(e.data.id); if (p && !e.data.step) { waiting.delete(e.data.id); p(e.data); } });
    worker.addEventListener("error", () => { broken = true; waiting.forEach((p) => p({ ok: false })); waiting.clear(); });
    return worker;
  };
  const FAILED = { ok: false, says: "The engine could not start in this browser. It needs WebAssembly and module workers (a current Chrome, Edge, Firefox or Safari)." };
  const ask = (what) => !worker || broken ? Promise.resolve(FAILED) : new Promise((resolve) => {
    const id = "src" + (++seq);
    waiting.set(id, (d) => resolve(d.ok ? d.result : d.error ? { ok: false, says: "The engine stopped on this input. Run the query unchanged and copy its result again." } : FAILED));
    worker.postMessage({ id, kind: "sources", ask: Object.assign({ database: state.db }, what) });
  });

  const el = (tag, attrs, ...kids) => {
    const n = document.createElement(tag);
    for (const k in attrs || {}) if (attrs[k] !== null && attrs[k] !== undefined && attrs[k] !== false) n.setAttribute(k, attrs[k] === true ? "" : attrs[k]);
    kids.forEach((k) => { if (k !== null && k !== undefined) n.append(k); });
    return n;
  };
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const state = { db: "", text: "", chosen: [], map: null, view: null, busy: false, maps: 0 };
  const status = (t) => { $("src-status").textContent = t; };
  const cols = (c) => c.length > 1 ? "(" + c.join(", ") + ")" : c[0];
  const link = (x) => x.source + "." + cols(x.source_cols) + " → " + x.target + (x.target_cols ? "." + cols(x.target_cols) : "");
  const tag = (words, kind) => el("span", { class: "src-tag" + (kind ? " " + kind : "") }, words);
  const show = (h) => { h.focus({ preventScroll: true }); h.scrollIntoView({ behavior: still ? "auto" : "smooth", block: "start" }); };

  function wrong(area, err, r) {
    $(err).textContent = r.says;
    status("");
    if (!area) return;
    $(area).setAttribute("aria-invalid", "true");
    if (r.kind === "secret") $(area).value = "";
    $(area).focus();
  }
  // the text of a box, or null when it is empty or too big (said under it); a password or key is refused by the engine,
  // which runs in this browser too, and the box is then emptied
  function pasted(area, err) {
    const t = $(area).value, max = Number($(area).dataset.max);
    $(err).textContent = "";
    $(area).removeAttribute("aria-invalid");
    if (t.length > max) { wrong(area, err, { says: "That is over " + Math.floor(max / 1048576) + " MB, more than one schema's names and keys take. Paste the result of the query only." }); return null; }
    return t;
  }
  async function run(what, words, area, err) {
    if (state.busy) return null;
    state.busy = true;
    status(words);
    const db = state.db, r = await ask(what);
    state.busy = false;
    if (db !== state.db) { status(""); return null; }                 // another database was chosen meanwhile
    if (!r.ok) { wrong(area, err, r); return null; }
    status("");
    return r;
  }

  function list(title, items, open) {
    if (!items.length) return null;
    return el("details", { class: "src-list", open: !!open }, el("summary", null, title + " (" + items.length + ")"), el("ul", null, ...items.map((i) => el("li", null, ...[].concat(i)))));
  }

  // ------------------------------------------------------------------ 2. the map
  function draw(r) {
    const drawn = new Set(r.drawn);
    const view = state.view = new window.KrusMap.MapView($("src-map"), { still });
    view.update({ step: "keys", tables: r.tables.filter((t) => drawn.has(t.name)).map((t) => ({ name: t.name, key: t.key, key_rule: t.key_rule })) });
    view.update({ step: "relationships", relationships: r.links.filter((x) => drawn.has(x.source) && drawn.has(x.target)) });
    $("src-said").textContent = r.says + (r.drawn.length < r.tables.length ? " The map draws the " + r.drawn.length + " tables with the most links; the lists hold them all." : "");
    const nokey = r.tables.filter((t) => !t.key.length);
    $("src-found").replaceChildren(...[
      list("Links", r.links.map((x) => [el("b", null, link(x)), " ", tag(x.rule, x.declared ? "ok" : ""), " " + x.says]), r.links.length <= 40),
      list("Links out of the schema", r.outside.map((x) => [el("b", null, link(x)), " ", tag("declared", "ok"), " " + x.says]), true),
      list("Keys", r.tables.filter((t) => t.key.length).map((t) => [el("b", null, t.name + "." + cols(t.key)), " ", tag(t.key_rule, t.key_rule === "declared" ? "ok" : ""), " " + t.says])),
      list("Tables without a key", nokey.map((t) => [el("b", null, t.name), " no key is declared and no column is named as one; nothing can point at it"]), true),
      list("Not linked by guess", r.unclear.map((x) => [el("b", null, x.table + "." + x.column), " could point at more than one table: " + [].concat(x.candidates).map((c) => typeof c === "string" ? c : c.table || c.target || JSON.stringify(c)).join(", ")]), true),
      list("Left out", r.left_out),
    ].filter(Boolean));
  }
  function choices(r) {
    const row = (c) => {
      const id = "src-c-" + c.id, note = [c.cost, c.enforced ? "your database enforces it itself, so it holds" : "", c.large ? "large: it can take time" : ""].filter(Boolean).join("; ");
      return el("li", null, el("input", { type: "checkbox", id, value: c.id, disabled: !!c.why_not, checked: c.ticked, "aria-describedby": id + "-n" }),
        el("label", { for: id }, c.what.replace(" -> ", " → "), " ", tag(c.rule, c.rule === "declared" ? "ok" : "")),
        el("span", { class: "muted tiny", id: id + "-n" }, c.why_not ? "Cannot be counted: " + c.why_not : note));
    };
    const group = (words, items) => items.length ? el("fieldset", null, el("legend", null, words), el("ul", null, ...items.map(row))) : null;
    const open = r.count.filter((c) => !c.enforced), held = r.count.filter((c) => c.enforced);
    const fixed = held.length ? el("details", { class: "src-list" }, el("summary", null, "Already enforced by your database (" + held.length + ")"), group("There is no need to count these", held)) : null;
    $("src-choose").replaceChildren(...[group("Links", open.filter((c) => c.kind === "link")), group("Keys", open.filter((c) => c.kind === "key")),
      r.nothing_open ? el("p", null, "Every key and link found is one your database already enforces.") : null, fixed].filter(Boolean));
  }
  $("src-go1").addEventListener("click", async () => {
    const text = pasted("src-paste1", "src-err1");
    if (text === null) return;
    const r = await run({ step: "map", text }, "Reading it in this browser…", "src-paste1", "src-err1");
    if (!r) return;
    state.text = text;
    state.map = r;
    forget();
    $("src-map-part").hidden = $("src-count-part").hidden = false;
    draw(r);
    choices(r);
    try { new Image().src = "/check/event?e=done&k=real" + (++state.maps === 1 ? "&n=1" : ""); } catch (_) { /* counting is optional */ }
    show($("src-map-h"));
  });

  // ------------------------------------------------------------------ 3. the counts
  function copier(text, words) {
    const copy = el("button", { type: "button", class: "btn ghost small" }, words);
    copy.addEventListener("click", () => {
      const said = (t) => { copy.textContent = t; setTimeout(() => { copy.textContent = words; }, 1600); };
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(() => said("Copied"), () => said("Copy failed")); else said("Copy failed");
    });
    return copy;
  }
  $("src-go2").addEventListener("click", async () => {
    const chosen = [...document.querySelectorAll("#src-choose input:checked")].map((i) => i.value);
    $("src-err2").textContent = "";
    const r = await run({ step: "count", text: state.text, chosen }, "Writing the query…", null, "src-err2");
    if (!r) return;
    state.chosen = r.chosen;
    const many = r.queries.length > 1;
    $("src-queries").replaceChildren(...(many ? [el("p", null, el("strong", null, "There are " + r.queries.length + " queries"), ": one query counts at most " + state.map.max_parts + " keys and links. Run them one at a time, and paste the results under each other in the same box.")] : []),
      ...r.queries.map((q) => el("div", { class: "src-review" }, many ? el("h3", { id: "src-q" + q.n }, "Query " + q.n + " of " + q.of) : null,
        el("pre", { class: "src-sql", tabindex: "0", role: "group", "aria-label": many ? "Counting query " + q.n + " of " + q.of : "The counting query" }, el("code", null, q.sql)),
        copier(q.sql, many ? "Copy query " + q.n : "Copy the counting query"))));
    $("src-paste2-label").textContent = many ? "The results of the counting queries, one under another" : "The result of the counting query";
    $("src-counting").hidden = false;
    $("src-counting").querySelector("pre").focus();
  });
  $("src-choose").addEventListener("change", () => { $("src-counting").hidden = true; });    // another choice is another query

  // ------------------------------------------------------------------ 4. what holds, and the SQL to review
  const WORDS = { broken: ["Broken", "bad"], holds: ["Holds", "ok"], not_counted: ["Not counted", ""] };
  function sql(id, heading, words, text) {
    return el("div", { class: "src-review" }, el("h3", { id }, heading), words ? el("p", null, words) : null,
      el("pre", { class: "src-sql", tabindex: "0", role: "group", "aria-labelledby": id }, el("code", null, text)), copier(text, "Copy"));
  }
  function outcome(r) {
    const items = (s) => r.items.filter((i) => i.status === s).map((i) => [tag(...WORDS[s]), " ", el("b", null, i.what.replace(" -> ", " → ")), " " + i.says]);
    const parts = [r.missing ? el("p", { class: "src-missing" }, r.missing) : null, el("p", { class: "src-sum" }, r.says), list("Broken", items("broken"), true), list("Holds", items("holds"), items("holds").length <= 30),
      list("Not counted", items("not_counted")), list("Worth a look", r.findings, true)];
    if (r.look.length) {
      parts.push(el("h3", null, "Find the broken rows"), el("p", null, "No key is proposed for these. Each query lists the rows, at most 100, and changes nothing. The result shows values from your rows: keep it to yourself, this page does not need it."));
      r.look.forEach((l, i) => parts.push(sql("src-look" + i, l.what.replace(" -> ", " → "), "", l.sql)));
    }
    if (r.sql.length) {
      parts.push(el("h3", null, "Keys to add"), el("p", null, "Only what is missing and was counted and held. Read it and try it on a copy first. It deletes and changes no row."));
      r.sql.forEach((x, i) => parts.push(sql("src-add" + i, x.heading, x.words, x.text)));
    } else parts.push(el("p", null, "No key to propose: nothing that is missing was counted and held."));
    parts.push(list("Not proposed, and why", r.not_proposed, true));
    $("src-result").replaceChildren(...parts.filter(Boolean));
  }
  $("src-go3").addEventListener("click", async () => {
    const counts = pasted("src-paste2", "src-err3");
    if (counts === null) return;
    const r = await run({ step: "result", text: state.text, counts, chosen: state.chosen }, "Reading the counts in this browser…", "src-paste2", "src-err3");
    if (!r) return;
    outcome(r);
    if (state.view) {
      draw(state.map);
      state.view.update({ step: "validate", orphans: r.items.filter((i) => i.link && i.status === "broken").map((i) => i.link) });
    }
    $("src-result-part").hidden = false;
    show($("src-result-h"));
  });

  // ------------------------------------------------------------------ where the data is
  function forget() {                                                  // what an earlier paste or count has left on the page
    state.chosen = [];
    ["src-counting", "src-result-part"].forEach((i) => { $(i).hidden = true; });
    $("src-paste2").value = "";
    ["src-err1", "src-err2", "src-err3"].forEach((i) => { $(i).textContent = ""; });
    ["src-paste1", "src-paste2"].forEach((i) => $(i).removeAttribute("aria-invalid"));
  }
  function choose(where) {
    const one = where !== "files" && where !== "postgres";
    drop.hidden = where !== "files";
    if (pg) { pg.hidden = where !== "postgres"; pg.open = where === "postgres"; }
    $("src-in").hidden = !one;
    if (!one || where === state.db) return;
    state.db = where;
    state.text = $("src-paste1").value = "";
    forget();
    status("");
    $("src-map-part").hidden = $("src-count-part").hidden = true;
    box.querySelectorAll(".src-one").forEach((n) => { n.hidden = n.dataset.db !== where; });
  }
  const radios = [...box.querySelectorAll('input[name="src-where"]')];
  radios.forEach((r) => r.addEventListener("change", () => { if (r.checked) choose(r.value); }));
  const linked = radios.find((r) => r.value !== "files" && "#" + r.value === location.hash);
  if (linked) linked.checked = true;
  choose((radios.find((r) => r.checked) || radios[0]).value);          // also what the browser kept from before a reload
  if (linked) box.scrollIntoView({ block: "start" });
})();
