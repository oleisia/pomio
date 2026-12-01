import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

function element(mode) {
  return {
    dataset: { mode },
    classList: { toggle() {} },
    setAttribute() {},
    addEventListener(event, callback) { this[event] = callback; },
  };
}

test("preferences preserve running and paused time and apply to future modes", async (context) => {
  const selectors = ["#timer-display", "#start-timer", "#pause-timer", "#reset-timer", "#current-mode", "#cycle-progress"];
  const elements = Object.fromEntries(selectors.map((selector) => [selector, element()]));
  const modes = ["focus", "shortBreak", "longBreak"].map(element);
  const indicators = Array.from({ length: 4 }, () => element());
  const previousDocument = globalThis.document;
  context.after(() => { globalThis.document = previousDocument; });
  globalThis.document = {
    querySelector: (selector) => elements[selector],
    querySelectorAll: (selector) => selector === "[data-mode]" ? modes : indicators,
  };

  let now = 0;
  let tick;
  context.mock.method(Date, "now", () => now);
  context.mock.method(globalThis, "setInterval", (callback) => { tick = callback; return 1; });
  context.mock.method(globalThis, "clearInterval", () => { tick = undefined; });
  function advance(milliseconds) {
    now += milliseconds;
    tick();
  }

  const source = readFileSync(new URL("../static/js/timer.js", import.meta.url));
  const { applyTimerPreferences } = await import(`data:text/javascript;base64,${source.toString("base64")}`);
  const display = () => elements["#timer-display"].textContent;
  const start = () => elements["#start-timer"].click();

  applyTimerPreferences({ focus_length: 2, short_break: 5, long_break: 15 });
  assert.equal(display(), "02:00");
  start();
  advance(1000);
  applyTimerPreferences({ focus_length: 3, short_break: 4, long_break: 6 });
  assert.equal(display(), "01:59");
  advance(1000);
  elements["#pause-timer"].click();
  applyTimerPreferences({ focus_length: 1, short_break: 4, long_break: 6 });
  assert.equal(display(), "01:58");
  assert.equal(tick, undefined);
  start();
  advance(1000);
  assert.equal(display(), "01:57");
  elements["#reset-timer"].click();
  assert.equal(display(), "01:00");

  for (let session = 1; session <= 4; session++) {
    modes[0].click();
    start();
    advance(60_000);
    assert.equal(display(), session === 4 ? "06:00" : "04:00");
  }
  assert.equal(elements["#cycle-progress"].textContent, "4 of 4 focus sessions completed");
  start();
  advance(6 * 60_000);
  assert.equal(display(), "01:00");
  assert.equal(elements["#cycle-progress"].textContent, "0 of 4 focus sessions completed");
});
