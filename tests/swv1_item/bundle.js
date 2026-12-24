// SWV1: bundles harness.tsx (the item's Clean up tab) into the folder given, as workload/scripts/e2e/bundle.js does.
const fs = require("fs");
const path = require("path");
const HERE = __dirname;
const MODULES = path.resolve(HERE, "../../workload/Workload/node_modules");
const esbuild = require(path.join(MODULES, "esbuild"));
const sass = require(path.join(MODULES, "sass"));

async function bundle(out) {
  fs.mkdirSync(out, { recursive: true });
  await esbuild.build({
    entryPoints: { harness: path.join(HERE, "harness.tsx") },
    bundle: true, outdir: out, format: "iife", platform: "browser", target: "es2019", jsx: "transform",
    nodePaths: [MODULES], sourcemap: false,
    define: { "process.env.NODE_ENV": '"production"', "process.env.LOG_LEVEL": '""' },
    loader: { ".svg": "dataurl", ".png": "dataurl", ".json": "json" },
    plugins: [{ name: "scss", setup(b) { b.onLoad({ filter: /\.scss$/ }, (a) => ({ contents: sass.compile(a.path, { loadPaths: [path.dirname(a.path), MODULES] }).css, loader: "css" })); } }],
    logLevel: "warning",
  });
  fs.copyFileSync(path.join(HERE, "index.html"), path.join(out, "index.html"));
}
module.exports = { bundle };
if (require.main === module) bundle(process.argv[2]).then(() => console.log("bundled"));
