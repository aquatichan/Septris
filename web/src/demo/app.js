// Septris replay + try-a-case page (demo.html). Every number shown comes from
// data/demo.json, data/demo_model.json or data/eval_summary.json, all written by
// scripts/27_demo_export.py, or from the browser model in ./model.js.
import { scoreCase } from "./model.js";

const $ = id => document.getElementById(id);
const pct = (x, d = 1) => (x === null || x === undefined || Number.isNaN(x) ? "–" : `${(100 * x).toFixed(d)}%`);
const num = (x, d = 1) => (x === null || x === undefined ? "–" : Number(x).toFixed(d));
const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

const state = { pt: 0, hour: 0, timer: null, tryPt: 0, tryHour: 0, tryRaw: null, evalH: "A" };
let demo, model, evals;

async function load() {
  const get = p => fetch(p).then(r => { if (!r.ok) throw new Error(p); return r.json(); });
  [demo, model, evals] = await Promise.all([get("data/demo.json"), get("data/demo_model.json"), get("data/eval_summary.json")]);
  $("loading").hidden = true;
  $("wts").textContent = `${Math.round(100 * demo.blend_weights.alpha_lgbm)}% LightGBM + ${Math.round(100 * demo.blend_weights.alpha_gru)}% GRU`;
  buildPatientList();
  selectPatient(0);
  buildTry();
  renderEval();
  const tab = location.hash.slice(1);
  showTab(["replay", "try", "eval"].includes(tab) ? tab : "replay");
}

// ---------------- tabs ----------------
function showTab(name) {
  document.querySelectorAll(".tab").forEach(b => {
    const on = b.dataset.tab === name;
    b.classList.toggle("on", on);
    b.setAttribute("aria-selected", on);
  });
  document.querySelectorAll(".pane").forEach(p => { p.hidden = p.id !== name; });
  if (name !== "replay") stop();
  history.replaceState(null, "", `#${name}`);
  scrollTo(0, 0);
}
document.querySelectorAll(".tab").forEach(b => b.addEventListener("click", () => showTab(b.dataset.tab)));
addEventListener("hashchange", () => { const t = location.hash.slice(1); if (demo && ["replay", "try", "eval"].includes(t)) showTab(t); });

// ---------------- replay ----------------
const KIND = { sepsis: ["Sepsis develops", "bad"], false_alarm: ["No sepsis", "grey"], stable: ["No sepsis", "good"] };

function outcome(p) {
  const caught = p.onset_hour !== null && p.alerts.some(a => a < p.onset_hour);
  if (p.onset_hour === null) return p.alerts.length ? ["False alarm", "grey"] : ["Correctly quiet", "good"];
  if (!caught) return ["Missed before onset", "bad"];
  const lead = p.onset_hour - p.alerts.find(a => a < p.onset_hour);
  return [`Alert ${lead} h before onset`, "good"];
}

function buildPatientList() {
  $("patientList").innerHTML = demo.patients.map((p, i) => {
    const [o, c] = outcome(p);
    return `<button class="pcard" role="listitem" data-i="${i}">
      <span class="ptitle">${esc(p.title)}</span>
      <span class="muted small">${p.age} y, ${p.sex ? "man" : "woman"} · ${p.hours} h · ${KIND[p.kind][0]}</span>
      <span class="tag ${c}">${esc(o)}</span></button>`;
  }).join("");
  document.querySelectorAll(".pcard").forEach(b => b.addEventListener("click", () => selectPatient(+b.dataset.i)));
}

function selectPatient(i) {
  stop();
  state.pt = i;
  const p = demo.patients[i];
  document.querySelectorAll(".pcard").forEach(b => b.classList.toggle("on", +b.dataset.i === i));
  $("ptTitle").textContent = `${p.title} (synthetic)`;
  $("ptStory").textContent = p.story;
  $("hour").max = p.hours - 1;
  setHour(p.hours - 1);   // open on the whole stay; Play replays from hour 0
}

