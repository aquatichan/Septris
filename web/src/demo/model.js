// The frozen Hospital A LightGBM (Septris's LightGBM part) in the browser.
// Data: data/demo_model.json and data/demo.json, both from scripts/27_demo_export.py.
// features() rebuilds, for one hour of a patient's raw record, the same 197
// features src/features.py builds in Python (float32 rounding included);
// predict() runs the trees; shap() is exact TreeSHAP (Lundberg et al. 2018,
// algorithm 2, the method LightGBM's pred_contrib uses). web/tests/demo.test.mjs
// checks all three against Python output.

const f32 = Math.fround;
const NEVER = 999;

// Raw record -> feature vector for hour h. raw[v] is an array over hours (null = not measured).
export function features(demo, model, patient, raw, h) {
  const { variables, vitals, labs } = demo;
  const stale = v => (vitals.includes(v) ? demo.stale_hours.vital : demo.stale_hours.lab);
  const out = {};
  const cur = {}, since = {}, delta = {};
  variables.forEach((v, j) => {
    const col = raw[v];
    let last = null, lastH = null, prev = null;
    for (let t = 0; t <= h; t++) {
      if (col[t] !== null && col[t] !== undefined) { prev = last; last = col[t]; lastH = t; }
    }
    since[v] = lastH === null ? NEVER : h - lastH;
    const current = lastH !== null && since[v] <= stale(v) ? f32(last) : NaN;
    cur[v] = Number.isNaN(current) ? f32(patient.fill_current[j][h]) : current;
    if (vitals.includes(v)) {
      const d = !Number.isNaN(current) && prev !== null ? f32(last - prev) : NaN;
      delta[v] = Number.isNaN(d) ? f32(patient.fill_delta[v][h]) : d;
    }
    out[v] = cur[v];
  });
  for (const v of vitals) out[`${v}_delta`] = delta[v];
  for (const v of vitals) {
    let mn = Infinity, mx = -Infinity, sum = 0, n = 0;
    for (let t = Math.max(0, h - demo.roll_hours + 1); t <= h; t++) {
      const x = raw[v][t];
      if (x === null || x === undefined) continue;
      const y = f32(x);
      mn = Math.min(mn, y); mx = Math.max(mx, y); sum = f32(sum + y); n++;
    }
    out[`${v}_min6`] = n ? mn : cur[v];
    out[`${v}_max6`] = n ? mx : cur[v];
    out[`${v}_mean6`] = n ? f32(sum / n) : cur[v];
  }
  out.shock_index = f32(cur.HR / Math.max(cur.SBP, 1));
  out.age = f32(patient.age);
  out.sex = f32(patient.sex);
  for (const v of variables) {
    const s = since[v];
    out[`m_${v}_now`] = raw[v][h] !== null && raw[v][h] !== undefined ? 1 : 0;
    out[`m_${v}_6h`] = s < 6 ? 1 : 0;
    out[`m_${v}_24h`] = s < 24 ? 1 : 0;
    out[`m_${v}_since`] = Math.min(s, NEVER);
  }
  out.m_labs_24h = labs.filter(v => since[v] < 24).length;
  return model.features.map(name => {
    if (!(name in out)) throw new Error(`feature ${name} not built`);
    return out[name];
  });
}

function leafOf(tree, x) {
  let i = 0;
  while (tree.f[i] !== -1) i = x[tree.f[i]] <= tree.t[i] ? tree.l[i] : tree.r[i];
  return tree.v[i];
}

export const sigmoid = z => 1 / (1 + Math.exp(-z));

export function rawScore(model, x) {
  let z = 0;
  for (const t of model.trees) z += leafOf(t, x);
  return z;
}

// Calibrated probability of the LightGBM part (frozen Platt constants from ensemble_selection.json).
export function calibrated(demo, p) {
  const q = Math.min(Math.max(p, 1e-6), 1 - 1e-6);
  const { coefficient, intercept } = demo.lgbm_platt;
  return sigmoid(coefficient * Math.log(q / (1 - q)) + intercept);
}

