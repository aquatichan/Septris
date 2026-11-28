# Task 1 — Side-by-side shift replay

**Goal.** Pick one shift from the unseen test group and play it hour by hour
(12 hours). Three columns: **Septris**, **Random reviewer**, **SIRS ranking**.
Each column shows that policy's picks at each review slot (5 per shift). At the end, a
scoreboard: how many patients who went on to get sepsis each column caught
early (≥ 6 h warning, the `early6` class), plus false alarms.

This is the headline 30 seconds of the demo video. It covers D4 (visible
difference between options), R2 (a harder, concrete example) and A2 (evidence
the model choice matters).

## Data: `scripts/21_replay_export.py` → `web/data/replay.json`

Stub exists. Fill it in:

1. Load cohorts exactly like `scripts/19_five_review_final.py`.
2. Use the **same admission-order seed that `scripts/05_app_artifacts.py` uses
   for the web ward** so bed numbers and patients match what the site already
   shows. Find that seed in `05_app_artifacts.py`; don't invent one.
3. Run `S.sweep(cohort, ["A:lgbm_gru_blend", "random", "sirs"], k=5, seed=SEED)`
   on test group A. Keep `logs` and the schedule (`run_patients, admit, bed`).
4. For each review, map `unit_hour` → shift (`unit_hour // 12`), slot in shift,
   bed, patient index, and class via `S.classify(...)` (same classes as
   `web/src/data.js` `VERDICT`: early6 / early / late / false / uncertain).
5. **Choosing the shift.** Write the selection rule down in the script and in
   the doc; don't cherry-pick by eye. Suggested rule: among shifts with at
   least 2 patients who develop sepsis in the next 12 h, pick the one whose
   Septris-minus-random early catches is closest to the **test-set average
   difference at k = 5** (a typical shift, not the best one). Also export the
   best and worst shift by the same metric so the page can say "typical / best /
   worst" honestly. Print the rule's result.
6. Write:
   ```json
   {"k": 5, "rule": "...", "shifts": {"typical": {...}, "best": {...}, "worst": {...}},
    "<each shift>": {"shift_id": 0, "start_unit_hour": 0, "slots": [ {"hour": 0, "clock": "7:00 AM",
      "septris": {"bed": 3, "p": 812, "class": "early6", "lead": 7.0},
      "random":  {...}, "sirs": {...}} ],
      "beds": [{"bed": 1, "p": 2287, "onset_hour_in_shift": null}],
      "totals": {"septris": {"early6": 2, "false": 3}, "random": {...}, "sirs": {...}}}}
   ```
   Hourly bed risk is already in `septris.json` (`beds` table by `unit_hour`); don't duplicate it.
7. Add a `make replay` target.

Sanity check printed by the script: summed over **all** shifts, the replay's
early catches per policy must equal what `sweep` reports for that seed. Assert it.

## UI: `web/src/ui/replay.js`

Stub exists with the function signatures. Requirements:

- A "Shift replay" page/overlay reachable from the existing nav. Typical shift by default; a small toggle for best / worst.
- Three columns, same 20-bed mini-grid in each (or a ranked list of 5 if the grid is too tight on phones; stack columns vertically below 700 px).
- Play / pause / step controls; 1 hour ≈ 1.5 s at normal speed. Respect `prefers-reduced-motion` (step only, no auto-animation).
- Hindsight is hidden until the end: during playback show only *who was picked*. On the final hour reveal the classes with the `VERDICT` icons/wording from `data.js`, then the scoreboard.
- Scoreboard line, e.g. "Caught early: Septris 2 · Random 0 · SIRS 1". Under it, one honest line: "One shift is a single example. Over all 249 test days, Septris caught X% early vs Y% random and Z% SIRS (5 reviews per shift)." Pull X/Y/Z from `septris.json` `results["5"]["A"]`.
- Clicking a picked bed opens the existing bed chart (`selectBed` in `main.js`).

## Tests

`tests/test_replay_export.py`: the totals in `replay.json` for each exported
shift equal the count of that class in its slots; every slot has exactly one pick per policy (or none if no eligible bed, same as `sweep`).
