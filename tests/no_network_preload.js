// NET1: no browser test reaches the network. tests/conftest.py puts this file in NODE_OPTIONS (--require), so every
// node process the tests start loads it first. When a script requires Playwright, each Chromium it launches gets two
// more switches: no host name but localhost resolves, and no proxy is used. It also starts without the *_proxy
// variables: Chromium on Linux reads them, and in a sandbox run it went through HTTPS_PROXY despite --no-proxy-server
// (behind a proxy the proxy resolves the name, so the resolver rule alone would not hold).
// Pages served by the test's own server on 127.0.0.1 or localhost load as before; a request to any other host fails
// in the browser without leaving the machine. That covers what a page asks for (the YouTube player) and Chromium's
// own background traffic (android.clients.google.com in a sandbox run), which a page.route cannot see. A script that
// answers a foreign request itself with page.route or context.route (tests/yt1_browser.js) still does: a route is
// answered before any name is resolved. What the tests assert is unchanged.
'use strict';
const Module = require('module');

const SWITCHES = [
  '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1, EXCLUDE [::1]',
  '--no-proxy-server',
];

function withoutProxy(env) {
  const out = {};
  for (const [k, v] of Object.entries(env)) if (!/_proxy$/i.test(k)) out[k] = v;
  return out;
}

function offline(browserType) {
  if (!browserType || browserType.__krusgraphOffline) return;
  for (const name of ['launch', 'launchPersistentContext', 'launchServer']) {
    const original = browserType[name];
    if (typeof original !== 'function') continue;
    browserType[name] = function (...args) {
      const at = name === 'launchPersistentContext' ? 1 : 0;            // (userDataDir, options)
      const options = { ...(args[at] || {}) };
      options.args = [...(options.args || []), ...SWITCHES];
      options.env = withoutProxy(options.env || process.env);
      args[at] = options;
      return original.apply(this, args);
    };
  }
  Object.defineProperty(browserType, '__krusgraphOffline', { value: true });
}

const load = Module._load;
Module._load = function (request, ...rest) {
  const m = load.call(this, request, ...rest);
  if (request === 'playwright' || request === 'playwright-core' || request === '@playwright/test') {
    offline(m && m.chromium);
  }
  return m;
};

module.exports = { SWITCHES };
