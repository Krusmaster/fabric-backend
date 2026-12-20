// APTEST1: one wait for /app's browser tests, used before every axe run and every screenshot. /app draws each new
// bubble with a short rise (app.css: app-rise, .25 s from opacity .3) and glides the page to it (scrollIntoView,
// smooth unless prefers-reduced-motion). axe-core reads the colours as drawn at that moment, so a bubble caught
// half-way reads as low contrast; a screenshot caught mid-glide shows a page between two places. settle() waits for:
// the web fonts, every finite animation and transition that is running on a drawn box (the busy dots repeat forever
// and are not waited for), and every scroll position to stay put for two frames in a row. It changes nothing.
//
// Usage: const { settle, shoot, ANSWER_MS } = require('./app_settle');
//   await settle(page);                        // throws if the page has not settled in time
//   await shoot(page, page.locator('#x'), { path });   // settle, then the screenshot
//   await page.locator('.app-dec').waitFor({ timeout: ANSWER_MS });
async function settle(page, timeoutMs = 10000) {
  const left = await page.evaluate(async (ms) => {
    const frame = () => new Promise((r) => requestAnimationFrame(() => r()));
    // an animation on a box that is not drawn (inside a closed <details>, a hidden pane) does not tick and never ends;
    // nothing reads it there, so only the drawn ones are waited for
    const drawn = (t) => !t || !t.checkVisibility || t.checkVisibility();
    const finite = () => document.getAnimations().filter((a) => a.playState === 'running' && a.effect &&
      a.effect.getComputedTiming().iterations !== Infinity && drawn(a.effect.target));
    // the page, and every box scrolled away from its start (from 1100 px the log scrolls in its own column)
    const where = () => {
      const s = document.scrollingElement || document.documentElement;
      const boxes = [...document.querySelectorAll('body *')].filter((n) => n.scrollTop || n.scrollLeft);
      return [s.scrollTop, s.scrollLeft].concat(boxes.map((n) => n.scrollTop + ':' + n.scrollLeft)).join(',');
    };
    const end = Date.now() + ms;
    if (document.fonts && document.fonts.ready) await document.fonts.ready;
    while (Date.now() < end) {
      const running = finite();
      if (running.length) {
        await Promise.race([Promise.all(running.map((a) => a.finished.catch(() => null))),
          new Promise((r) => setTimeout(r, Math.max(0, end - Date.now())))]);
        continue;
      }
      const at = where();
      await frame();
      await frame();
      if (where() === at && !finite().length) return null;
    }
    return finite().map((a) => (a.animationName || a.transitionProperty || 'animation') + ' on ' +
      ((a.effect && a.effect.target && a.effect.target.className) || '?')).join('; ') || 'the page kept scrolling';
  }, timeoutMs);
  if (left) throw new Error('the page did not settle within ' + timeoutMs + ' ms: ' + left);
}

// The longest a test waits for one answer of the hosted app (a step, a dry run, a report) to be drawn. A runner that is
// busy with other workers can take well over the 15-30 s the tests waited before (seen: Decide after 30 s, the first
// workspace after 20 s); a wait is not a claim about speed, so one budget, long enough for a busy runner, is used.
const ANSWER_MS = 60000;

// A screenshot of the page or of one locator, once the page has settled.
async function shoot(page, target, options) {
  await settle(page);
  return target.screenshot(options);
}

module.exports = { settle, shoot, ANSWER_MS };
