import { beds } from "../data.js";
import { FIELDS, liteRisk, liteReasons } from "../manual.js";

export function inputsFor(data, row, lite) {
  const p = data.patients[row.p];
  if (p.manual) {
    const reading = p.record.readings.filter(r => r.hour <= row.unit_hour).at(-1);
    return { ...reading.values, Age: p.age, Male: Number(p.sex === "M") };
  }
  const values = { ...lite.typical, Age: p.age, Male: Number(p.sex === "M") };
  for (const f of FIELDS) {
    let value;
    if (f.series) value = p[f.series].slice(0, row.record_hour + 1).findLast(v => v != null);
    if (f.key === "Lactate" || f.key === "WBC") {
      value = p[f.key.toLowerCase()].findLast(([h]) => h <= row.record_hour)?.[1];
    }
    if (value != null) values[f.key] = value;
  }
  return values;
}

export function rerank(bedValues, edited, lite) {
  function rank(change) {
    return bedValues.map(({ bed, values }) => ({ bed, risk: liteRisk(lite,
      change?.bed === bed ? change.values : values) }))
      .sort((a, b) => b.risk - a.risk || a.bed - b.bed);
  }
  const previous = new Map(rank(null).map((r, i) => [r.bed, i + 1]));
  return rank(edited).map((r, i) => ({ ...r, rank: i + 1, prevRank: previous.get(r.bed) }));
}

export function mountWhatIf(root, { data, lite, bed, slot }) {
  const rows = beds(data, slot).map(r => ({ bed: r.bed, values: inputsFor(data, r, lite) }));
  const initial = rows.find(r => r.bed === bed).values;
  const values = { ...initial };
  const fields = [...FIELDS, {key:"Age", label:"Age", min:0, max:130}, {key:"Male", label:"Sex coding (female 0, male 1)", min:0, max:1}].filter(f => lite.fields.includes(f.key)).map(f => {
    const range = data.guard?.ranges[f.key];
    if (!range) return f;
    const margin = (range[1] - range[0]) / 2;
    return { ...f, min: Math.max(f.min, Math.floor(range[0]-margin)), max: Math.min(f.max, Math.ceil(range[1]+margin)) };
  });
  const mainK = data.meta.k;
  root.innerHTML = `<h3>What if the readings changed?</h3>
    <p>What-if uses the simplified in-browser model, not full Septris. Test AUROC: ${lite.auroc.lite_test} (simplified), ${lite.auroc.septris_test} (full).</p>
    <p>Historical readings missing from the chart use typical training values. Equal scores are ordered by bed number. This experiment leaves the ward queue unchanged.</p>
    <div class="fgrid">${fields.map(f => `<label>${f.label}<input type="number" data-key="${f.key}" min="${f.min}" max="${f.max}" step="${f.key === "Male" ? 1 : "any"}" value="${initial[f.key] ?? ""}">
      <input type="range" aria-label="Adjust ${f.label}" data-key="${f.key}" min="${f.min}" max="${f.max}" step="${f.step ?? 1}" value="${initial[f.key] ?? lite.typical[f.key]}"></label>`).join("")}</div>
    <label>Review budget <input type="range" data-budget min="1" max="10" value="${mainK}"><output></output></label>
    <button type="button" class="btn" data-reset>Reset</button><div aria-live="polite" data-result></div>`;
  const budget = root.querySelector("[data-budget]");
  const result = root.querySelector("[data-result]");
  function draw() {
    const k = Number(budget.value);
    root.querySelector("output").textContent = k;
    const ranked = rerank(rows, { bed, values }, lite);
    const edited = ranked.find(r => r.bed === bed);
    const reasons = liteReasons(lite, values);
    result.innerHTML = `<p><b>Why now · Bed ${bed} · rank ${edited.prevRank} → ${edited.rank}</b> — ${reasons.join(", ") || "No individual reading raises this score."}</p>
      <ol>${ranked.slice(0, Math.max(k, mainK)).map(r => {
        const delta = r.prevRank - r.rank;
        return `<li>Bed ${r.bed} · ${r.risk} · ${delta ? (delta > 0 ? "▲" : "▼") + Math.abs(delta) : "steady"} ${r.rank <= k ? "· review" : ""}</li>`;
      }).join("")}</ol>`;
  }
  root.oninput = e => {
    const key = e.target.dataset.key;
    if (key) {
      if (e.target.validity.badInput || !e.target.checkValidity()) { result.textContent = e.target.validationMessage; return; }
      values[key] = e.target.value === "" ? null : Number(e.target.value);
      for (const input of root.querySelectorAll(`[data-key="${key}"]`)) if (input !== e.target && values[key] != null) input.value = values[key];
    }
    if (root.querySelector("input:invalid")) { result.textContent = "Correct the highlighted reading."; return; }
    draw();
  };
  root.querySelector("[data-reset]").onclick = () => mountWhatIf(root, { data, lite, bed, slot });
  draw();
}
