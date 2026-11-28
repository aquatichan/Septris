// Entry point: load data, build the 3D unit, wire the HUD, panel, tour,
// examples and commands to the shared state.
import { loadData, beds, slotAt, shiftLabel, ordinal } from "./data.js";
import { FIELDS, EXAMPLES, loadLite, liteRisk, rebuild, admit, addReading, discharge } from "./manual.js";
import { mountReplay } from "./ui/replay.js";
import { publishedBudget, mountBudget } from "./ui/budget.js";
import { inputsFor, mountWhatIf } from "./ui/whatif.js";
import { familiarity, guardText } from "./familiarity.js";
import { state, set, subscribe } from "./store.js";
import { createWorld } from "./scene/world.js";
import { createBeds } from "./scene/beds.js";
import { createCameraRig } from "./scene/camera.js";
import { createLobby } from "./scene/lobby.js";
import { createDecor } from "./scene/decor.js";
import { createViews } from "./scene/views.js";
import { createPaper } from "./ui/paper.js";
import { createStaff } from "./scene/people.js";
import { bayPosition } from "./scene/beds.js";
import { createAudio } from "./audio.js";
import { priorityHTML, patientHTML, drawBedChart, queueHTML } from "./ui/panel.js";
import { resultsHTML, modelHTML, faqHTML } from "./ui/pages.js";
import { tourSteps, renderTour } from "./ui/tour.js";
import { parse } from "./commands.js";
import { createVoice } from "./voice.js";

const $ = (id) => document.getElementById(id);

// Where the demo starts: the clear early catch (caught 6-12 h ahead, the
// patient's first check, reasons that cite real values) that is followed by
// the most early catches over the next 15 checks (three shifts), so pressing
// Next or Play right away shows Septris at its best stretch.
function tourSlot(data) {
  const S = data.slots, W = 15;
  const early6 = S.map((s) => (s.review_class === "early6" ? 1 : 0));
  const early = S.map((s) => (s.review_class === "early" ? 1 : 0));
  const score = (i) => { let a = 0, b = 0; for (let j = i; j < Math.min(S.length, i + W); j++) { a += early6[j]; b += early[j]; } return a * 10 + b; };
  let best = null;
  S.forEach((s, i) => {
    if (s.review_class !== "early6" || s.day < 2 || s.sepsis_so_far < 1) return;
    const clear = s.lead_hours >= 6 && s.record_hour >= 12 && !data.patients[s.p].reviews.some((h) => h < s.record_hour)
      && (s.reasons || "").split(" | ").filter((r) => /\d/.test(r)).length >= 2 && data.bedsByHour.get(s.unit_hour).length >= 19;
    const v = score(i) + (clear ? 5 : 0);
    if (!best || v > best[0]) best = [v, i];
  });
  return best ? best[1] : data.examples.good[0];
}

