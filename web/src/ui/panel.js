// Right-hand panel. Tabs:
//   priority  Septris's pick for this review, why, and (optionally) the outcome
//   patient   everything about one bed: status, vitals, labs, history, chart
//   queue     the full priority list of all 20 beds
//   results   how well it works on every test patient
//   model     what is inside Septris and how it was tested
//   faq       plain questions and answers
import { beds, slotAt, ordinal, VERDICT } from "../data.js";
import { bedGuard, guardText } from "../familiarity.js";
import { FIELDS } from "../manual.js";
import { drawChart, chartLegend } from "./chart.js";

const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);

function formatReason(reason) {
  const plain = reason.replaceAll("respiratory rate", "breathing rate")
    .replaceAll("oxygen given (FiO2)", "oxygen support")
    .replace(/\bMAP\b/g, "mean blood pressure");
  const reading = plain.match(/^recent (.+) readings \(latest (.+)\)$/);
  if (reading) return `<b>${esc(cap(reading[1]))}</b> · ${esc(reading[2])}`;
  const pattern = plain.match(/^a recent (.+) measurement pattern$/);
  if (pattern) return `<b>${esc(cap(pattern[1]))}</b> · recent measurement pattern`;
  return esc(cap(plain));
}
const TIER = [
  { name: "Low", cls: "low", note: "below the top 20% of ICU hours" },
  { name: "Medium", cls: "med", note: "in the top 20% of ICU hours" },
  { name: "High", cls: "high", note: "in the top 5% of ICU hours" },
];

function statusOf(r) {
  if (r.picked) return { text: "Check now", cls: "pick" };
  if (r.snoozed) return { text: `Checked ${r.hours_since_check} h ago`, cls: "snooze" };
  return { text: `${ordinal(r.rank)} in line`, cls: TIER[r.tier].cls };
}

function outcomeBlock(s) {
  const verdict = VERDICT[s.review_class];
  if (!verdict) return "";
  const lead = Math.round(s.lead_hours);
  const text = {
    early6: `Flagged ${lead} hours early`,
    early: `Flagged ${lead} hours early · short warning`,
    late: "Flagged after sepsis began",
    false: "False alarm in the review window",
    uncertain: "Sepsis present on arrival",
    manual: "No recorded outcome",
  }[s.review_class];
  const total = s.sepsis_so_far;
  const scores = [["Septris", s.sb_caught_so_far, "pick"], ["Random", s.random_caught_so_far, "snooze"]];
  return `<section class="ward-outcome ${verdict.tone}">
    <div class="ward-kicker">What happened</div>
    <strong>${verdict.icon} ${text}</strong>
    ${total ? `<details class="ward-more">
      <summary>Early catches so far</summary>
      <div class="score">${scores.map(([label, count, tone]) =>
        `<span>${label}</span><div class="bar"><i class="${tone}" style="width:${100 * count / total}%"></i></div>
          <span class="num">${count}/${total}</span>`).join("")}</div>
      <p class="small muted">Charts checked 6–12 hours before recorded sepsis.</p>
    </details>` : ""}
  </section>`;
}

export function priorityHTML(data, st) {
  const s = slotAt(data, st.slot);
  const pick = beds(data, st.slot).find(x => x.picked);
  const reasons = (s.reasons || "").split(" | ").filter(Boolean);
  if (!pick) return "<h2>No chart to check right now</h2>";
  return `
    <div class="ward-kicker">Check ${s.check} of ${data.meta.k} · ${s.clock}</div>
    <div class="ward-pick">
      <h2>Bed ${pick.bed}</h2>
      <span class="ward-score"><b>${pick.percentile}</b><small> / 100 priority</small></span>
    </div>
    <button class="btn on ward-open-chart" data-bed="${pick.bed}">Open chart <span aria-hidden="true">→</span></button>
    ${st.showKey ? outcomeBlock(s) : ""}
    <h3>Why this bed?</h3>
    ${reasons.length ? `<ul>${reasons.map(r => `<li>${formatReason(r)}</li>`).join("")}</ul>` :
      "<p>Several small changes raised its priority.</p>"}`;
}

