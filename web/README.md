# Septris 3D (web/)

A static 3D website: a 20-bed ICU you can orbit and zoom, with each bed's
risk on its floor ring and bedside monitor, Septris's pick lit in blue, an
answer key, clickable beds, a guided tour, and typed or spoken commands.

> Prototype. Not medical advice.

## Run it

```bash
cd web
python3 -m http.server 8000    # then open http://localhost:8000 (or /demo.html)
```

It needs to be served over http (opening index.html as a file won't load the
data). Voice input uses the browser's speech recognition (Chrome, Edge,
Safari) and needs microphone permission; typed commands always work.

To host it, publish the `web/` folder as a static site (GitHub Pages, Netlify,
Vercel). Nothing is built or installed: three.js loads from a CDN.

## Hackathon deployment

Publish `web/` as the static project root with no build command. The committed
JSON exports are sufficient for the demo. The API, training artifacts, and raw
evaluation data are outside this directory. The ward loads three.js from
jsDelivr, so the demo browser needs network access.

## Data

| File | Export script |
| --- | --- |
| `data/septris.json` | `scripts/13_web_export.py` |
| `data/lite.json` | `scripts/16_lite_model.py` |
| `data/budget.json` | `scripts/20_budget_sweep.py` |
| `data/replay.json` | `scripts/21_replay_export.py` |
| `data/familiarity.json` | `scripts/22_web_familiarity.py` |
| `data/demo.json`, `data/demo_model.json`, `data/eval_summary.json`, `assets/eval/*.png` | `scripts/27_demo_export.py` (demo.html) |

## Where things live

| File | What it does |
| --- | --- |
| `index.html`, `styles.css` | Page shell and all styling (colour tokens at the top of the CSS) |
| `src/main.js` | Wires everything: actions (`goSlot`, `selectBed`, `example`, `runCommand`), rendering, events |
| `src/store.js` | Shared state + `set()` / `subscribe()` |
| `src/data.js` | Loads the JSON; verdict wording |
| `src/scene/world.js` | Renderer, lights, bloom, room, nurse station |
| `src/scene/beds.js` | The 20 bed bays; `update()` restyles them for the current review |
| `src/scene/camera.js` | Camera moves (`overview()`, `bed(n)`) |
| `src/ui/panel.js` | Right panel tabs: Priority, Patient, Queue |
| `src/ui/chart.js` | Canvas chart of one patient's stay |
| `src/ui/tour.js` | The 5-step guided tour |
| `src/commands.js` | Sentence → action rules, shared by voice and typing |
| `src/voice.js` | Speech recognition and read-aloud |
| `src/manual.js` | "Add a patient" form and the in-browser stand-in model (`data/lite.json`) |
| `src/familiarity.js` | Familiarity warning for entered patients (`data/familiarity.json`) |
| `src/ui/pages.js` | Results / Model / FAQ pages |
| `src/ui/replay.js` | Side-by-side shift replay (`data/replay.json`) |
| `src/ui/budget.js` | Review budget slider on Results (`data/budget.json`) |
| `demo.html`, `demo.css`, `src/demo/` | Replay + try-a-case page; `src/demo/model.js` runs the frozen Hospital A LightGBM and TreeSHAP in the browser (checked by `tests/demo.test.mjs`) |
| `src/ui/whatif.js` | What-if panel: change one reading, see score and rank move |
| `src/scene/galaxy.js` | Night-sky shader |

## Adding things

- **A new command:** add one line to `RULES` in `src/commands.js`, then handle
  its action type in `runCommand` in `src/main.js`.
- **A new object in the room:** add meshes in `buildRoom` (`world.js`) or per
  bed in `createBeds` (`beds.js`).
- **A new panel tab:** add a tab button and `tabbody` in `index.html`, an
  HTML function in `ui/panel.js`, and one line in `renderPanel` (`main.js`).
- **Anything that reacts to time or selection:** `subscribe()` to the store.

## Commands

next review · previous review · next shift · previous shift · review 3 ·
show bed 6 · zoom out · play · pause · show me a catch · show me a miss ·
show me a false alarm · why? · answer key on/off · results · start tour

## Credits

- Team: Miheer Parasnis, Aaron Qin, Reyansh Maheshwari (Veritas AI Hackathon 2026, AI + Health).
- Data: PhysioNet/CinC Challenge 2019, CC BY 4.0.
- [three.js](https://threejs.org) (MIT), loaded from jsDelivr.

- Night-sky background: shader adapted from the **Galaxy** background in [React Bits](https://reactbits.dev/backgrounds/galaxy) by David Haz (MIT + Commons Clause), ported to a three.js material in `src/scene/galaxy.js`.

Run the browser-model regression checks with `node web/tests/whatif.test.mjs`.
The Results slider reads `data/budget.json` from the frozen-model sweep.
The shift replay reads `data/replay.json`. Both run entirely in the browser.