function setHour(h) {
  const p = demo.patients[state.pt];
  state.hour = Math.max(0, Math.min(p.hours - 1, h));
  $("hour").value = state.hour;
  $("hourNow").textContent = state.hour;
  const r = p.septris[state.hour];
  $("riskNow").textContent = pct(r);
  const alerting = r >= demo.septris_threshold;
  const fired = p.alerts.includes(state.hour);
  const snoozed = p.alerts.some(a => a < state.hour && state.hour < a + demo.snooze_hours);
  const pill = $("alertNow");
  pill.textContent = fired ? "ALERT fires" : alerting ? (snoozed ? "Above threshold (snoozed)" : "Above threshold") : "Below threshold";
  pill.className = `pill ${fired ? "bad" : alerting ? "warn" : "ok"}`;
  drawChart(p);
  drawVitals(p);
  drawLabs(p);
  drawDrivers($("drivers"), p.shap[state.hour]);
}

function drawChart(p) {
  const svg = $("chart");
  const W = svg.clientWidth || 640, H = svg.clientHeight || 220;
  const m = { l: 50, r: 10, t: 10, b: 26 };
  const top = Math.max(0.05, demo.septris_threshold * 1.6, ...p.septris, ...p.lgbm) * 1.1;
  const x = h => m.l + (W - m.l - m.r) * h / Math.max(1, p.hours - 1);
  const y = v => m.t + (H - m.t - m.b) * (1 - v / top);
  const line = arr => arr.slice(0, state.hour + 1).map((v, h) => `${h ? "L" : "M"}${x(h).toFixed(1)},${y(v).toFixed(1)}`).join("");
  const ticks = [0, top / 2, top].map(v => `<text x="${m.l - 6}" y="${y(v) + 4}" text-anchor="end">${pct(v, 1)}</text>
    <line x1="${m.l}" x2="${W - m.r}" y1="${y(v)}" y2="${y(v)}" class="grid"/>`).join("");
  const hticks = Array.from({ length: Math.floor((p.hours - 1) / 6) + 1 }, (_, k) => k * 6)
    .map(h => `<text x="${x(h)}" y="${H - 8}" text-anchor="middle">${h} h</text>`).join("");
  const alerts = p.alerts.filter(a => a <= state.hour)
    .map(a => `<path d="M${x(a)},${y(p.septris[a]) - 14}l-6,-10h12z" class="alertmk"><title>Alert at hour ${a}</title></path>`).join("");
  const onset = p.onset_hour !== null ? `<line x1="${x(p.onset_hour)}" x2="${x(p.onset_hour)}" y1="${m.t}" y2="${H - m.b}" class="onset"/>
     <text x="${x(p.onset_hour) - 4}" y="${m.t + 12}" text-anchor="end" class="onsettxt">onset</text>` : "";
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.innerHTML = `${ticks}${hticks}
    <line x1="${m.l}" x2="${W - m.r}" y1="${y(demo.septris_threshold)}" y2="${y(demo.septris_threshold)}" class="thr"/>
    ${onset}
    <path d="${line(p.lgbm)}" class="lgbm"/><path d="${line(p.septris)}" class="septris"/>
    <circle cx="${x(state.hour)}" cy="${y(p.septris[state.hour])}" r="4" class="now"/>${alerts}`;
}

const VITAL_SHOW = ["HR", "MAP", "Resp", "Temp", "O2Sat"];
function lastSeen(arr, h) {
  for (let t = h; t >= 0; t--) if (arr[t] !== null) return [arr[t], h - t];
  return [null, null];
}

function spark(arr, h) {
  const vals = arr.slice(0, h + 1).map((v, i) => [i, v]).filter(([, v]) => v !== null);
  const all = arr.filter(v => v !== null);
  if (!vals.length) return "";
  const lo = Math.min(...all), hi = Math.max(...all), n = arr.length - 1 || 1;
  const pts = vals.map(([i, v]) => `${(100 * i / n).toFixed(1)},${(28 - 24 * (v - lo) / ((hi - lo) || 1)).toFixed(1)}`).join(" ");
  return `<svg viewBox="0 0 100 30" preserveAspectRatio="none" class="spark"><polyline points="${pts}"/></svg>`;
}