// ---- exact TreeSHAP ----
function extend(path, depth, zf, of, fi) {
  path[depth] = { f: fi, z: zf, o: of, w: depth === 0 ? 1 : 0 };
  for (let i = depth - 1; i >= 0; i--) {
    path[i + 1].w += of * path[i].w * (i + 1) / (depth + 1);
    path[i].w = zf * path[i].w * (depth - i) / (depth + 1);
  }
}

function unwind(path, depth, k) {
  const { o, z } = path[k];
  let next = path[depth].w;
  for (let i = depth - 1; i >= 0; i--) {
    if (o !== 0) {
      const tmp = path[i].w;
      path[i].w = next * (depth + 1) / ((i + 1) * o);
      next = tmp - path[i].w * z * (depth - i) / (depth + 1);
    } else {
      path[i].w = path[i].w * (depth + 1) / (z * (depth - i));
    }
  }
  for (let i = k; i < depth; i++) { path[i].f = path[i + 1].f; path[i].z = path[i + 1].z; path[i].o = path[i + 1].o; }
}

function unwoundSum(path, depth, k) {
  const { o, z } = path[k];
  let next = path[depth].w, total = 0;
  for (let i = depth - 1; i >= 0; i--) {
    if (o !== 0) {
      const tmp = next * (depth + 1) / ((i + 1) * o);
      total += tmp;
      next = path[i].w - tmp * z * ((depth - i) / (depth + 1));
    } else if (z !== 0) {
      total += (path[i].w / z) / ((depth - i) / (depth + 1));
    }
  }
  return total;
}

function recurse(tree, x, phi, node, depth, parent, zf, of, fi) {
  const path = parent.slice(0, depth).map(e => ({ ...e }));
  extend(path, depth, zf, of, fi);
  if (tree.f[node] === -1) {
    for (let i = 1; i <= depth; i++) {
      const w = unwoundSum(path, depth, i);
      phi[path[i].f] += w * (path[i].o - path[i].z) * tree.v[node];
    }
    return;
  }
  const split = tree.f[node];
  const hot = x[split] <= tree.t[node] ? tree.l[node] : tree.r[node];
  const cold = hot === tree.l[node] ? tree.r[node] : tree.l[node];
  const cover = tree.c[node];
  let iz = 1, io = 1, k = 0;
  for (; k <= depth; k++) if (path[k].f === split) break;
  if (k !== depth + 1) {
    iz = path[k].z; io = path[k].o;
    unwind(path, depth, k);
    depth -= 1;
  }
  recurse(tree, x, phi, hot, depth + 1, path, tree.c[hot] / cover * iz, io, split);
  recurse(tree, x, phi, cold, depth + 1, path, tree.c[cold] / cover * iz, 0, split);
}

function expected(tree, node = 0) {
  if (tree.f[node] === -1) return tree.v[node];
  const c = tree.c[node];
  return (tree.c[tree.l[node]] * expected(tree, tree.l[node]) + tree.c[tree.r[node]] * expected(tree, tree.r[node])) / c;
}

// SHAP values in log-odds, one per feature, plus the base value (last entry), like pred_contrib.
export function shap(model, x) {
  const phi = new Float64Array(x.length + 1);
  for (const t of model.trees) {
    recurse(t, x, phi, 0, 0, [], 1, 1, -1);
    phi[x.length] += expected(t);
  }
  return Array.from(phi);
}

// Sum feature SHAP values into the page's clinical groups.
export function grouped(demo, model, phi) {
  const g = new Array(demo.groups.length).fill(0);
  model.groups_of_features.forEach((gi, k) => { g[gi] += phi[k]; });
  return g;
}

export function scoreCase(demo, model, patient, raw, h) {
  const x = features(demo, model, patient, raw, h);
  const phi = shap(model, x);
  const p = sigmoid(rawScore(model, x));
  return { x, p, risk: calibrated(demo, p), phi, groups: grouped(demo, model, phi) };
}
