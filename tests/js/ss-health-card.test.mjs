// ICEPRO-HEALTH: the health card's pure helpers.
import test from "node:test";
import assert from "node:assert/strict";

globalThis.HTMLElement = class {};
globalThis.customElements = { get: () => true, define() {} };
const { duration, windowFor } = await import("../../custom_components/surveillance_station/frontend/ss-health-card.js");

test("duration", () => {
  assert.equal(duration(55), "55 s");
  assert.equal(duration(250), "4 m 10 s");
  assert.equal(duration(300), "5 m");
  assert.equal(duration(7500), "2 h 05 m");
  assert.equal(duration(97200), "1 d 3 h");
  assert.equal(duration(-3), "0 s");
});

test("windowFor", () => {
  const now = new Date(2026, 11, 5, 20, 30, 0).getTime();
  const end = Math.floor(now / 1000);
  assert.deepEqual(windowFor("3h", now), [end - 3 * 3600, end]);
  assert.deepEqual(windowFor("7d", now), [end - 7 * 86400, end]);
  assert.deepEqual(windowFor("today", now), [Math.floor(new Date(2026, 11, 5).getTime() / 1000), end]);
});
