// api/engine.py score(): missing or stale critical inputs take priority.
export const MESSAGE = "This patient looks unlike our training data. Don't lean on this rank.";

export function familiarity(values, guard, ages = {}) {
  const missing = guard.critical.filter(k => values[k] == null || values[k] === "" ||
    (ages[k] ?? 0) > guard.freshness);
  const outside = [];
  for (const [variable, [lo, hi]] of Object.entries(guard.ranges)) {
    const value = values[variable];
    if (value != null && value !== "" && (value < lo || value > hi)) outside.push({ variable, value, lo, hi });
  }
  return { missing, outside, status: missing.length ? "insufficient_data" :
    outside.length >= 2 ? "unfamiliar_pattern" : "within_validated_range" };
}

export function guardText(result) {
  if (!result) return "Familiarity unavailable.";
  if (result.missing.length) return "Missing or stale readings: " + result.missing.join(", ") + ".";
  if (result.outside.length >= 2) return MESSAGE + " " + result.outside.map(
    x => x.variable + " " + x.value + (x.value > x.hi ? " above" : " below") + " the training range"
  ).join(", ") + ".";
  return "Within the validated range.";
}

export function bedGuard(data, row) {
  const g = data.guard;
  if (!g) return null;
  const p = data.patients[row.p];
  if (!p.manual) {
    const idx = g.ward[row.p]?.[row.record_hour];
    return g.states[idx];
  }
  const values = {}, ages = {};
  for (const r of p.record.readings) {
    const age = row.unit_hour - r.hour;
    if (age < 0) break;
    for (const [key, value] of Object.entries(r.values)) {
      if (value === "" || value == null || age > (g.vitals.includes(key) ? g.vitalStale : g.labStale)) continue;
      values[key] = value;
      ages[key] = age;
    }
  }
  return familiarity(values, g, ages);
}