function drawVitals(p) {
  $("vitals").innerHTML = VITAL_SHOW.map(v => {
    const [val] = lastSeen(p.raw[v], state.hour);
    return `<div class="vital"><span class="muted small">${esc(demo.labels[v])}</span>
      <span class="vval">${val === null ? "–" : val} <small class="muted">${esc(demo.units[v] || "")}</small></span>${spark(p.raw[v], state.hour)}</div>`;
  }).join("");
}

function drawLabs(p) {
  const shown = demo.labs.filter(v => p.raw[v].some(x => x !== null));
  $("labs").innerHTML = shown.map(v => {
    const [val, ago] = lastSeen(p.raw[v], state.hour);
    return `<span class="lab ${ago === 0 ? "fresh" : ""}"><span class="muted">${esc(demo.labels[v])}</span>
      ${val === null ? "<span class='muted'>not yet</span>" : `<b>${val}</b> <small class="muted">${ago === 0 ? "now" : `${ago} h ago`}</small>`}</span>`;
  }).join("") || "<span class='muted small'>No labs drawn.</span>";
}

function drawDrivers(el, g, base) {
  const items = g.map((v, i) => [demo.groups[i], v - (base ? base[i] : 0)]).filter(([, v]) => Math.abs(v) > 1e-4);
  const up = items.filter(([, v]) => v > 0).sort((a, b) => b[1] - a[1]).slice(0, 5);
  const down = items.filter(([, v]) => v < 0).sort((a, b) => a[1] - b[1]).slice(0, 5);
  const max = Math.max(0.05, ...[...up, ...down].map(([, v]) => Math.abs(v)));
  const bar = ([name, v]) => `<div class="drv"><span class="dname">${esc(name)}</span>
    <span class="dbar ${v > 0 ? "up" : "down"}" style="width:${(100 * Math.abs(v) / max).toFixed(1)}%"></span>
    <span class="dval">${v > 0 ? "+" : "−"}${Math.abs(v).toFixed(2)}</span></div>`;
  el.innerHTML = `<h3 class="eyebrow">${base ? "Pushed up by your changes" : "Pushing risk up"}</h3>${up.map(bar).join("") || "<p class='muted small'>Nothing.</p>"}
    <h3 class="eyebrow">${base ? "Pushed down by your changes" : "Pushing risk down"}</h3>${down.map(bar).join("") || "<p class='muted small'>Nothing.</p>"}`;
}

function play() {
  if (state.timer) return stop();
  const p = demo.patients[state.pt];
  if (state.hour >= p.hours - 1) setHour(0);
  $("play").textContent = "❚❚ Pause";
  state.timer = setInterval(() => {
    if (state.hour >= demo.patients[state.pt].hours - 1) return stop();
    setHour(state.hour + 1);
  }, 450);
}
function stop() {
  clearInterval(state.timer);
  state.timer = null;
  $("play").textContent = "▶ Play";
}
$("play").addEventListener("click", play);
$("step").addEventListener("click", () => { stop(); setHour(state.hour + 1); });
$("hour").addEventListener("input", e => { stop(); setHour(+e.target.value); });
addEventListener("resize", () => demo && drawChart(demo.patients[state.pt]));

// ---------------- try a case ----------------
function buildTry() {
  $("tryPatient").innerHTML = demo.patients.map((p, i) => `<option value="${i}">${esc(p.title)} (synthetic)</option>`).join("");
  $("tryPatient").addEventListener("change", e => { state.tryPt = +e.target.value; resetTry(true); });
  $("tryHour").addEventListener("change", e => { state.tryHour = +e.target.value; resetTry(false); });
  $("tryReset").addEventListener("click", () => resetTry(false));
  resetTry(true);
}

