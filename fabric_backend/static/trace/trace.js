// COLLIN1: /trace (fabric_backend/column_trace/, KRUSGRAPH_COLUMN_LINEAGE). It reads the opened files as text, hands them
// to the page's own worker and shows the answer. It makes no request with them, keeps them in memory only, and writes
// every name and every piece of code as text (textContent), never as HTML. What comes from where is the engine's answer.
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const root = $("tr");
  if (!root) return;
  const MAX = Number(root.dataset.max), MANY = Number(root.dataset.files), SHOWN = 300;
  const TAKES = /\.(sql|ipynb|py|txt)$/i;
  const state = { files: [], same: [], a: null, object: 0, column: "", run: 0, worker: null, seq: 0, waiting: new Map(), busy: false };

  const el = (tag, attrs, ...kids) => {
    const n = document.createElement(tag);
    for (const k in attrs || {}) if (attrs[k] !== null && attrs[k] !== undefined && attrs[k] !== false) n.setAttribute(k, attrs[k] === true ? "" : attrs[k]);
    kids.flat().forEach((k) => { if (k !== null && k !== undefined && k !== "") n.append(k); });
    return n;
  };
  const button = (words, fn, kind) => { const b = el("button", { type: "button", class: "btn small " + (kind || "secondary") }, words); b.addEventListener("click", fn); return b; };
  const put = (id, ...kids) => $(id).replaceChildren(...kids.flat().filter((k) => k !== null && k !== undefined));
  const status = (t) => { $("tr-status").textContent = t; };
  const wrong = (t) => { $("tr-err").textContent = t; };
  const n = (k, one) => k + " " + one + (k === 1 ? "" : "s");

  // ---------------------------------------------------------------- the worker
  const FAILED = "The reader could not start in this browser. It needs WebAssembly and module workers: a current Chrome, Edge, Firefox or Safari.";
  function worker() {
    if (state.worker) return state.worker;
    const w = state.worker = new Worker(root.dataset.worker, { type: "module" });
    w.addEventListener("message", (e) => { const p = state.waiting.get(e.data.id); if (p) { state.waiting.delete(e.data.id); p(e.data); } });
    w.addEventListener("error", () => { stopWorker({ ok: false, start: true }); });
    return w;
  }
  function stopWorker(said) {
    if (state.worker) state.worker.terminate();
    state.worker = null;
    const all = [...state.waiting.values()];
    state.waiting.clear();
    all.forEach((p) => p(said));
  }
  const ask = (kind, what) => new Promise((resolve) => {
    const id = ++state.seq;
    state.waiting.set(id, resolve);
    try { worker().postMessage({ id, kind, ask: what }); } catch (e) { state.waiting.delete(id); resolve({ ok: false, start: true }); }
  });

  // ---------------------------------------------------------------- the files
  function add(name, text) {
    let free = name, i = 1;
    while (state.files.some((f) => f.name === free)) free = name + " (" + (++i) + ")";
    state.files.push({ name: free, text });
  }
  function list() {
    put("tr-list", state.files.map((f) => {
      const b = el("button", { type: "button", "aria-label": "Remove " + f.name }, "×");
      b.addEventListener("click", () => { const at = state.files.indexOf(f); state.files.splice(at, 1); list(); const next = $("tr-list").querySelectorAll("button")[Math.min(at, state.files.length - 1)]; (next || $("tr-files")).focus(); });
      return el("li", {}, el("span", {}, f.name), b);
    }));
    $("tr-clear").hidden = !state.files.length && !state.a;
  }
  async function decode(file) {
    const b = new Uint8Array(await file.arrayBuffer());
    const kind = b[0] === 0xff && b[1] === 0xfe ? "utf-16le" : b[0] === 0xfe && b[1] === 0xff ? "utf-16be" : "utf-8";
    try { return new TextDecoder(kind, { fatal: true }).decode(b); } catch (e) { return new TextDecoder("windows-1252").decode(b); }
  }
  async function take(found) {          // [{file, path}]
    wrong("");
    const no = found.filter((f) => !TAKES.test(f.file.name)).length;
    const yes = found.filter((f) => TAKES.test(f.file.name));
    if (yes.length + state.files.length > MANY) { wrong("That is more than " + MANY + " files, and one run takes no more. Open the ones that build the table you want to trace."); return; }
    if (yes.reduce((s, f) => s + f.file.size, 0) > MAX * 8) { wrong("These files are too large for one run. Open the ones that build the table you want to trace."); return; }
    for (const f of yes) {
      let text = await decode(f.file);
      if (/\.ipynb$/i.test(f.file.name)) text = lean(text);
      add(/^notebook-content\.py$/i.test(f.file.name) && f.path ? f.path.split("/").slice(-2).join("/") : f.file.name, text);
    }
    list();
    status((yes.length ? n(yes.length, "file") + " added." : "") + (no ? " " + n(no, "file") + " passed over: only .sql, .ipynb, .py and .txt are read." : ""));
  }
  // a notebook's saved results (tables, pictures) are not read, and can be most of the file
  function lean(text) {
    try {
      const nb = JSON.parse(text);
      if (Array.isArray(nb.cells)) nb.cells.forEach((c) => { if (c && typeof c === "object") { delete c.outputs; delete c.attachments; } });
      return JSON.stringify(nb);
    } catch (e) { return text; }
  }
  async function walk(entry, path, out) {
    if (out.length > MANY * 4) return;
    if (entry.isFile) out.push({ file: await new Promise((ok, no) => entry.file(ok, no)), path: path + entry.name });
    else if (entry.isDirectory && !/^(\.git|node_modules)$/.test(entry.name)) {
      const r = entry.createReader();
      for (;;) {
        const some = await new Promise((ok, no) => r.readEntries(ok, no));
        if (!some.length) break;
        for (const e of some) await walk(e, path + entry.name + "/", out);
      }
    }
  }

  // ---------------------------------------------------------------- a run
  function busy(on) {
    state.busy = on;
    $("tr-stop").hidden = !on;
    $("tr-run").setAttribute("aria-disabled", String(on));
    root.setAttribute("aria-busy", String(on));
  }
  async function run(keep) {
    if (state.busy) return;
    wrong("");
    const pasted = $("tr-paste").value;
    const files = state.files.concat(pasted.trim() ? [{ name: "Pasted SQL", text: pasted }] : []);
    if (!files.length) { wrong("Open a file or paste some SQL first."); $("tr-paste").focus(); return; }
    if (!keep) state.same = [];
    const mine = ++state.run;
    busy(true);
    status(state.worker ? "Reading " + n(files.length, "file") + "." : "Loading the reader, about 6 MB the first time. Then " + n(files.length, "file") + " will be read.");
    const d = await ask("trace", { files, columns: $("tr-columns").value, dialect: $("tr-dialect").value, same: state.same, hide: $("tr-hide").checked });
    if (mine !== state.run) return;
    busy(false);
    if (d.stopped) { status("Stopped."); return; }
    if (!d.ok || !d.result.ok) { $("tr-out").hidden = true; state.a = null; }
    if (!d.ok) { status(""); wrong(d.start ? FAILED : "The reader stopped on these files. Try fewer at a time to find the one it stops on."); stopWorker({ ok: false }); return; }
    if (!d.result.ok) { status(""); wrong(d.result.says); return; }
    status("");
    show(d.result, keep);
  }

  // ---------------------------------------------------------------- the answer
  const place = (x) => x.file + ", line " + x.line;
  const long = (o) => o.name;
  function show(a, keep) {
    const before = state.a && state.a.objects[state.object] ? [state.a.objects[state.object].name, state.column] : null;
    state.a = a;
    a.objects.sort((x, y) => Number(y.final) - Number(x.final));
    $("tr-out").hidden = false;
    $("tr-clear").hidden = false;
    $("tr-says").textContent = a.says;
    $("tr-took").textContent = "";
    $("tr-hidden").textContent = !a.hidden ? "" : a.hide ? "Texts and numbers written in the code are left out, here and in the download." : "Values in the code that can be about a person are shown as (hidden), here and in the download.";
    questions(a);
    const group = (words, final) => { const g = a.objects.map((o, i) => [o, i]).filter(([o]) => o.final === final && o.columns.length); return g.length ? el("optgroup", { label: words }, g.map(([o, i]) => el("option", { value: i }, long(o) + " (" + o.kind + ")"))) : null; };
    put("tr-object", group("Nothing here reads these: the last ones", true), group("Read by another one here", false));
    $("tr-pick").hidden = !a.objects.some((o) => o.columns.length);
    let at = before ? a.objects.findIndex((o) => o.name === before[0]) : -1;
    if (at < 0) at = Math.max(0, a.objects.findIndex((o) => o.columns.length));
    $("tr-find").value = "";
    if (a.objects[at]) { $("tr-object").value = String(at); choose(at, before && before[1]); }
    notRead(a);
    table("tr-order", ["", "Table or view", "Made by", "Reads", "Where"], a.steps.map((s, i) => [String(i + 1), s.object + " (" + s.kind + ")", s.what, s.reads.join(", "), place(s)]), "No table or view is made here.");
    table("tr-conds", ["For", "In", "What", "Condition", "Where"], a.conditions.map((c) => [c.target, c.in, c.type + (c.with ? " " + c.with : ""), c.text ? el("code", {}, c.text) : "", place(c)]), "No join and no filter was read.");
    if (keep) $("tr-took").textContent = "Read again.";
    else { $("tr-out-h").focus({ preventScroll: true }); $("tr-out-h").scrollIntoView({ block: "start" }); }
  }
  function questions(a) {
    if (!a.questions.length) { put("tr-ask"); return; }
    const same = (qs) => { state.same = state.same.concat(qs.map((q) => [q.a, q.b])); run(true); };
    put("tr-ask", el("div", { class: "tr-ask" }, el("p", {}, el("strong", {}, "Is it the same table? "), "The files write it in two ways, and do not say that it is one. Until you do, the trace stops there."),
      el("ul", {}, a.questions.slice(0, 40).map((q) => el("li", {}, el("span", {}, el("code", {}, q.short), " and ", el("code", {}, q.long)), button("They are the same", () => same([q]))))),
      a.questions.length > 1 ? button("All " + a.questions.length + " are the same", () => same(a.questions)) : null));
  }
  function choose(i, column) {
    state.object = i;
    const cs = state.a.objects[i].columns;
    state.column = cs.some((c) => c.name === column) ? column : cs.length ? cs[0].name : "";
    columns();
    way();
  }
  function columns() {
    const o = state.a.objects[state.object], want = $("tr-find").value.trim().toLowerCase();
    const cs = o.columns.filter((c) => c.name.toLowerCase().includes(want));
    put("tr-cols", cs.slice(0, SHOWN).map((c) => {
      const b = el("button", { type: "button", "aria-pressed": String(c.name === state.column) }, el("span", {}, c.name === "*" ? "* (the other columns)" : c.name), c.certain ? null : el("span", { class: "tr-tag ask" }, "not certain"));
      b.addEventListener("click", () => { state.column = c.name; $("tr-cols").querySelectorAll("button").forEach((x) => x.setAttribute("aria-pressed", String(x === b))); way(); });
      return el("li", {}, b);
    }), cs.length > SHOWN ? el("li", { class: "muted" }, "And " + (cs.length - SHOWN) + " more: write a part of the name.") : null, cs.length ? null : el("li", { class: "muted" }, "No column with that in its name."));
  }
  function way() {
    const o = state.a.objects[state.object], c = o.columns.find((x) => x.name === state.column);
    if (!c) { put("tr-way"); return; }
    const from = c.origins.filter((x) => x);
    const groups = new Map();                 // one expression over several columns is one step
    c.rows.forEach((r) => { const k = JSON.stringify([r.level, r.object, r.column, r.kind, r.code, r.file, r.line]); (groups.get(k) || groups.set(k, []).get(k)).push(r); });
    const steps = [...groups.values()].map((rs) => {
      const r = rs[0], open = rs.some((x) => x.source === "?" || x.open);
      const notes = [...new Set(rs.map((x) => x.note).filter((x) => x))];
      const src = (x) => el("li", {}, el("strong", {}, x.source === "?" ? "not certain" : x.source ? x.source + "." + x.source_column : "no column"),
        x.role && x.role !== "value" ? el("span", { class: "tr-tag" }, "used in: " + x.role) : null, x.origin ? el("span", { class: "tr-tag end" }, "first source") : null);
      return el("li", { class: open ? "ask" : rs.every((x) => x.origin) ? "end" : null, style: "--l:" + r.level },
        el("p", {}, el("span", { class: "muted" }, "Level " + r.level + ": "), el("strong", {}, r.object + "." + r.column), " ", el("span", { class: "tr-tag" + (r.kind === "not certain" ? " ask" : "") }, r.kind), " from"),
        el("ul", { class: "tr-src" }, rs.map(src)),
        r.code && r.kind !== "copied" ? el("pre", {}, el("code", {}, r.code)) : null,
        notes.map((t) => el("p", {}, t[0].toUpperCase() + t.slice(1) + ".")),
        el("p", { class: "where" }, place(r)));
    });
    put("tr-way", el("h3", {}, o.name + "." + c.name),
      el("p", { class: "tr-first" }, from.length ? "First comes from: " : c.certain ? "It is made in the code and reads no column." : "No first source is certain.", from.map((x, i) => [i ? ", " : "", el("code", {}, x)]).flat(), c.certain || !from.length ? "" : " A part of it is not certain."),
      el("ol", { class: "tr-steps" }, steps.slice(0, SHOWN)), steps.length > SHOWN ? el("p", {}, "And " + (steps.length - SHOWN) + " more steps, in the download.") : null);
  }
  function notRead(a) {
    if (!a.not_read.length) { put("tr-not", el("p", {}, "Everything in the files was read.")); return; }
    const row = (p) => el("li", {}, el("strong", {}, p.what), ": " + p.why + ". ", p.fix, " ", el("span", { class: "muted" }, "(" + place(p) + ")"));
    const all = a.not_read, ul = el("ul", { class: "tr-not" }, all.slice(0, 12).map(row));
    const more = all.length > 12 ? button("Show all " + all.length, () => { ul.append(...all.slice(12, 1000).map(row)); more.remove(); ul.children[12].tabIndex = -1; ul.children[12].focus(); }) : null;
    put("tr-not", ul, more, all.length > 1000 ? el("p", { class: "muted" }, "The download has the rest.") : null);
  }
  function table(id, heads, rows, none) {
    if (!rows.length) { put(id, el("p", {}, none)); return; }
    put(id, el("div", { class: "table-wrap", tabindex: "0", role: "group", "aria-label": "Table, scrolls sideways" }, el("table", {}, el("thead", {}, el("tr", {}, heads.map((h) => el("th", { scope: "col" }, h || el("span", { class: "visually-hidden" }, "Order"))))),
      el("tbody", {}, rows.slice(0, 500).map((r) => el("tr", {}, r.map((c) => el("td", {}, c))))))), rows.length > 500 ? el("p", { class: "muted" }, "And " + (rows.length - 500) + " more, in the download.") : null);
  }

  // ---------------------------------------------------------------- taking it away
  async function xlsx() {
    if (state.busy || !state.a) return;
    $("tr-took").textContent = "Making the file.";
    const d = await ask("take");
    if (!d.ok || !d.result) { $("tr-took").textContent = "The file could not be made. Trace the columns again."; return; }
    const b = Uint8Array.from(atob(d.result), (c) => c.charCodeAt(0));
    const url = URL.createObjectURL(new Blob([b], { type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" }));
    const l = el("a", { href: url, download: "column-mapping.xlsx" });
    document.body.append(l); l.click(); l.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
    $("tr-took").textContent = "Downloaded: column-mapping.xlsx.";
  }
  async function copy(text, said) {
    let ok = false;
    try { await navigator.clipboard.writeText(text); ok = true; } catch (e) {
      const t = el("textarea", { class: "visually-hidden" }); t.value = text; document.body.append(t); t.select();
      try { ok = document.execCommand("copy"); } catch (x) { ok = false; }
      t.remove();
    }
    said(ok ? "Copied." : "The browser did not allow the copy.");
  }

  // ---------------------------------------------------------------- the page
  $("tr-files").addEventListener("change", async (e) => { const fs = [...e.target.files].map((f) => ({ file: f, path: f.webkitRelativePath })); e.target.value = ""; await take(fs); });
  const drop = $("tr-drop");
  ["dragenter", "dragover"].forEach((t) => drop.addEventListener(t, (e) => { e.preventDefault(); drop.classList.add("over"); }));
  ["dragleave", "drop"].forEach((t) => drop.addEventListener(t, (e) => { e.preventDefault(); drop.classList.remove("over"); }));
  drop.addEventListener("drop", async (e) => {
    const entries = [...e.dataTransfer.items].map((i) => i.webkitGetAsEntry && i.webkitGetAsEntry()).filter(Boolean), plain = [...e.dataTransfer.files], out = [];
    try { for (const x of entries) await walk(x, "", out); } catch (x) { wrong("A folder could not be read. Choose the files instead."); }
    take(entries.length ? out : plain.map((f) => ({ file: f, path: "" })));
  });
  $("tr-run").addEventListener("click", () => run(false));
  $("tr-stop").addEventListener("click", () => { stopWorker({ ok: true, stopped: true }); $("tr-run").focus(); });
  $("tr-clear").addEventListener("click", () => {
    state.run++; stopWorker({ ok: true, stopped: true }); busy(false);
    state.files = []; state.same = []; state.a = null; $("tr-paste").value = ""; $("tr-columns").value = "";
    ["tr-ask", "tr-object", "tr-cols", "tr-way", "tr-not", "tr-order", "tr-conds"].forEach((i) => put(i));
    $("tr-says").textContent = ""; $("tr-out").hidden = true; list(); wrong(""); status("Everything is cleared."); $("tr-files").focus();
  });
  $("tr-example").addEventListener("click", () => {
    state.files = JSON.parse($("tr-example-files").textContent); $("tr-paste").value = ""; $("tr-columns").value = ""; list(); run(false);
  });
  $("tr-object").addEventListener("change", (e) => { $("tr-find").value = ""; choose(Number(e.target.value)); });
  $("tr-find").addEventListener("input", columns);
  $("tr-xlsx").addEventListener("click", xlsx);
  $("tr-text").addEventListener("click", () => copy(state.a.text, (t) => { $("tr-took").textContent = t; }));
})();