async function main() {
  let data;
  try {
    data = await loadData();
  } catch (e) {
    $("loading").textContent = `Couldn't load the data: ${e.message}. Serve this folder over http (for example: python -m http.server).`;
    return;
  }
  const world = createWorld($("stage"));
  const rig = createCameraRig(world);
  const lobby = createLobby(world);
  createDecor(world);
  const audio = createAudio();
  window.__septris = { lobby, rig, state, audio, world };
  queueMicrotask(() => Object.assign(window.__septris, { views, paper, bedsView }));
  const bedsView = createBeds(world, (bed) => selectBed(bed), lobby);
  // first-person views; while one is on, the orbit camera moves are ignored
  const views = createViews(world, { nurse: bedsView.nurse, onChange: (m, r) => syncViews(m, r) });
  const orbitBed = rig.bed, orbitOverview = rig.overview;
  rig.bed = (b) => { if (!views.mode) orbitBed(b); };
  rig.overview = () => { if (!views.mode) orbitOverview(); };
  const toOverview = () => { views.exit(); orbitOverview(); };
  let paperFor = null;
  const paper = createPaper({ el: $("paper"), getData: () => data, getState: () => state });
  function syncViews(m, roaming) {
    $("beNurse").classList.toggle("on", !!m);
    $("viewHint").hidden = !m;
    bedsView.nurse.setFixedTime(!m || !!roaming); // natural walking pace only when you are her
    if (m && !roaming) paperFor = null; // back in the nurse: lift the current chart again
    if (!m) { $("viewHint").innerHTML = ""; paper.hide(); orbitOverview(); return; }
    $("viewHint").innerHTML = `
      <div class="fpm"><span class="fpm-title">First-person mode</span>
        <span class="fpm-state">${roaming ? "Roaming on your own" : "Following the charge nurse"}</span>
        <button data-fp="exit" class="fpm-exit">Leave <kbd>Esc</kbd></button></div>
      <div class="fpm-text">You see the ward through the charge nurse's eyes: she walks to each bed Septris picks and lifts its chart on her clipboard.
        Press <kbd>W</kbd><kbd>A</kbd><kbd>S</kbd><kbd>D</kbd> or the arrow keys (drag to look) to <b>roam freely</b>; walk up to any bed to read its chart.
        <b>Stand still for 3 seconds and you become the nurse again${roaming ? '<span id="fpCount"></span>' : ""}.</b></div>`;
  }
  $("viewHint").addEventListener("click", (e) => {
    const b = e.target.closest("[data-fp]");
    if (!b) return;
    if (b.dataset.fp === "exit") { views.exit(); set({ playing: false }); }
  });
  // countdown back to the nurse, and charts that come up as you walk past beds
  let nearBed = null;
  setInterval(() => {
    if (!views.mode || !views.roaming) { nearBed = null; return; }
    const c = $("fpCount");
    if (c) c.textContent = ` (${views.secondsToReturn()})`;
    const cam = world.camera.position;
    let best = null, bestD = 2.8;
    for (let b = 1; b <= 20; b++) {
      const p = bayPosition(b), d = Math.hypot(cam.x - p.x, cam.z - p.z);
      if (d < bestD) { best = b; bestD = d; }
    }
    if (best) { nearBed = best; paper.show(best); } // show() only re-renders when the bed or the time changed
    if (!best && nearBed) { nearBed = null; paper.hide(); }
  }, 250);
  // the chart flies in when the nurse reaches the bed, and goes away when she sets off
  setInterval(() => {
    if (views.mode !== "nurse") return;
    const s = slotAt(data, state.slot);
    const idle = bedsView.nurse.idleFor();
    if (views.roaming) return;
    if (idle > 0.6 && paperFor !== state.slot) { paperFor = state.slot; paper.show(s.bed); }
    if (idle === 0 && paper.open && paperFor !== state.slot) paper.hide();
  }, 250);
  createStaff(world, bayPosition);
  world.onDoors = () => audio.elevatorDoors();
  // the ward gets louder as the camera gets closer to it
  world.onFrame(() => {
    const c = world.camera.position;
    const d = Math.hypot(c.x - Math.max(-22, Math.min(22, c.x)), c.y - 1.6, c.z - Math.max(-11, Math.min(11, c.z)));
    audio.setProximity(Math.max(0.25, Math.min(1, 1.15 - d / 70)));
  });
  const voice = createVoice({
    onText: (t) => { $("cmdEcho").classList.remove("live"); runCommand(t, true); },
    onInterim: (t) => { const e = $("cmdEcho"); e.classList.add("live"); e.textContent = `🎙 ${t}…`; },
    onState: (s) => {
      $("mic").classList.toggle("listening", s === "listening");
      const msg = { unsupported: "Voice isn't supported in this browser. Type a command instead.",
        blocked: "Microphone access is blocked here. Type a command instead.", error: "Didn't catch that. Try again or type it." }[s];
      if (msg) $("cmdEcho").textContent = msg;
    },
  });
  const lite = await loadLite();
  const budget = await fetch("data/budget.json").then(r => r.ok ? r.json() : null).catch(() => null) ?? publishedBudget(data.results);
  const budgetSelection = {};
  new ResizeObserver(() => {
    const zoom = Number(getComputedStyle($("page")).zoom) || 1;
    $("page").style.setProperty("--page-top", ($("hud").getBoundingClientRect().bottom / zoom) + "px");
  }).observe($("hud"));
  const replay = await fetch("data/replay.json").then(r => r.ok ? r.json() : null).catch(() => null);
  document.querySelector('[data-page="replay"]').hidden = !replay;
  let closeReplay;
  data.guard = await fetch("data/familiarity.json").then(r => r.ok ? r.json() : null).catch(() => null);
  data.lite = lite;
  data.manual = [];
  const TOUR = tourSlot(data);
  const steps = tourSteps(data, TOUR);
  let resultsK = data.meta.k;
  const exampleCounter = { good: -1, miss: -1, false: -1 };

  // ---------- actions ----------
  function goSlot(i, extra = {}) {
    i = Math.max(0, Math.min(data.slots.length - 1, i));
    set({ slot: i, selectedBed: null, ...extra });
    if (state.narrate) speakPick();
  }
  function selectBed(bed) {
    set({ selectedBed: bed, tab: "patient" });
    if (views.mode) paper.show(bed); // in first person, the chart comes to you
    rig.bed(bed);
    audio.chime("select");
  }
  function goShift(delta) {
    const sh = data.slots[state.slot].shift;
    const k = data.shiftIds.indexOf(sh) + delta;
    const id = data.shiftIds[Math.max(0, Math.min(data.shiftIds.length - 1, k))];
    goSlot(data.shifts.get(id)[0], { focus: null });
  }
  function example(kind) {
    const xs = data.examples[kind];
    exampleCounter[kind] = (exampleCounter[kind] + 1) % xs.length;
    const x = xs[exampleCounter[kind]];
    const slot = typeof x === "object" ? x.slot : x;
    const focus = { kind, slot, bed: typeof x === "object" ? x.bed : data.slots[slot].bed };
    goSlot(slot, { focus, tab: "priority", showKey: true });
    rig.bed(focus.bed);
    if (kind === "miss") set({ selectedBed: focus.bed });
  }
  function speakPick() {
    const s = slotAt(data, state.slot);
    const r = (s.reasons || "").split(" | ").filter(Boolean);
    voice.say(`${s.clock}. Highest priority is bed ${s.bed}. ${r.length ? "What stood out: " + r.join(", ") + "." : ""}`);
  }
  function runCommand(text, spoken = false) {
    const a = parse(text);
    $("cmdEcho").textContent = a ? `“${text}”` : `Didn't understand “${text}”. Try “show bed 6” or “next check”.`;
    if (!a) return;
    const shiftIdx = data.shifts.get(data.slots[state.slot].shift);
    switch (a.type) {
      case "bed": if (a.bed >= 1 && a.bed <= 20) selectBed(a.bed); break;
      case "review": goSlot(state.slot + a.delta, { focus: null }); break;
      case "reviewN": goSlot(shiftIdx[Math.min(a.n, shiftIdx.length) - 1], { focus: null }); break;
      case "shift": goShift(a.delta); break;
      case "example": example(a.kind); break;
      case "overview": set({ page: "" }); toOverview(); break;
      case "page": set({ page: a.page }); break;
      case "play": set({ playing: a.on }); break;
      case "explain": speakPick(); set({ tab: "priority" }); break;
      case "key": set({ showKey: a.on }); break;
      case "tab": set({ tab: a.tab }); break;
      case "tour": set({ tourStep: 0 }); break;
      case "admit": admitFromCommand(a.details); break;
      case "firstperson": set({ page: "", tourStep: null }); if (!views.mode) $("beNurse").click(); break;
      case "leave": if (views.mode) views.exit(); else if (state.page) set({ page: "" }); break;
      case "intro": $("replayIntro").click(); break;
      case "sound": audio.start(); audio.setEnabled(a.on); syncSound(); break;
    }
    if (spoken && a.type !== "explain" && state.narrate) speakPick();
  }

  // ---------- render ----------
  function renderHud() {
    const s = slotAt(data, state.slot);
    $("clock").innerHTML = `<b>Day ${s.day} · ${s.clock}</b><small>${shiftLabel(s)}</small>`;
    const ids = data.shifts.get(s.shift);
    $("reviewChips").innerHTML = ids.map((i) => {
      const x = data.slots[i];
      return `<button class="chip ${i === state.slot ? "on" : ""}" data-slot="${i}"><b>Check ${x.check}</b>${x.clock}</button>`;
    }).join("");
    $("play").textContent = state.playing ? "❚❚ Pause" : "▶ Play";
    $("showKey").checked = state.showKey;
    $("narrate").checked = state.narrate;
  }
  function renderPanel() {
    document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("on", t.dataset.tab === state.tab));
    for (const t of ["priority", "patient", "queue"]) $(`tab-${t}`).hidden = t !== state.tab;
    if (state.tab === "priority") $("tab-priority").innerHTML = priorityHTML(data, state);
    if (state.tab === "patient") { $("tab-patient").innerHTML = patientHTML(data, state); requestAnimationFrame(() => drawBedChart(data, state)); }
    if (state.tab === "queue") $("tab-queue").innerHTML = queueHTML(data, state);
    // full-page sections
    $("page").hidden = !state.page;
    document.body.classList.toggle("paged", !!state.page);
    if (state.page !== render.lastPage) { $("page").scrollTop = 0; render.lastPage = state.page; }
    if (state.page && views.mode) { views.exit(false); syncViews(null); }
    document.querySelectorAll(".pg").forEach((b) => b.classList.toggle("on", b.dataset.page === state.page));
    if (state.page !== "replay" && closeReplay) { closeReplay(); closeReplay = null; }
    if (state.page === "replay" && !closeReplay) {
      $("pageBody").innerHTML = '<section id="replayPanel"></section>';
      closeReplay = mountReplay($("replayPanel"), { replay, data, onSelectBed: (i, bed, reveal) => {
        const historical = { ...data, overlay:null };
        const original = beds(historical, i).find(r => r.bed === bed);
        if (beds(data, i).find(r => r.bed === bed)?.p !== original.p) {
          const chart = { ...state, slot:i, selectedBed:bed, showKey:reveal };
          const dialog = document.createElement("dialog");
          dialog.className = "modalbox";
          dialog.innerHTML = '<button class="btn">Close chart</button><p>Historical ward replay</p>' + patientHTML(historical, chart);
          dialog.querySelectorAll("[data-action]").forEach(b => b.remove());
          dialog.querySelector("button").onclick = () => dialog.close();
          dialog.onclose = () => dialog.remove();
          document.body.append(dialog);
          dialog.showModal();
          drawBedChart(historical, chart, dialog.querySelector("canvas"));
          return;
        }
        goSlot(i, { page: "", playing:false, focus:null, showKey:reveal });
        selectBed(bed);
      } });
    }
    if (state.page === "results") {
      $("pageBody").innerHTML = resultsHTML(data);
      mountBudget($("budgetPanel"), { budget, mainK:data.meta.k, selection:budgetSelection });
    }
    if (state.page === "model") $("pageBody").innerHTML = modelHTML(data);
    if (state.page === "faq") $("pageBody").innerHTML = faqHTML(data);
    // running tally of early predictions
    const s = data.slots[state.slot];
    const tally = $("tally");
    tally.hidden = !state.showKey || !s.sepsis_so_far;
    tally.innerHTML = `<b>${s.sb_caught_so_far} of ${s.sepsis_so_far}</b>sepsis cases so far were flagged 6–12 hours early by Septris (random picking: ${s.random_caught_so_far}).`;
  }
  function renderNote() {
    const f = state.focus;
    const el = $("note");
    const s = slotAt(data, state.slot);
    const hit = state.showKey && (s.review_class === "early6" || s.review_class === "early");
    el.className = "note" + (hit ? " hit" : "");
    let text = "";
    if (f && f.slot === state.slot && f.kind !== "good") {
      const b = beds(data, state.slot).find((x) => x.bed === f.bed);
      text = f.kind === "false"
        ? `Example of a false alarm: Septris put Bed ${s.bed} first, but no sepsis followed. This is the most common outcome, because only about 8% of ICU patients develop sepsis.`
        : b ? `Example of a miss: the record shows Bed ${f.bed} developed sepsis ${Math.round(b.hours_to_sepsis)} hours after this point, but Septris had it ${b.rank ? `${ordinal(b.rank)} in line` : "paused because it was checked recently"}, so nobody looked in time.` : "";
      el.className = "note";
    } else if (hit && state.tourStep == null) {
      const lead = Math.round(s.lead_hours);
      text = `<b>✓ Sepsis flagged ${lead} hour${lead === 1 ? "" : "s"} early.</b> Septris sent the nurse to Bed ${s.bed} at ${s.clock}; the record shows sepsis ${lead} hour${lead === 1 ? "" : "s"} later${s.review_class === "early6" ? ", early enough to start treatment ahead of time" : ""}.`;
    }
    // the panel already celebrates an early catch, so only example notes are shown here
    const isHitOnly = hit && !(f && f.slot === state.slot && f.kind !== "good");
    el.innerHTML = isHitOnly ? "" : text;
    el.hidden = isHitOnly || !text || !!state.page;
    const key = text ? `${state.slot}:${f?.kind || "hit"}` : "";
    if (key && key !== renderNote.last) audio.chime(f && f.slot === state.slot && f.kind === "miss" ? "alarm" : hit ? "caught" : "select");
    renderNote.last = key;
  }
  // the tool's core answer, always in view: whose chart to open next, then who is after them
  function renderNext() {
    const s = slotAt(data, state.slot);
    const all = beds(data, state.slot);
    const pick = all.find((r) => r.picked);
    if (!pick) { $("nextCard").innerHTML = ""; return; }
    const then = all.filter((r) => !r.picked && !r.snoozed).sort((a, b) => a.rank - b.rank).slice(0, 3);
    const reason = (s.reasons || "").split(" | ").filter(Boolean)[0];
    const tier = ["Low", "Medium", "High"][pick.tier], cls = ["low", "med", "high"][pick.tier];
    $("nextCard").innerHTML = `
      <div class="eyebrow">Check next · ${s.clock}</div>
      <div class="nc-main"><b>Bed ${pick.bed}</b><span class="nc-score"><i>${pick.percentile}</i>/100</span><span class="pill ${cls}">${tier} risk</span></div>
      ${reason ? `<p class="nc-why">${reason.charAt(0).toUpperCase() + reason.slice(1)}</p>` : ""}
      <button class="btn on wide" data-bed="${pick.bed}">Open Bed ${pick.bed}'s chart</button>
      <div class="nc-then"><span>Then</span>${then.map((r) => `<button data-bed="${r.bed}">Bed ${r.bed} <i>${r.percentile}</i></button>`).join("")}</div>`;
  }

  function render(patch) {
    const s = slotAt(data, state.slot);
    if (!patch || "slot" in patch || "showKey" in patch || "selectedBed" in patch || "focus" in patch || "manualVersion" in patch) {
      bedsView.update(data, s, beds(data, state.slot), state);
    }
    renderHud();
    renderPanel();
    renderNext();
    renderNote();
    renderTour($("tour"), steps, state.tourStep, {
      onNext: () => (state.tourStep >= steps.length - 1 ? set({ tourStep: null, showKey: true }) : set({ tourStep: state.tourStep + 1 })),
      onBack: () => set({ tourStep: Math.max(0, state.tourStep - 1) }),
      onClose: () => set({ tourStep: null, showKey: true }),
    });
  }
  subscribe((st, patch) => {
    if ("tourStep" in patch && st.tourStep != null) {
      steps[st.tourStep].apply(({ camera, ...p }) => {
        set({ slot: TOUR, focus: null, selectedBed: null, ...p });
        camera === "overview" ? rig.overview() : rig.bed(camera);
      });
      return;
    }
    render(patch);
  });

  // ---------- add a patient ----------
  let editing = null; // the entered patient whose readings are being updated, or null when admitting
  const fval = (id) => $(id).value.trim();
  function formValues() {
    return Object.fromEntries(FIELDS.map((f) => [f.key, fval(`f_${f.key}`) === "" ? "" : Number(fval(`f_${f.key}`))]));
  }
  function refreshEstimate() {
    const age = editing ? editing.age : fval("f_age") === "" ? null : Number(fval("f_age"));
    const sex = editing ? editing.sex : $("f_sex").value;
    const filled = FIELDS.filter((f) => lite.fields.includes(f.key) && fval(`f_${f.key}`) !== "").length;
    const pct = liteRisk(lite, { ...formValues(), Age: age, Male: sex === "M" ? 1 : 0 });
    const tier = pct >= 95 ? ["high", "High"] : pct >= 80 ? ["med", "Medium"] : ["low", "Low"];
    const el = $("admitEstimate");
    el.className = `estimate ${tier[0]}`;
    el.innerHTML = filled
      ? `Estimated sepsis risk: <b>${pct} of 100</b> · ${tier[1]} · from ${filled} of ${FIELDS.filter(f => lite.fields.includes(f.key)).length} model readings`
      : `<span class="muted">Enter at least one reading to see the estimated risk.</span>`;
    if (filled && data.guard) {
      const note = document.createElement("p");
      note.textContent = guardText(familiarity(formValues(), data.guard));
      el.append(note);
    }
  }
  function openAdmit(m = null) {
    editing = m;
    const s = slotAt(data, state.slot);
    $("admitTitle").textContent = m ? `Update readings: ${m.name}` : "Add a patient";
    $("admitEyebrow").textContent = `${m ? `Bed ${m.bed}` : "Check-in desk"} · day ${s.day}, ${s.clock}`;
    $("admitIntro").textContent = m
      ? "Enter the newest readings. The patient is re-scored from this moment on, and their place in the queue updates."
      : "In a hospital these readings would arrive automatically from the patient record. Here you can enter them by hand. Leave anything blank that hasn't been measured.";
    $("admitWho").hidden = !!m;
    $("admitSubmit").textContent = m ? "Save readings" : "Admit patient";
    $("admitError").hidden = true;
    const rows = beds(data, state.slot);
    const free = [...Array(20)].map((_, i) => i + 1).filter((b) => !rows.some((r) => r.bed === b));
    const lowest = [...rows].filter((r) => !r.manual && !r.picked).sort((a, b) => a.percentile - b.percentile)[0];
    const auto = free[0] ?? lowest?.bed ?? 20;
    $("f_bed").innerHTML = `<option value="${auto}">Auto: Bed ${auto} (${free.length ? "free" : "lowest-risk patient moves out"})</option>`
      + [...Array(20)].map((_, i) => `<option value="${i + 1}">Bed ${i + 1}${free.includes(i + 1) ? " (free)" : ""}</option>`).join("");
    const cur = m ? m.readings[m.readings.length - 1].values : {};
    for (const f of FIELDS) $(`f_${f.key}`).value = cur[f.key] ?? "";
    refreshEstimate();
    $("admit").hidden = false;
    (m ? $(`f_${FIELDS[0].key}`) : $("f_name")).focus();
  }
  /** "add John who is 32 with heart rate 118 to bed 4": fill the form from the sentence and admit if enough was heard. */
  function admitFromCommand(d) {
    openAdmit();
    if (!d) return;
    if (d.name) $("f_name").value = d.name;
    if (d.age != null) $("f_age").value = d.age;
    if (d.sex) $("f_sex").value = d.sex;
    if (d.bed >= 1 && d.bed <= 20) $("f_bed").value = String(d.bed);
    if (d.stay) $("f_stay").value = d.stay;
    for (const f of FIELDS) $(`f_${f.key}`).value = d.values[f.key] ?? "";
    refreshEstimate();
    const missing = [];
    if (d.age == null) missing.push("age");
    if (!d.sex) missing.push("man or woman");
    if (!Object.keys(d.values).length) missing.push("at least one reading");
    if (missing.length) {
      $("admitError").textContent = `I filled in what I heard. Still needed: ${missing.join(", ")}. Add it and press Admit patient.`;
      $("admitError").hidden = false;
      return;
    }
    $("admitForm").requestSubmit();
  }
  function closeAdmit() { $("admit").hidden = true; editing = null; }
  $("admitFields").innerHTML = FIELDS.map((f) => `<label>${f.label} <span>${f.unit}</span>
    <input id="f_${f.key}" type="number" inputmode="decimal" min="${f.min}" max="${f.max}" step="any" placeholder="${f.lab ? "not measured" : `${lite.typical[f.key] == null ? "not measured" : "typical " + lite.typical[f.key]}`}"></label>`).join("");
  $("admitExamples").innerHTML = Object.entries(EXAMPLES).map(([k, e]) => `<button type="button" class="btn" data-example="${k}">${e.label}</button>`).join("");
  $("admitExamples").onclick = (e) => {
    const ex = EXAMPLES[e.target.dataset.example];
    if (!ex) return;
    if (!editing) { $("f_name").value = ex.name; $("f_age").value = ex.age; $("f_sex").value = ex.sex; }
    for (const f of FIELDS) $(`f_${f.key}`).value = ex.values[f.key];
    refreshEstimate();
  };
  $("admitForm").oninput = refreshEstimate;
  $("admitCancel").onclick = closeAdmit;
  $("addPatient").onclick = () => openAdmit();
  $("admitBig").onclick = () => openAdmit();
  $("nextCard").onclick = (e) => { const b = e.target.closest("[data-bed]"); if (b) selectBed(Number(b.dataset.bed)); };
  $("admitForm").onsubmit = (e) => {
    e.preventDefault();
    const values = formValues();
    const err = (msg) => { $("admitError").textContent = msg; $("admitError").hidden = false; };
    for (const input of $("admitForm").querySelectorAll("input[type=number]")) {
      if (editing && $("admitWho").contains(input)) continue;
      if (!input.checkValidity()) { input.reportValidity(); return err(input.validationMessage); }
    }
    const hour = slotAt(data, state.slot).unit_hour;
    let bed;
    try {
      if (editing) {
        addReading(editing, hour, values);
        bed = editing.bed;
      } else {
        bed = Number($("f_bed").value);
        admit(data, { name: fval("f_name"), age: fval("f_age") === "" ? null : Number(fval("f_age")),
          sex: $("f_sex").value, bed, stay: Number(fval("f_stay")), values, hour });
        audio.chime("admit");
      }
    } catch (error) { return err(error.message); }
    rebuild(data, lite);
    closeAdmit();
    set({ manualVersion: state.manualVersion + 1, selectedBed: bed, tab: "patient", page: "", focus: null });
    rig.bed(bed);
  };
  $("tab-patient").onclick = (e) => {
    const act = e.target.dataset.manual;
    const s = slotAt(data, state.slot);
    const r = beds(data, state.slot).find((x) => x.bed === (state.selectedBed ?? s.bed));
    if (!r) return;
    if (e.target.dataset.action === "whatif") {
      mountWhatIf($("tab-patient").querySelector("[data-experiment]"), { data, lite, bed: r.bed, slot: state.slot });
      return;
    }
    if (e.target.dataset.action === "rescore") {
      const snapshot = { ...data, patients: Object.assign([], data.patients) };
      rebuild(snapshot, lite);
      const replayed = beds(snapshot, state.slot).find(x => x.p === r.p);
      const score = r.manual ? liteRisk(lite, inputsFor(data, r, lite)) : data.patients[r.p].risk[r.record_hour];
      const rank = n => n || "recently reviewed";
      $("tab-patient").querySelector("[data-repeat]").textContent =
        (r.manual ? "Recomputed from entered readings" : "Replayed from the stored historical score") +
        `: ${r.percentile} → ${score}, rank ${rank(r.rank)} → ${rank(replayed.rank)}` +
        (score === r.percentile && replayed.rank === r.rank ? " ✓" : " (changed)");
      return;
    }
    if (!act) return;
    const m = data.patients[r.p]?.record;
    if (!m) return;
    if (act === "update") openAdmit(m);
    if (act === "discharge") {
      discharge(data, m, s.unit_hour);
      rebuild(data, lite);
      set({ manualVersion: state.manualVersion + 1 });
    }
  };

  // ---------- events ----------
  $("prevShift").onclick = () => goShift(-1);
  $("nextShift").onclick = () => goShift(1);
  $("reviewChips").onclick = (e) => {
    const b = e.target.closest("[data-slot]");
    if (b) goSlot(Number(b.dataset.slot), { focus: null });
  };
  $("play").onclick = () => set({ playing: !state.playing });
  $("showKey").onchange = (e) => set({ showKey: e.target.checked });
  $("narrate").onchange = (e) => { set({ narrate: e.target.checked }); if (e.target.checked) speakPick(); };
  $("overview").onclick = () => toOverview();
  $("beNurse").onclick = () => {
    if (views.mode === "nurse") { views.exit(); set({ playing: false }); return; }
    set({ page: "", tourStep: null, showKey: true });
    views.nurse();
    set({ playing: true }); // she goes from pick to pick by herself
  };
  $("startTour").onclick = () => set({ tourStep: 0 });
  document.querySelectorAll(".ex").forEach((b) => (b.onclick = () => example(b.dataset.kind)));
  document.querySelectorAll(".tab").forEach((t) => (t.onclick = () => set({ tab: t.dataset.tab })));
  for (const id of ["tab-priority", "tab-queue"]) $(id).onclick = (e) => {
    const b = e.target.closest("[data-bed]");
    if (b) selectBed(Number(b.dataset.bed));
  };
  document.querySelectorAll(".pg").forEach((b) => (b.onclick = () => set({ page: b.dataset.page, playing: false, tourStep: null })));
  $("pageClose").onclick = () => set({ page: "" });
  $("pageBody").onclick = (e) => {
    const b = e.target.closest("[data-k]");
    if (b) { resultsK = Number(b.dataset.k); renderPanel(); }
  };
  $("command").onsubmit = (e) => {
    e.preventDefault();
    const t = $("cmdInput").value.trim();
    if (t) runCommand(t);
    $("cmdInput").value = "";
  };
  $("mic").onclick = () => voice.listen();
  window.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !$("admit").hidden) closeAdmit();
    if (["INPUT", "SELECT", "TEXTAREA"].includes(e.target.tagName) || !$("admit").hidden) return;
    if (views.mode) return; // arrows walk in first person
    if (e.key === "ArrowRight") goSlot(state.slot + 1, { focus: null });
    if (e.key === "ArrowLeft") goSlot(state.slot - 1, { focus: null });
    if (e.key === "/") { e.preventDefault(); $("cmdInput").focus(); }
  });
  window.addEventListener("resize", () => state.tab === "patient" && drawBedChart(data, state));

  // autoplay: one review every 3.5 s
  // autoplay: one check every 3.5 s; in the nurse's view, wait until she has
  // reached the bed and read the chart for a few seconds
  let lastAdvance = 0;
  setInterval(() => {
    if (!state.playing || state.tourStep != null) return;
    const now = performance.now();
    // as the nurse: give her time at the bed, and never move on while a chart is half filled in
    if (now - lastAdvance < 3400 || (views.mode === "nurse" && (bedsView.nurse.idleFor() < 4 || paper.shownFor() < 7))) return;
    lastAdvance = now;
    goSlot(state.slot + 1, { focus: null });
  }, 500);

  // start: every visit rides the elevator in (after one click, so sound can play).
  $("loading").hidden = true;
  set({ data, slot: TOUR });
  const SPEAKER = '<svg viewBox="0 0 24 24"><path d="M4 9h4l5-4v14l-5-4H4z"/>';
  const syncSound = () => {
    const on = audio.isEnabled();
    $("sound").innerHTML = SPEAKER + (on ? '<path d="M16 9a4 4 0 0 1 0 6M18.5 6.5a7.5 7.5 0 0 1 0 11"/></svg>Sound on' : '<path d="M16 9l5 6M21 9l-5 6"/></svg>Sound off');
    $("sound").title = on ? "Sound on (click to mute)" : "Sound off (click to turn on)";
    $("sound").setAttribute("aria-pressed", String(on));
  };
  syncSound();
  $("sound").onclick = () => { audio.start(); audio.setEnabled(!audio.isEnabled()); syncSound(); };
  window.addEventListener("pointerdown", () => audio.start(), { once: true });
  function playIntro(openTour) {
    if (document.body.classList.contains("intro")) return; // already riding: ignore double clicks
    views.exit(false);
    paper.hide();
    $("viewHint").hidden = true;
    $("beNurse").classList.remove("on");
    bedsView.nurse.setFixedTime(true);
    set({ page: "", tourStep: null, selectedBed: null, playing: false });
    set({ selectedBed: null, tourStep: null });
    document.body.classList.add("intro");
    $("skipIntro").hidden = false;
    $("skipIntro").onclick = () => rig.skipIntro();
    audio.elevatorHum(true);
    rig.intro(lobby, {
      onArrive: () => { audio.elevatorHum(false); audio.elevatorDing(); },
      done: () => {
        audio.elevatorHum(false);
        document.body.classList.remove("intro");
        $("skipIntro").hidden = true;
        if (openTour) set({ tourStep: 0 });
      },
    });
  }
  $("replayIntro").onclick = () => playIntro(false);
  // every visit opens inside the elevator; one click starts the ride (and lets sound play)
  document.body.classList.add("intro");
  rig.intro(lobby, {}); rig.pause(true); // hold inside the elevator until they click
  $("splash").hidden = false;
  // the held elevator shot set body.intro; clear it, or playIntro's double-click guard swallows the ride
  const enterWard = () => { $("splash").hidden = true; rig.skipIntro(); document.body.classList.remove("intro"); playIntro(true); };
  $("enter").onclick = () => { audio.start(); enterWard(); };
  $("enterQuiet").onclick = () => { audio.setEnabled(false); syncSound(); enterWard(); };
}

main();
