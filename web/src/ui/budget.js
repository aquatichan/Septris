// Review budget slider (1–10 reviews per shift). Task: docs/tasks/02_budget_slider.md
// Data: web/data/budget.json (scripts/20_budget_sweep.py). Not wired in yet.

export async function loadBudget(url = "data/budget.json") {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`Could not load ${url} (${res.status})`);
  return res.json();
}

// Pure: series for the chart, [{ policy, points: [{k, caught, lo, hi}] }], for test group T.
// modelFrom: "home" -> septris, "other" -> septris_new_hospital (Task 7).
export function series(budget, T = "A", modelFrom = "home") {
  throw new Error("TODO");
}

// DOM: slider (default 5, mark 5 = "our budget", 3 = "pre-registered") + chart + numbers.
export function mountBudget(root, { budget }) {
  throw new Error("TODO");
}
