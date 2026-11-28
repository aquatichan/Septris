// Five-step guided tour. Each step sets app state and moves the camera, so
// the 3D view and the text explain the same thing at the same time.

export function tourSteps(data, slot) {
  const s = data.slots[slot];
  return [
    {
      title: "Meet the ICU",
      text: `It’s ${s.clock}. The nurse has time for ${data.meta.k} chart checks this shift. Which bed should they check first?`,
      apply: (go) => go({ showKey: false, camera: "overview" }),
    },
    {
      title: "Septris ranks every bed",
      text: `Look at the rings on the floor. Red, yellow, and green show priority. Grey means a recent check.`,
      apply: (go) => go({ showKey: false, camera: "overview" }),
    },
    {
      title: `It points to Bed ${s.bed}`,
      text: `Follow the blue ring. Open the chart to see what stood out.`,
      apply: (go) => go({ showKey: false, camera: s.bed, tab: "priority" }),
    },
    {
      title: "Was it right?",
      text: `In the hospital record, sepsis was recorded ${Math.round(s.lead_hours)} hours after this check.`,
      apply: (go) => go({ showKey: true, camera: s.bed, tab: "patient", selectedBed: s.bed }),
    },
    {
      title: "Explore",
      text: `Tap a bed to open its chart. Move through the shift with the check buttons, or open Queue to see who is next in line.`,
      apply: (go) => go({ showKey: true, camera: "overview", tab: "priority" }),
    },
  ];
}

export function renderTour(el, steps, i, { onNext, onBack, onClose }) {
  if (i == null) {
    el.hidden = true;
    return;
  }
  const st = steps[i];
  el.hidden = false;
  el.innerHTML = `
    <div class="steps">${steps.map((_, j) => `<i class="${j <= i ? "on" : ""}"></i>`).join("")}</div>
    <div class="eyebrow" style="margin-top:8px">Guided tour · ${i + 1} of ${steps.length}</div>
    <h2>${st.title}</h2>
    <p>${st.text}</p>
    <div class="row">
      <button class="btn ghost" data-a="close">Skip tour</button>
      <span style="display:flex;gap:6px">
        <button class="btn ghost" data-a="back" ${i === 0 ? "disabled" : ""}>Back</button>
        <button class="btn on" data-a="next">${i === steps.length - 1 ? "Start exploring" : "Next"}</button>
      </span>
    </div>`;
  el.querySelector("[data-a=next]").onclick = onNext;
  el.querySelector("[data-a=back]").onclick = onBack;
  el.querySelector("[data-a=close]").onclick = onClose;
}
