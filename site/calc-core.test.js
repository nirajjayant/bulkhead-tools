const test = require("node:test");
const assert = require("node:assert/strict");
const { cost, breakdown } = require("./calc-core.js");

const base = {
  tasksPerMonth: 1000, callsPerTask: 10, inputTokens: 10000, outputTokens: 1000,
  priceIn: 3, priceOut: 15, smallPriceIn: 0.3, smallPriceOut: 1.5,
  trimShare: 0.2, routeShare: 0.5, cacheShare: 0.6, cacheReadMultiplier: 0.1,
  batchShare: 0.25, batchDiscount: 0.5,
};
const close = (a, b) => assert.ok(Math.abs(a - b) < 1e-6, `${a} != ${b}`);

test("baseline matches hand calculation", () => {
  // 10,000 calls x (10k in x $3 + 1k out x $15) / 1M = 10,000 x $0.045
  close(cost(base, {}), 450);
});

test("each lever alone matches hand calculation", () => {
  close(cost(base, { trim: true }), 10000 * (8000 * 3 + 1000 * 15) / 1e6); // 390
  close(cost(base, { route: true }), 450 * 0.5 + 45 * 0.5); // 247.5
  close(cost(base, { cache: true }), 10000 * (4000 * 3 + 6000 * 0.3 + 15000) / 1e6); // 288
  close(cost(base, { batch: true }), 450 * (1 - 0.125)); // 393.75
});

test("lever savings sum to the total saving", () => {
  const b = breakdown(base);
  close(b.levers.reduce((s, l) => s + l.saving, 0), b.saving);
  close(b.baseline - b.saving, b.optimized);
  assert.ok(b.optimized < b.baseline && b.optimized > 0);
  close(b.perTaskBaseline, 0.45);
});

test("zero levers and bad input are safe", () => {
  const none = { ...base, trimShare: 0, routeShare: 0, cacheShare: 0, batchShare: 0 };
  assert.equal(breakdown(none).saving, 0);
  const junk = breakdown({ tasksPerMonth: "abc", routeShare: 7, cacheShare: -1 });
  assert.equal(junk.baseline, 0);
  assert.equal(junk.savingPct, 0);
});
