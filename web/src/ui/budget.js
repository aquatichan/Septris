// Full sweep from scripts/20_budget_sweep.py; published budgets from scripts/13_web_export.py.
export function publishedBudget(results) {
  const budget = { source: "published" };
  for (const [k, groups] of Object.entries(results))
    for (const [hospital, policies] of Object.entries(groups)) (budget[hospital] ??= {})[k] = policies;
  return budget;
}

export function series(budget, hospital, modelFrom) {
  const policies = [modelFrom === "other" ? "septris_new_hospital" : "septris", "random", "sirs"];
  return policies.map((policy, i) => ({ label: ["Septris", "Random reviewer", "SIRS"][i],
    color: ["var(--accent, #2e9c88)", "#a878c7", "#c88a37"][i],
    points: Object.entries(budget[hospital]).sort(([a],[b]) => a-b)
      .map(([k, row]) => ({ k: Number(k), estimate: row[policy] })) }));
}

function chart(lines, ks, selected) {
  const right = 464, left = 38, top = 12, bottom = 148;
  const max = Math.ceil(Math.max(...lines.flatMap(l => l.points.map(p => p.estimate?.hi ?? 0))) / 10) * 10;
  const x = k => left + (right-left) * (k-ks[0]) / (ks.at(-1)-ks[0]);
  const y = value => bottom - (bottom-top) * value/max;
  const coordinates = (points, field) => points.map(p => x(p.k) + "," + y(p.estimate[field])).join(" ");
  return `<svg viewBox="0 0 490 180" role="img" aria-label="Percentage caught early across review budgets. Shading shows 95% intervals.">
    ${[0,max/2,max].map(t => `<text x="0" y="${y(t)+4}" fill="currentColor">${t}%</text><path d="M${left} ${y(t)}H${right}" stroke="currentColor" opacity=".2"/>`).join("")}
    <path d="M${x(selected)} ${top}V${bottom}" stroke="currentColor" stroke-dasharray="3 4"/>
    ${lines.map(l => {
      const pts = l.points.filter(p => p.estimate);
      return `<polygon points="${coordinates(pts,"lo")} ${coordinates([...pts].reverse(),"hi")}" fill="${l.color}" opacity=".16"/>
        <polyline points="${coordinates(pts,"caught")}" fill="none" stroke="${l.color}" stroke-width="2"/>
        ${pts.map(p => `<circle cx="${x(p.k)}" cy="${y(p.estimate.caught)}" r="3" fill="${l.color}"/>`).join("")}`;
    }).join("")}
    ${ks.map(k => `<text x="${x(k)}" y="171" fill="currentColor" text-anchor="middle">${k}</text>`).join("")}</svg>`;
}

export function mountBudget(root, { budget, mainK, selection }) {
  const ks = Object.keys(budget.A).map(Number).sort((a,b) => a-b);
  const offset = ks.every((k,i) => k === i + ks[0]) ? ks[0] : 0;
  root.innerHTML = `<h2>Review budget</h2>
    <p>Five reviews per shift (k = 5) is the main budget. Three (k = 3) was pre-registered.</p>
    <div class="row"><label>Test hospital <select data-h><option>A</option><option>B</option></select></label>
    <label>Model trained at <select data-model><option value="home">Same hospital</option><option value="other">Other hospital</option></select></label></div>
    <label>Reviews per shift: <output></output><input data-index type="range" min="${offset}" max="${offset+ks.length-1}" step="1"></label>
    <div data-plot></div><div aria-live="polite" data-estimates></div>
    <p class="small">${budget.source === "published" ? "Only previously published budgets are shown. Missing estimates were not reported." : `The 95% intervals are estimates from ${budget.n_boot} patient-level bootstrap resamples, the same count as the published evaluation. Small differences between intervals can reflect sampling variability.`} More review slots generally increase catches across methods. Compare their gap at the same budget.</p>`;
  const slider = root.querySelector("[data-index]");
  const hospital = root.querySelector("[data-h]"), model = root.querySelector("[data-model]");
  slider.value = offset + ks.indexOf(selection.k ?? mainK);
  hospital.value = selection.hospital ?? "A";
  model.value = selection.model ?? "home";
  function draw() {
    const k = ks[Number(slider.value)-offset], h = hospital.value;
    Object.assign(selection, { k, hospital:h, model:model.value });
    const lines = series(budget, h, model.value);
    root.querySelector("output").textContent = k + (k === mainK ? " · our budget" : k === 3 ? " · pre-registered" : "");
    slider.setAttribute("aria-valuetext", k + " reviews per shift");
    root.querySelector("[data-plot]").innerHTML = chart(lines, ks, k);
    const at = budget[h][mainK], other = at.septris_new_hospital;
    root.querySelector("[data-estimates]").innerHTML = `<table class="res"><caption>Cases caught early · 95% interval</caption><tbody>${lines.map(l => {
      const v = l.points.find(p => p.k === k).estimate;
      return `<tr><th style="text-align:left">${l.label}</th><td>${v ? v.caught.toFixed(1) + "% (" + v.lo.toFixed(1) + "–" + v.hi.toFixed(1) + "%)" : "Unreported"}</td></tr>`;
    }).join("")}</tbody></table><p>At ${mainK} reviews per shift in Hospital ${h}, Septris trained at the other hospital caught ${other.caught}% early, compared with ${at.septris.caught}% after same-hospital training and ${at.sirs.caught}% for SIRS. ${other.lo > at.sirs.hi ? "The other-hospital interval lies above the SIRS interval." : "The other-hospital and SIRS intervals overlap."}</p>`;
  }
  root.oninput = draw;
  draw();
}
