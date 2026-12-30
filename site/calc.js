// Wires the calculator form to CalcCore.
(() => {
  const form = document.getElementById("calc");
  const $ = (id) => document.getElementById(id);

  const usd = (n) => {
    const digits = n >= 100 ? 0 : n >= 1 ? 2 : 4;
    return n.toLocaleString("en-US", { style: "currency", currency: "USD", minimumFractionDigits: digits, maximumFractionDigits: digits });
  };

  function read() {
    const inp = {};
    form.querySelectorAll("input[name]").forEach((el) => {
      const v = parseFloat(el.value);
      inp[el.name] = "pct" in el.dataset ? (v || 0) / 100 : v || 0;
    });
    return inp;
  }

  let last = null;

  function render() {
    const r = CalcCore.breakdown(read());
    last = r;
    $("out-baseline").textContent = usd(r.baseline);
    $("out-optimized").textContent = usd(r.optimized);
    $("out-saving").textContent = `${usd(r.saving)} (${Math.round(r.savingPct * 100)}%)`;
    $("out-pt-base").textContent = usd(r.perTaskBaseline);
    $("out-pt-opt").textContent = usd(r.perTaskOptimized);
    $("out-bar").style.width = `${r.baseline > 0 ? (r.optimized / r.baseline) * 100 : 100}%`;

    const box = $("out-levers");
    box.replaceChildren(
      ...r.levers.map((l) => {
        const row = document.createElement("div");
        row.className = "kv";
        const a = document.createElement("span");
        a.textContent = l.label;
        const b = document.createElement("span");
        b.textContent = `− ${usd(l.saving)}`;
        row.append(a, b);
        return row;
      })
    );
  }

  $("copy").addEventListener("click", async (e) => {
    if (!last) return;
    const lines = [
      "Agent cost estimate",
      `Monthly spend today: ${usd(last.baseline)}`,
      `With all four levers: ${usd(last.optimized)} (saves ${usd(last.saving)}, ${Math.round(last.savingPct * 100)}%)`,
      `Cost per task: ${usd(last.perTaskBaseline)} -> ${usd(last.perTaskOptimized)}`,
      ...last.levers.map((l) => `  ${l.label}: -${usd(l.saving)}`),
    ];
    try {
      await navigator.clipboard.writeText(lines.join("\n"));
      e.target.textContent = "Copied";
    } catch {
      e.target.textContent = "Copy failed";
    }
    setTimeout(() => (e.target.textContent = "Copy summary"), 1500);
  });

  form.addEventListener("input", render);
  form.addEventListener("submit", (e) => e.preventDefault());
  render();
})();