function resetTry(newPatient) {
  const p = demo.patients[state.tryPt];
  $("tryHour").max = p.hours - 1;
  if (newPatient) state.tryHour = p.hours - 1;
  state.tryHour = Math.max(0, Math.min(p.hours - 1, state.tryHour || 0));
  $("tryHour").value = state.tryHour;
  state.tryRaw = structuredClone(p.raw);
  state.tryBase = scoreCase(demo, model, p, p.raw, state.tryHour);
  $("sliders").innerHTML = demo.sliders.map(s => {
    const [val, ago] = lastSeen(p.raw[s.var], state.tryHour);
    const v = val === null ? (s.min + s.max) / 2 : val;
    return `<label class="slider"><span class="sname">${esc(demo.labels[s.var])}
        <small class="muted" id="was-${s.var}">${val === null ? "not measured yet" : `last ${val}${ago ? `, ${ago} h ago` : ", this hour"}`}</small></span>
      <input type="range" data-var="${s.var}" min="${s.min}" max="${s.max}" step="${s.step}" value="${Math.min(s.max, Math.max(s.min, v))}">
      <output id="out-${s.var}">${val === null ? "–" : val}</output> <small class="muted">${esc(demo.units[s.var] || "")}</small></label>`;
  }).join("");
  document.querySelectorAll("#sliders input").forEach(inp => inp.addEventListener("input", e => {
    const v = e.target.dataset.var;
    const x = +e.target.value;
    state.tryRaw[v][state.tryHour] = x;
    $(`out-${v}`).textContent = x;
    $(`out-${v}`).classList.add("edited");
    rescoreTry();
  }));
  rescoreTry();
}

function rescoreTry() {
  const p = demo.patients[state.tryPt];
  const out = scoreCase(demo, model, p, state.tryRaw, state.tryHour);
  const base = state.tryBase;
  $("tryRisk").textContent = pct(out.risk, 2);
  const d = out.risk - base.risk;
  $("tryDelta").textContent = Math.abs(d) < 5e-5 ? `Unchanged from the record at hour ${state.tryHour}.`
    : `${d > 0 ? "Up" : "Down"} ${(100 * Math.abs(d)).toFixed(2)} percentage points from the record at hour ${state.tryHour} (${pct(base.risk, 2)}).`;
  const top = Math.max(0.1, demo.lgbm_threshold * 2.5);
  $("tryBar").style.width = `${Math.min(100, 100 * out.risk / top)}%`;
  $("tryThr").style.left = `${100 * demo.lgbm_threshold / top}%`;
  $("tryThr").title = `Alert threshold ${pct(demo.lgbm_threshold, 2)}`;
  const on = out.risk >= demo.lgbm_threshold;
  $("tryAlert").textContent = on ? `Would alert (threshold ${pct(demo.lgbm_threshold, 2)})` : `Would not alert (threshold ${pct(demo.lgbm_threshold, 2)})`;
  $("tryAlert").className = `pill ${on ? "bad" : "ok"}`;
  const edited = Math.abs(d) >= 5e-5;
  drawDrivers($("tryDrivers"), out.groups, edited ? base.groups : null);
  $("tryNote").textContent = edited
    ? "Bars show how each reading's contribution changed versus the unedited record (log-odds). Entering a value also marks it as measured this hour, which the model itself uses."
    : "Bars show each reading's TreeSHAP contribution at this hour (log-odds). Move a slider to see what changes.";
  const flat = Object.entries(demo.slider_response_points).filter(([, d]) => d < 0.005).map(([v]) => demo.labels[v]);
  $("tryFlat").textContent = flat.length
    ? `Weakness: on these synthetic patients, sweeping ${flat.join(", ")} across the whole slider range moves this score by less than 0.5 points. The model barely uses these values; it leans more on vital-sign trends and on which tests were drawn.`
    : "";
}

