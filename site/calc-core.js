// Pure cost model for the agent cost calculator. No DOM access; shared by the page and the tests.
// Prices are USD per million tokens. Shares are fractions between 0 and 1.
const CalcCore = (() => {
  const clamp01 = (x) => Math.min(1, Math.max(0, Number(x) || 0));
  const num = (x) => Math.max(0, Number(x) || 0);

  // Monthly cost with a given subset of levers switched on.
  function cost(inp, on = {}) {
    const calls = num(inp.tasksPerMonth) * num(inp.callsPerTask);
    const trim = on.trim ? clamp01(inp.trimShare) : 0;
    const routed = on.route ? clamp01(inp.routeShare) : 0;
    const cached = on.cache ? clamp01(inp.cacheShare) : 0;
    const batched = on.batch ? clamp01(inp.batchShare) : 0;

    const inTok = num(inp.inputTokens) * (1 - trim);
    const outTok = num(inp.outputTokens);
    const cacheMult = clamp01(inp.cacheReadMultiplier);

    const perCall = (pIn, pOut) =>
      (inTok * (1 - cached) * num(pIn) + inTok * cached * num(pIn) * cacheMult + outTok * num(pOut)) / 1e6;

    const blended =
      (1 - routed) * perCall(inp.priceIn, inp.priceOut) + routed * perCall(inp.smallPriceIn, inp.smallPriceOut);

    return calls * blended * (1 - batched * clamp01(inp.batchDiscount));
  }

  // Levers applied in a fixed order so each one's saving is attributed once.
  const ORDER = [
    ["trim", "Context trimming"],
    ["route", "Model routing"],
    ["cache", "Prompt caching"],
    ["batch", "Batch processing"],
  ];

  function breakdown(inp) {
    const baseline = cost(inp, {});
    const on = {};
    let prev = baseline;
    const levers = ORDER.map(([key, label]) => {
      on[key] = true;
      const now = cost(inp, on);
      const saving = prev - now;
      prev = now;
      return { key, label, saving };
    });
    const optimized = prev;
    const tasks = num(inp.tasksPerMonth);
    return {
      baseline,
      optimized,
      saving: baseline - optimized,
      savingPct: baseline > 0 ? (baseline - optimized) / baseline : 0,
      perTaskBaseline: tasks > 0 ? baseline / tasks : 0,
      perTaskOptimized: tasks > 0 ? optimized / tasks : 0,
      levers,
    };
  }

  return { cost, breakdown };
})();

if (typeof module !== "undefined") module.exports = CalcCore;