function latest(series, hour) {
  for (let h = hour; h >= 0; h--) if (series[h] != null) return { v: series[h], ago: hour - h };
  return null;
}
function latestSparse(pairs, hour) {
  let out = null;
  for (const [h, v] of pairs) if (h <= hour) out = { v, ago: hour - h };
  return out;
}
function trend(series, hour) {
  const now = latest(series, hour), then = latest(series, Math.max(0, hour - 6));
  if (!now || !then || hour < 6) return "";
  const d = now.v - then.v;
  if (Math.abs(d) < 0.05 * Math.max(1, Math.abs(then.v))) return "steady";
  return `${d > 0 ? "▲ up" : "▼ down"} ${Math.abs(Math.round(d * 10) / 10)} in 6 h`;
}
const when = (x) => (x.ago === 0 ? "this hour" : `${x.ago} h ago`);

export function patientHTML(data, st) {
  const s = slotAt(data, st.slot);
  const bed = st.selectedBed ?? s.bed;
  const all = beds(data, st.slot);
  const r = all.find((x) => x.bed === bed);
  if (!r) return `<h2>Bed ${bed}</h2><p>This bed is empty right now.</p>`;
  const p = data.patients[r.p];
  const h = r.record_hour;
  const status = statusOf(r);
  const tier = TIER[r.tier];
  const rows = [
    ["Heart rate", latest(p.hr, h), "bpm", trend(p.hr, h)],
    ["Mean blood pressure", latest(p.map, h), "mmHg", trend(p.map, h)],
    ["Breathing rate", latest(p.resp, h), "/min", trend(p.resp, h)],
    ["Temperature", latest(p.temp, h), "°C", trend(p.temp, h)],
    ["Lactate", latestSparse(p.lactate, h), "mmol/L", ""],
    ["White blood cells", latestSparse(p.wbc, h), "×10³/µL", ""],
  ];
  if (p.manual) {
    const rd = [...p.record.readings].reverse().find((x) => x.hour <= s.unit_hour) || p.record.readings[0];
    for (const f of FIELDS.filter((x) => !x.series && !["Lactate", "WBC"].includes(x.key))) {
      const v = rd.values[f.key];
      rows.push([f.label, v === "" || v == null ? null : { v, ago: s.unit_hour - rd.hour }, f.unit, ""]);
    }
  }
  const past = p.reviews.filter((x) => x < h);
  const hist = past.length
    ? `Septris sent the nurse to check this chart ${past.length} time${past.length > 1 ? "s" : ""} before (${past.map((x) => `${h - x} h ago`).join(", ")}).`
    : "Not checked yet during this stay.";
  let why = "";
  if (r.picked) {
    const reasons = (s.reasons || "").split(" | ").filter(Boolean);
    if (reasons.length) why = `<h3>Why Septris flagged it</h3><ul>${reasons.map((x) => `<li>${formatReason(x)}</li>`).join("")}</ul>`;
  }
  const guard = bedGuard(data, r);
  let outcome = "";
  if (st.showKey) {
    let text;
    if (p.manual) text = "Entered patient · no recorded outcome.";
    else if (p.group === "uncertain_onset") text = "Sepsis was present on arrival.";
    else if (p.onset == null) text = "No sepsis recorded during this stay.";
    else {
      const d = Math.round(p.onset - h);
      if (r.picked && d >= 6 && d <= 12) text = `Caught early: sepsis was recorded ${d} hours after this chart check.`;
      else if (d > 0) text = `The record shows sepsis ${d} hours after this point.`;
      else text = `The record shows sepsis began ${-d} hours before this point.`;
    }
    outcome = `<div class="key"><div class="eyebrow">Outcome · from the patient's record</div><p class="small">${text}</p></div>`;
  }
  return `
    <div class="ward-kicker">Day ${s.day} · ${s.clock}</div>
    <h2>Bed ${bed} <span class="pill ${status.cls}">${status.text}</span></h2>
    ${p.manual ? `<div class="entered"><b>${esc(p.name)}</b> · entered by hand · stay ends in ${p.record.admit + p.record.stay - s.unit_hour} h
      <div class="row"><button class="btn" data-manual="update">Update readings</button><button class="btn ghost" data-manual="discharge">Discharge now</button></div></div>` : ""}
    <div class="facts">
      <div><span>Patient</span><b>${p.sex === "M" ? "Man" : "Woman"}, ${Math.round(p.age)}</b></div>
      <div><span>Time in ICU</span><b>${r.hours_in_icu} h</b></div>
      <div><span>Risk score</span><b>${r.percentile} of 100</b></div>
      <div><span>Risk level</span><b>${tier.name}</b></div>
    </div>
    ${guard && (guard.missing.length || guard.outside.length >= 2) ? `<p class="ward-alert">${esc(guardText(guard))}</p>` : ""}
    ${why}
    <div class="row"><button class="btn" data-action="rescore">Re-score</button><button class="btn" data-action="whatif">What if…?</button></div>
    <p data-repeat aria-live="polite"></p><section data-experiment></section>
    <h3>Stay so far</h3>
    <canvas class="chart" id="bedChart" aria-label="Chart of Bed ${bed}'s risk score, heart rate and blood pressure"></canvas>
    ${chartLegend(st.showKey)}
    ${outcome}
    <details class="ward-more">
      <summary>Readings &amp; review history</summary>
      <table class="res vit"><tbody>${rows.map(([name, x, unit, tr]) => `<tr><td>${name}</td><td class="n">${x ? `${x.v} ${unit}` : "—"}</td><td class="muted small">${x ? when(x) : ""}${tr ? ` · ${tr}` : ""}</td></tr>`).join("")}</tbody></table>
      <p class="small">${hist}</p>
    </details>
    ${p.manual ? '<p class="small muted">Entered patients use the simplified browser model.</p>' : ""}`;

}

