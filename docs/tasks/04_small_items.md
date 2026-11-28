# Tasks 4–7 — small items (each under an hour)

## 4. Familiarity warning

**Goal.** In the web app, when a patient looks unlike the training data, show:
"This patient looks unlike our training data. Don't lean on this rank."

- The server rule is in `api/engine.py` `score()`: per variable, the training
  1st–99th percentile `(q01, q99)`; **≥ 2 variables outside** →
  `unfamiliar_pattern`; key inputs missing → `insufficient_data`;
  else `within_validated_range`. Port the **same rule** into
  `web/src/familiarity.js` (stub exists). Don't invent a different threshold.
- Ranges: check whether `web/data/lite.json` `quantiles` are the same
  1/99 bounds. If not, export the bundle's `familiarity` ranges into
  `septris.json` (`meta.familiarity`) from `scripts/13_web_export.py`, reading them from the frozen bundle, not recomputing.
- Show the badge on: the bed panel, the queue row, and Add-a-patient results. Name the out-of-range variables ("Lactate 14.2 is above anything in training").
- Add a test in Python that the exported ranges equal the bundle's, and a Node test that the JS rule matches 3 hand cases matching `tests/test_api_engine.py`.
- Familiarity flags are rare on real data. For the demo, Add a patient with lactate 15 and temp 41 is a reliable trigger.

## 5. Bad-input handling

**Goal.** In Add a patient (`web/src/manual.js`, UI in `main.js`/`index.html`),
impossible values or time going backwards get a clear message, and the queue stays exactly as it was.

- Mirror the server's checks in `api/schemas.py` (field bounds) and `api/store.py` (time order → 409). Read those files and copy the bounds into one JS table; cite the Python file in a comment.
- Validate **before** calling `admit` / `addReading`. On failure: inline message next to the field ("Heart rate 900 isn't possible; expected 20–300"), nothing else changes.
- Cases: non-number, outside physiological bounds, reading hour earlier than the patient's last reading, hour beyond stay, blank required field.
- Test: Node test that each case returns an error and that `data.overlay` is unchanged (deep-equal before/after).

## 6. Same patient twice

**Goal.** Re-score one patient on camera and get the same rank.

- Add a "Re-score" button in the bed panel that recomputes this bed's score and rank from its stored inputs and shows "Same score: 0.734 → 0.734, rank 2 → 2 ✓". For historical beds use the stored values; for entered patients use `liteRisk`.
- Python side: add `tests/test_api_engine.py::test_same_history_same_score` (score the same history twice → identical dict) if one doesn't exist already.
- If any randomness enters ranking (ties broken randomly in `simulation.py`), say so: the score is deterministic; tie order can differ.

## 7. Harder case: other hospital

**Goal.** Run patients from hospital B through the model trained on A and say what changes.

- The numbers exist: `septris.json` `results[k][T]` has `septris` (home) and `septris_new_hospital`. Also `docs/eicu_external.md` and `outputs/eicu/` for a truly external set.
- Build a short section on the Results page: a toggle "Model trained on: same hospital / other hospital" that switches the budget-slider lines (Task 2 exports both) and one plain sentence: "Trained on the other hospital, Septris catches X% instead of Y% at 5 reviews per shift; still above SIRS (Z%) / not distinguishable from SIRS" — choose the wording from the intervals, don't assume.
- In the shift replay (Task 1), optional fourth column "Septris (other hospital)". Only if Task 1 is done.
