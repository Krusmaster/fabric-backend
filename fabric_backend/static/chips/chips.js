// CHK1 (15 December 2026, experimental; only while KRUSGRAPH_CHECK_CHIPS is on, check_chips.py): next-step chips in
// Onto's guided demo on /check (?example=sample&guide=1) and, once the demo has drawn the Power BI model draft (what
// would be built, made in this browser), the card "Try this on your own tables" with its link to /app.
//
// Two to four chips under the guide's Back and Next, chosen by the step on screen. A chip says its own words as the
// visitor's message, and Onto's answer is copied from what check.js has already drawn from the engine's result: the
// tables' keys and rules (#check-tables), the relationship the step marks and the engine's own step lines
// (#check-steps), the suggestion's counts (#check-suggestions), Ask Onto's answer (#check-ask-answer) and the model
// draft (#check-model). This file holds no count and no word about a key or a link of its own; a chip whose answer is
// not on the page is not shown. It reads and copies elements only (no HTML strings), and it makes no request.
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const guide = $("check-guide"), guideText = $("check-guide-text");
  if (!guide || !guideText) return;
  const body = guide.querySelector(".check-guide-body");
  const card = $("check-own");
  const still = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

  function el(tag, attrs, ...kids) {
    const n = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) if (v != null) n.setAttribute(k, v);
    for (const k of kids) if (k != null && k !== false) n.append(k);
    return n;
  }
  // a copy of something on the page, without ids (they must stay unique) and without its buttons (they would do nothing)
  function copy(node) {
    const c = node.cloneNode(true);
    if (c.nodeType !== 1) return c;
    c.removeAttribute("id");
    c.querySelectorAll("[id]").forEach((x) => x.removeAttribute("id"));
    c.querySelectorAll("button, details, .check-decide").forEach((x) => x.remove());
    return c;
  }
  const text = (node) => (node ? node.textContent.trim() : "");

  // ------------------------------------------------------------------ the chat under the guide
  const log = el("div", { class: "chk-log", id: "chk-log", role: "log", "aria-live": "polite", "aria-label": "Your questions and Onto's answers" });
  const row = el("div", { class: "chk-chips", id: "chk-chips", role: "group", "aria-label": "Next steps" });
  const chat = el("div", { class: "chk-chat", id: "chk-chat", hidden: "" }, log, row);
  body.append(chat);

  function say(label, nodes) {
    log.append(el("div", { class: "chk-msg chk-you" }, el("span", { class: "chk-who" }, "You"), el("p", null, label)),
      el("div", { class: "chk-msg chk-onto" }, el("span", { class: "chk-who" }, "Onto"), ...nodes.filter(Boolean)));
    // the row of chips in view, clear of the site's fixed "Try a demo" button (chips.css: scroll-margin-bottom); when
    // the answer is too long for both, its start instead, and the row below the window, out of the button's way
    const last = log.lastElementChild, how = still() ? "auto" : "smooth";
    if (!last || !row.scrollIntoView) return;
    row.scrollIntoView({ behavior: "auto", block: "nearest" });
    const top = last.getBoundingClientRect().top;
    if (top < 88) {
      last.scrollIntoView({ behavior: "auto", block: "start" });
      const r = row.getBoundingClientRect();
      if (r.top < window.innerHeight && r.bottom > window.innerHeight - 96) window.scrollBy({ top: r.bottom - window.innerHeight + 96, behavior: "auto" });
    } else if (how === "smooth") {
      row.scrollIntoView({ behavior: how, block: "nearest" });
    }
  }

  // ------------------------------------------------------------------ what the page already shows
  const modelPanel = () => $("check-model");
  const dryRunShown = () => !!(modelPanel() && modelPanel().querySelector("h3"));
  function stepKind() {
    if (guideText.querySelector(".check-guide-said")) return "decide";      // Accept or Reject on the suggestion
    if (guideText.querySelector(".check-kpis")) return "total";             // the two sums of the total that doubles
    if (guide.dataset.step === "1") return "map";                           // how the tables connect
    return "build";                                                          // on to Power BI or an app
  }
  // the engine's own line for one of its steps ("Keys (rules K0–K5)", "Relationships (rules R0–R4)", "validate_plan…")
  function engineStep(start) {
    const li = [...document.querySelectorAll("#check-steps .check-step")].find((x) => text(x.querySelector("strong")).startsWith(start));
    return li ? el("p", { class: "tiny" }, el("strong", null, text(li.querySelector("strong")) + ": "), text(li.querySelector(".check-step-detail"))) : null;
  }
  // the guide's sentence with a relationship in it: two <code>, the link and its target, with the rule
  const linkLine = () => [...guideText.querySelectorAll("p")].find((p) => p.querySelectorAll("code").length >= 2) || null;
  const suggestionCode = () => (stepKind() === "decide" ? guideText.querySelector("p code") : null);
  function suggestionItem() {
    const c = suggestionCode();
    if (!c) return null;
    const what = text(c);
    return [...document.querySelectorAll("#check-suggestions > li")].find((li) => text(li.querySelector(".check-finding-title")).includes(what)) || null;
  }
  const askButton = (id) => document.querySelector('#check-ask-list button[data-ask="' + id + '"]');

  // wait until `ok()` holds (the page changes while the engine drafts), at most `ms`
  function until(ok, ms) {
    return new Promise((resolve) => {
      if (ok()) { resolve(true); return; }
      const mo = new MutationObserver(() => { if (ok()) { mo.disconnect(); clearTimeout(t); resolve(true); } });
      const t = setTimeout(() => { mo.disconnect(); resolve(ok()); }, ms);
      mo.observe(document.body, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ["hidden"] });
    });
  }

  // ------------------------------------------------------------------ the chips: each answers from the page, or is not shown
  // one of Ask Onto's own questions (its words and its answer), when Ask Onto offers it for this run
  function askChip(id) {
    return {
      label: () => text(askButton(id)),
      ready: () => !!askButton(id),
      answer: async () => {
        const b = askButton(id);
        if (b.getAttribute("aria-expanded") !== "true") b.click();
        const a = $("check-ask-answer");
        return [...a.children].filter((x) => !x.classList.contains("check-ask-said")).map(copy);
      },
    };
  }
  const CHIPS = {
    keys: {
      label: () => "Check the keys",
      ready: () => !!document.querySelector("#check-tables > p"),
      answer: () => [...document.querySelectorAll("#check-tables > p")].map(copy)
        .concat([engineStep("Keys"), engineStep("validate_plan")]),
    },
    link: {
      label: () => "Explain this link",
      ready: () => stepKind() === "map" && !!linkLine(),
      answer: () => [copy(linkLine()), engineStep("Relationships"), engineStep("validate_plan")],
    },
    total: askChip("total"),
    first: askChip("first"),
    unsure: {
      label: () => { const w = text(suggestionCode()); return "Why is " + w.slice(w.indexOf(".") + 1) + " unsure?"; },
      ready: () => !!suggestionItem(),
      answer: () => [...suggestionItem().children].filter((x) => !x.classList.contains("check-finding-title") && !x.classList.contains("check-tags")).map(copy),
    },
    build: {
      label: () => "Show what would be built",
      ready: () => !!$("check-build-model") && !dryRunShown(),
      answer: async () => {
        $("check-build-model").click();
        const status = $("check-build-status");
        await until(() => dryRunShown() || /^The engine stopped/.test(text(status)), 120000);
        return [el("p", null, text(status))];
      },
    },
    model: {
      label: () => "Explain the semantic model",
      ready: () => dryRunShown() && modelPanel().querySelectorAll("h3").length > 1,
      answer: () => {
        const h = modelPanel().querySelectorAll("h3")[1], out = [el("p", null, el("strong", null, text(h)))];
        for (let n = h.nextElementSibling; n && !n.classList.contains("check-dl-status") && !n.classList.contains("ctas"); n = n.nextElementSibling) out.push(copy(n));
        return out;
      },
    },
    own: {
      label: () => "Try on my own tables",
      ready: () => dryRunShown() && !!card,
      answer: () => {
        showCard();
        setTimeout(() => { card.scrollIntoView({ behavior: still() ? "auto" : "smooth", block: "center" }); $("check-own-h").focus({ preventScroll: true }); }, 0);
        return [copy($("check-own-line"))];
      },
    },
  };
  const BY_STEP = { map: ["keys", "link"], total: ["total"], decide: ["unsure"], build: [] };
  const answered = new Set();             // chips answered at the step on screen: each answer is given once per step

  function chosen() {
    const ids = BY_STEP[stepKind()].slice();
    if (dryRunShown()) ids.push("model", "own"); else ids.push("build");
    ids.push("first");                    // Ask Onto's "What should I check first?", when a chip of the step is used up
    const open = ids.filter((id) => !answered.has(id) && CHIPS[id].ready());
    return open.filter((id) => id !== "first" || open.length <= 2).slice(0, 4);
  }

  let busy = false, drawn = "";
  function draw() {
    if (guide.hidden || !guide.dataset.step) { chat.hidden = true; return; }
    const ids = chosen();
    const labels = ids.map((id) => CHIPS[id].label());
    const sig = ids.join(",") + "|" + labels.join("|");
    chat.hidden = false;
    if (sig === drawn) return;
    drawn = sig;
    const had = row.contains(document.activeElement) ? document.activeElement.dataset.chip : null;
    row.replaceChildren(...ids.map((id, i) => {
      const b = el("button", { type: "button", class: "chk-chip", "data-chip": id }, labels[i]);
      b.addEventListener("click", () => ask(id, labels[i]));
      return b;
    }));
    row.hidden = !ids.length;
    const back = had && row.querySelector('[data-chip="' + had + '"]');
    if (back) back.focus({ preventScroll: true });
    else if (had) (row.querySelector(".chk-chip") || guide.querySelector("#check-guide-next")).focus({ preventScroll: true });
  }
  async function ask(id, label) {
    if (busy) return;
    busy = true;
    row.setAttribute("aria-busy", "true");
    answered.add(id);
    try { say(label, await CHIPS[id].answer()); } finally { busy = false; row.removeAttribute("aria-busy"); schedule(); }
  }

  // ------------------------------------------------------------------ the card, after the dry run of the guided demo
  function showCard() { if (card) card.hidden = false; }
  function syncCard() {
    if (!card) return;
    if (!dryRunShown()) card.hidden = true;
    else if (!guide.hidden) showCard();
  }

  // ------------------------------------------------------------------ follow the page
  let step = null, queued = false;
  function schedule() {
    if (queued) return;
    queued = true;
    Promise.resolve().then(() => {
      queued = false;
      if (guide.dataset.step !== step) { step = guide.dataset.step || null; log.replaceChildren(); answered.clear(); drawn = ""; }
      syncCard();
      draw();
    });
  }
  new MutationObserver(schedule).observe(guide, { attributes: true, attributeFilter: ["hidden", "data-step"] });
  new MutationObserver(schedule).observe(guideText, { childList: true });
  ["check-model", "check-tables", "check-suggestions", "check-ask-list", "check-steps"].forEach((id) => {
    const n = $(id);
    if (n) new MutationObserver(schedule).observe(n, { childList: true });
  });
  schedule();
})();