export function drawBedChart(data, st, c = document.getElementById("bedChart")) {
  if (!c) return;
  const s = slotAt(data, st.slot);
  const bed = st.selectedBed ?? s.bed;
  const r = beds(data, st.slot).find((x) => x.bed === bed);
  if (r) drawChart(c, data.patients[r.p], r.record_hour, st.showKey);
}

export function queueHTML(data, st) {
  const s = slotAt(data, st.slot);
  const b = [...beds(data, st.slot)].sort((x, y) => (x.snoozed - y.snoozed) || (x.rank - y.rank));
  return `
    <div class="ward-kicker">Day ${s.day} · ${s.clock}</div>
    <h2>Priority queue</h2>
    <p>${b.length} occupied beds · ranked for this check</p>
    <div class="queue">${b.map((x) => {
      const stt = statusOf(x);
      const guard = bedGuard(data, x);
      const warning = guard?.missing.length ? "Missing readings" : guard?.outside.length >= 2 ? "Unfamiliar readings" : "";
      return `<button class="qrow ${x.picked ? "top" : ""}" data-bed="${x.bed}">
        <span class="rank">${x.snoozed ? "–" : x.rank}</span><b>Bed ${x.bed}</b>
        <div class="bar"><i class="${stt.cls}" style="width:${x.percentile}%"></i></div>
        <span class="num">${x.percentile}</span><span class="pill ${stt.cls}">${x.picked ? "Check now" : x.snoozed ? "Checked" : TIER[x.tier].name}</span>${warning ? `<small class="queue-warning">${warning}</small>` : ""}</button>`;
    }).join("")}</div>
    <p class="small muted">Priority updates at each check. Recently checked beds move to the bottom.</p>`;

}

// Results, How it works and Questions now live in pages.js (editorial layout).