// ---------------- evaluation ----------------
function card(title, big, sub) {
  return `<div class="card stat"><div class="eyebrow">${title}</div><div class="big">${big}</div><div class="muted small">${sub}</div></div>`;
}
const iv = c => (c && c[0] !== null ? `${pct(c[0])}–${pct(c[1])}` : "");
const ivn = (c, d = 3) => (c && c[0] !== null ? `${num(c[0], d)}–${num(c[1], d)}` : "");

document.querySelectorAll(".seg .btn").forEach(b => b.addEventListener("click", () => {
  state.evalH = b.dataset.h;
  document.querySelectorAll(".seg .btn").forEach(x => x.classList.toggle("on", x === b));
  renderEval();
}));

function renderEval() {
  const H = state.evalH, e = evals.hospitals[H];
  const op = e.septris_at_operating_point, s2 = e.sirs_ge_2;
  const cal = e.calibration["Septris (home blend)"];
  const ur = e.useful_threshold_range[0];
  const ls = e.lead_septris, lr = e.lead_sirs;
  $("evalCards").innerHTML = [
    (() => {
      const m = e.paired_alerts.find(r => r.a === "Septris, alert-matched to SIRS >= 2");
      return card("Same alert rate as SIRS ≥ 2", `${m.sensitivity_diff > 0 ? "+" : ""}${num(100 * m.sensitivity_diff)} pts`,
        `sepsis cases caught: ${pct(m.sensitivity_a)} vs ${pct(m.sensitivity_b)} at ${num(m.alerts_per_100_patient_days_a)} vs ${num(m.alerts_per_100_patient_days_b)} alerts per 100 patient-days · paired CI ${num(100 * m.sensitivity_diff_ci[0])} to ${num(100 * m.sensitivity_diff_ci[1])} pts`);
    })(),
    card("Hourly AUROC", `${num(e.auroc.auroc, 3)}`, `95% CI ${ivn(e.auroc.auroc_ci)} · SIRS ${num(e.auroc_sirs.auroc, 3)} · ${e.patients} test patients, ${e.eligible_sepsis_patients} with sepsis`),
    card("Sensitivity at the alert threshold", pct(op.sensitivity), `CI ${iv(op.sensitivity_ci)} · SIRS ≥ 2: ${pct(s2.sensitivity)} · caught = alerted 0–12 h before onset`),
    card("Alerts per 100 patient-days", num(op.alerts_per_100_patient_days), `CI ${ivn(op.alerts_per_100_patient_days_ci, 1)} · SIRS ≥ 2: ${num(s2.alerts_per_100_patient_days)}`),
    card("Alerts per sepsis case caught", num(op.alerts_per_case_caught), `PPV ${pct(op.ppv)} · SIRS ≥ 2: ${num(s2.alerts_per_case_caught)} alerts, PPV ${pct(s2.ppv)}`),
    card("Calibration (ECE)", num(cal.ece, 4), `Brier ${num(cal.brier, 4)} · observed/expected ${num(cal.observed_to_expected, 2)}`),
    card("Useful decision thresholds", ur ? `${pct(ur[0], 1)}–${pct(ur[1], 1)}` : "none", "Net benefit above SIRS ≥ 2, alerting everyone and alerting no one (95% CI)"),
    card("Median first-alert lead time", `${num(ls.median_lead_h, 0)} h`, `IQR ${num(ls.lead_q1_h, 0)}–${num(ls.lead_q3_h, 0)} h · SIRS ≥ 2: ${num(lr.median_lead_h, 0)} h · non-sepsis patients ever alerted ${pct(ls.non_septic_share_alerted)} vs ${pct(lr.non_septic_share_alerted)}`),
  ].join("");
  const weakest = e.subgroups.filter(s => s.subgroup !== "all").sort((a, b) => a.auroc - b.auroc)[0];
  const small = e.subgroups.filter(s => s.too_small_to_trust).map(s => `${s.subgroup} (${s.eligible_sepsis_patients} cases)`);
  const labs50 = (e.robustness || []).find(r => r.condition === "drop labs 50%");
  const base = (e.robustness || []).find(r => r.condition === "baseline");
  $("fails").innerHTML = [
    `It is only a useful alarm when an alert is worth acting on at a risk of about ${ur ? pct(ur[1], 1) : "–"} or less; above that it almost never alerts and adds nothing over doing nothing.`,
    (() => {
      const o = e.paired_alerts.find(r => r.a === "Septris, validation utility");
      return `At its own alert threshold it does not catch significantly more cases than SIRS ≥ 2 (${num(100 * o.sensitivity_diff)} pts, CI ${num(100 * o.sensitivity_diff_ci[0])} to ${num(100 * o.sensitivity_diff_ci[1])}); the gain there is ${num(-o.alerts_per_100_patient_days_diff)} fewer alerts per 100 patient-days.`;
    })(),
    `Most alerts are false: ${num(op.alerts_per_case_caught)} alerts per sepsis case caught (PPV ${pct(op.ppv)}).`,
    `The first alert usually comes days early (median ${num(ls.median_lead_h, 0)} h before onset), much like SIRS (${num(lr.median_lead_h, 0)} h), so "lead time" mostly reflects early, non-specific alerts; Septris's gain is fewer false alerts (${pct(ls.non_septic_share_alerted)} vs ${pct(lr.non_septic_share_alerted)} of non-sepsis patients ever alerted).`,
    (() => {
      const home = e.paired_subgroups.find(r => r.comparison === "men minus women, home model");
      const other = e.paired_subgroups.find(r => r.comparison.startsWith("men minus women, other"));
      const sig = c => c[0] > 0 || c[1] < 0;
      return `Weakest subgroup: ${weakest.subgroup}, AUROC ${num(weakest.auroc, 3)} (${ivn(weakest.auroc_ci)}). Men minus women, paired: ${num(home.auroc_diff, 3)} (${num(home.auroc_diff_ci[0], 3)} to ${num(home.auroc_diff_ci[1], 3)}) with the home model${sig(home.auroc_diff_ci) ? "" : ", not distinguishable from zero"}; ${num(other.auroc_diff, 3)} (${num(other.auroc_diff_ci[0], 3)} to ${num(other.auroc_diff_ci[1], 3)}) with the other hospital's model${sig(other.auroc_diff_ci) ? ", a real gap" : ""}.${small.length ? ` Too small to trust: ${small.join(", ")}.` : ""}`;
    })(),
    labs50 && base ? `With half the lab results missing, ranking barely moves (AUROC ${num(base.auroc_mean, 3)} → ${num(labs50.auroc_mean, 3)}) but the alert rate shifts from ${num(base.alerts_per_100_patient_days_mean)} to ${num(labs50.alerts_per_100_patient_days_mean)} per 100 patient-days and sensitivity from ${pct(base.sensitivity_mean)} to ${pct(labs50.sensitivity_mean)}: the threshold would need re-checking at a hospital that draws labs differently.` : "",
    "Raw LightGBM and GRU outputs are badly miscalibrated; only the frozen Platt step makes the score a usable probability.",
  ].filter(Boolean).map(t => `<li>${esc(t)}</li>`).join("");
  const figs = [[`calibration_${H}`, "Calibration"], [`decision_curve_${H}`, "Decision curve"], [`lead_time_${H}`, "Lead time"],
    ["subgroups_auroc", "Subgroups"], ["robustness", "Missing and noisy data"]];
  $("figs").innerHTML = figs.map(([f, t]) => `<figure class="card"><img loading="lazy" src="assets/eval/${f}.png" alt="${t} figure"><figcaption class="muted small">${t}</figcaption></figure>`).join("");
}

load().catch(err => {
  $("loading").textContent = `Could not load the demo data (${err.message}). Serve the web/ folder over http.`;
});
