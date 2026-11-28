# AGENTS.md — read this first

You are picking up the final feature push for **Septris** (SignalBridge-Sepsis):
an ICU chart-review queue that picks which 5 of 20 beds a clinician reviews
each 12-hour shift. The task list lives in [docs/tasks/README.md](docs/tasks/README.md).
Do the tasks in the order listed there.

## Hard rules

1. **Do not touch the intro/elevator block at the bottom of `web/src/main.js`**
   (`main()`, from `// start: every visit opens inside the elevator` to the end).
   Commit `6649d56` is titled "DONT CHANGE THIS." You may add imports and new
   wiring *above* `main()` and new calls inside `main()` before `$("loading").hidden = true;`.
2. **Never retrain or change a model, a calibration, or a frozen bundle.**
   Everything here reads existing outputs. If a number would change in
   `docs/results.md`, stop and say so instead.
3. **No new AI/LLM features.** (The Claude handoff-note idea was rejected: untested AI output in a medical tool costs rubric points.)
4. **Five reviews per shift (k = 5) is the main budget everywhere; k = 3 is reported alongside.** Keep that wording.
5. Every number shown in the UI must come from a file a script wrote, never typed by hand.
6. Keep the "Prototype. Not medical advice." framing on any new page.
7. No `sudo`, no global installs. Python deps are in `requirements.txt`; the web app has no build step (plain ES modules, three.js from CDN).
8. Commit after each task with a plain-English message. Don't push unless asked.

## Layout you need

| Path | What |
| --- | --- |
| `src/simulation.py` | `sweep(cohort, policies, k, seed, resample=None)` — the shift simulator. Policies include `"random"`, `"sirs"`, `"A:lgbm_gru_blend"` (= Septris). Returns `(metrics, logs, schedule)`; `logs[pol]` has `unit_hour, cohort_idx, record_hour` per review. |
| `scripts/03_evaluate.py` | `build_cohorts(rows, patients)` — import it the way `scripts/19_five_review_final.py` does. |
| `scripts/19_five_review_final.py` | **Template** for any new k sweep (same seeds, same bootstrap resamples). Copy its structure. |
| `scripts/13_web_export.py` | Writes `web/data/septris.json` (slots, beds, patients, results for k=1,2,3,5). |
| `web/src/data.js` | Loads the JSON. `beds(data, slot)`, `slotAt(data, slot)`. |
| `web/src/manual.js` | "Add a patient": in-browser lite tree model (`web/data/lite.json`: fields, trees, quantiles, typical). |
| `web/src/ui/pages.js` | Results / Model / FAQ pages (HTML strings). Add new pages in the same style. |
| `web/styles.css` | Colour tokens at the top. Reuse them. |
| `api/` | FastAPI server. `api/engine.py` already does the familiarity guard (`within_validated_range` / `unfamiliar_pattern` / `insufficient_data`) and rejects bad input (409/422). |

`data/processed/rows.parquet` is needed by the sweep scripts and is not in git.
Check it exists (`ls data/processed/`). If it doesn't, run `make data` / see `docs/data_provenance.md`; if that needs credentials, stop and tell the user.

## Commands

```bash
python -m pytest -q                  # all tests; must stay green
make web                             # rebuild web/data/septris.json
cd web && python -m http.server 8000 # view the site at http://localhost:8000
make api                             # run the FastAPI server
```

Check every UI change in a real browser at desktop and phone width (≈390 px) before calling it done.
