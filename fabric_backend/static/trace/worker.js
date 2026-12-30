// The page /trace's engine: Pyodide (served from /static/pyodide/), the sqlglot wheel (static/trace/README.txt) and
// fabric_backend/column_trace (served as /trace/engine.zip). Served at /trace/worker.js with a Content-Security-Policy
// whose connect-src names those paths on this host and nothing else. The files come in as text from the page, are read as
// text, and are never run; nothing is sent anywhere.
import { loadPyodide } from "/static/pyodide/pyodide.mjs";

const at = new URL(self.location.href).searchParams;
const V = at.get("v") || "";
const WHEEL = "/static/trace/" + "sqlglot-30.41.0-py3-none-any.whl";
let ready = null;

async function bytes(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error("not loaded: " + r.status);
  return new Uint8Array(await r.arrayBuffer());
}

async function boot() {
  const [py, wheel, engine] = await Promise.all([
    loadPyodide({ indexURL: "/static/pyodide/", stdout: () => {}, stderr: () => {} }), bytes(WHEEL + "?v=" + V), bytes("/trace/engine.zip?v=" + V)]);
  py.FS.writeFile("/wheel.zip", wheel);
  py.FS.writeFile("/engine.zip", engine);
  py.runPython("import json, sys, zipfile\nfor _f in ('/wheel.zip', '/engine.zip'):\n    zipfile.ZipFile(_f).extractall('/engine')\nsys.path.insert(0, '/engine')\n"
               + "from column_trace.answer import answer, take\nfrom sqlglot.dialects import tsql, spark");
  return py;
}

self.onmessage = async (event) => {
  const { id, kind, ask } = event.data || {};
  try {
    const py = await (ready = ready || boot());
    if (kind === "boot") { self.postMessage({ id, ok: true }); return; }
    if (kind === "take") { self.postMessage({ id, ok: true, result: py.runPython("take()") }); return; }
    py.globals.set("trace_ask", JSON.stringify(ask || {}));
    const said = py.runPython("_a = json.loads(trace_ask)\ntrace_ask = ''\n_s = json.dumps(answer(_a), default=str)\n_a = None\n_s");
    self.postMessage({ id, ok: true, result: JSON.parse(said) });
  } catch (e) {
    self.postMessage({ id, ok: false });
  }
};
