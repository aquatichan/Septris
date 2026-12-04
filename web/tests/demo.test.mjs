// The browser LightGBM (web/src/demo/model.js) must reproduce Python exactly:
// features, probability and TreeSHAP, for every hour of every synthetic
// patient and for edited cases. Reference: web/tests/demo_reference.json
// (scripts/27_demo_export.py). Run: node web/tests/demo.test.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { features, rawScore, sigmoid, shap, scoreCase } from "../src/demo/model.js";

const load = p => JSON.parse(readFileSync(new URL(p, import.meta.url)));
const demo = load("../data/demo.json");
const model = load("../data/demo_model.json");
const ref = load("./demo_reference.json");
const byId = Object.fromEntries(demo.patients.map(p => [p.id, p]));

let hours = 0, edited = 0, maxP = 0, maxPhi = 0;
for (const c of ref) {
  const pt = byId[c.id];
  if (c.hour === null) {
    c.lgbm_raw_prob.forEach((p, h) => {
      const x = features(demo, model, pt, pt.raw, h);
      const q = sigmoid(rawScore(model, x));
      maxP = Math.max(maxP, Math.abs(q - p));
      hours++;
    });
    continue;
  }
  const raw = structuredClone(pt.raw);
  for (const [v, val] of Object.entries(c.edits)) raw[v][c.hour] = val;
  const x = features(demo, model, pt, raw, c.hour);
  x.forEach((v, k) => assert.ok(Math.abs(v - c.features[k]) < 1e-4,
    `${c.id} h${c.hour} feature ${model.features[k]}: ${v} vs ${c.features[k]}`));
  const out = scoreCase(demo, model, pt, raw, c.hour);
  maxP = Math.max(maxP, Math.abs(out.p - c.lgbm_raw_prob));
  out.phi.forEach((v, k) => { maxPhi = Math.max(maxPhi, Math.abs(v - c.shap[k])); });
  // SHAP values add up to the model's log-odds
  const z = rawScore(model, x);
  assert.ok(Math.abs(out.phi.reduce((a, b) => a + b, 0) - z) < 1e-6);
  edited++;
}
assert.ok(maxP < 1e-6, `probability differs from Python by ${maxP}`);
assert.ok(maxPhi < 1e-5, `SHAP differs from Python by ${maxPhi}`);
// an edit must change the score
const pt = demo.patients[2], h = pt.hours - 1;
const raw = structuredClone(pt.raw);
const before = scoreCase(demo, model, pt, raw, h).risk;
raw.Lactate[h] = 6; raw.MAP[h] = 50; raw.HR[h] = 150;
assert.notEqual(scoreCase(demo, model, pt, raw, h).risk, before);
console.log(`demo model ok: ${hours} hours + ${edited} edited cases; max |dp| ${maxP.toExponential(1)}, max |dSHAP| ${maxPhi.toExponential(1)}`);
