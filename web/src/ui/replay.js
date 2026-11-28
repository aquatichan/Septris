import { VERDICT } from "../data.js";

const names = {septris:"Septris", random:"Random reviewer", sirs:"SIRS"};
export function picksUpTo(shift, policy, hour, reveal = false) {
  return shift.slots.filter(s => s.hour <= hour && s[policy]).map(s => ({
    bed:s[policy].bed, clock:s.clock, wardSlot:s.ward_slot, ...(reveal ? { verdict:s[policy].class } : {})
  }));
}

export function mountReplay(root, { replay, data, onSelectBed }) {
  let hour = 0, variant = "typical", timer;
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  function pause() { clearInterval(timer); timer = null; }
  function step() { hour = Math.min(hour + 1, replay.hours-1); if (hour === replay.hours-1) pause(); draw(); }
  function draw() {
    const shift = replay.shifts[variant], end = hour === replay.hours-1;
    const full = data.results[replay.k][replay.test];
    root.innerHTML = `<article class="ed"><header><h1>Shift replay</h1><p>Hospital ${replay.test} · shift ${shift.shift_id} · ${replay.k} reviews per shift</p></header>
      <label>Shift <select data-variant>${Object.keys(replay.shifts).map(n => `<option ${n === variant ? "selected" : ""}>${n}</option>`).join("")}</select></label>
      <p class="small">${replay.rule}</p>
      <div class="row"><button class="btn" data-play ${end || reduced.matches ? "disabled" : ""}>${timer ? "Pause" : "Play"}</button>
      <button class="btn" data-step ${end ? "disabled" : ""}>Step</button><button class="btn" data-restart>Restart</button>
      <output>Hour ${hour+1} of ${replay.hours}</output></div>
      <div class="replay-columns">${Object.entries(names).map(([key,label]) => `<section><h2>${label}</h2>
        <ol>${picksUpTo(shift,key,hour,end).map(p => `<li><button class="btn" data-slot="${p.wardSlot}" data-bed="${p.bed}">${p.clock} · Bed ${p.bed}</button>
        ${end ? VERDICT[p.verdict].icon + " " + VERDICT[p.verdict].head : ""}</li>`).join("")}</ol>
        ${end ? `<p>Caught early: <b>${shift.totals[key].early6}</b> · false alarms: ${shift.totals[key].false}</p>` : ""}</section>`).join("")}</div>
      ${end ? `<p>One shift is a single example. Across all test admission orders at ${replay.k} reviews per shift, Septris caught ${full.septris.caught}% early, random ${full.random.caught}% and SIRS ${full.sirs.caught}%.</p>` : ""}
      <small>Prototype. Not medical advice.</small></article>`;
  }
  root.onchange = e => { if (e.target.matches("[data-variant]")) { pause(); variant = e.target.value; hour = 0; draw(); } };
  root.onclick = e => {
    const b = e.target.closest("button");
    if (!b) return;
    if (b.hasAttribute("data-bed")) { pause(); onSelectBed(+b.dataset.slot,+b.dataset.bed, hour === replay.hours-1); return; }
    if (b.hasAttribute("data-restart")) { pause(); hour = 0; }
    if (b.hasAttribute("data-step")) { pause(); step(); }
    if (b.hasAttribute("data-play")) { if (timer) pause(); else if (!reduced.matches) timer = setInterval(step,1500); }
    draw();
  };
  function motionChanged() { pause(); draw(); }
  reduced.addEventListener("change",motionChanged);
  draw();
  return () => { pause(); reduced.removeEventListener("change",motionChanged); root.onclick = root.onchange = null; };
}
