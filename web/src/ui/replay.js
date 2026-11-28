// Side-by-side shift replay: Septris vs random reviewer vs SIRS over one 12-hour shift.
// Task: docs/tasks/01_shift_replay.md. Data: web/data/replay.json (scripts/21_replay_export.py).
// Not wired into main.js yet; add the nav link only when this works.

export async function loadReplay(url = "data/replay.json") {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`Could not load ${url} (${res.status})`);
  return res.json();
}

// Pure: picks visible at `hour` (0–11) for one policy; hindsight classes hidden until `reveal`.
export function picksUpTo(shift, policy, hour, reveal = false) {
  throw new Error("TODO");
}

// Pure: { septris: {early6, false, ...}, random: {...}, sirs: {...} } — must equal shift.totals.
export function tally(shift) {
  throw new Error("TODO");
}

// DOM: render the three columns + controls into `root`. Returns { play, pause, step, destroy }.
// Respect prefers-reduced-motion (no auto-play). Stack columns below 700px.
export function mountReplay(root, { replay, data, onSelectBed }) {
  throw new Error("TODO");
}
