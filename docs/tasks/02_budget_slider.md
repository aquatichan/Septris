# Task 2 — Review budget slider (1–10 reviews per shift)

**Goal.** A slider from 1 to 10 reviews per shift. As it moves, show the
early-catch rate (`caught6`) with 95% intervals for **Septris**, **Random** and
**SIRS**, precomputed from the test results. Optional second line: false alarms per shift.

## Data: `scripts/20_budget_sweep.py` → `outputs/results/budget_sweep.csv` → `web/data/budget.json`

Stub exists. It is `scripts/19_five_review_final.py` with `K` turned into a loop:

- `K_VALUES = range(1, 11)`, policies `["random", "sirs", "A:lgbm_gru_blend", "B:lgbm_gru_blend"]`.
- Same `C.SIM_SEEDS`, same bootstrap resamples (`np.random.default_rng([2026, ord(T), b])`, seed `100_000 + b`).
- Intervals = 2.5 / 97.5 percentiles of the bootstrap, like 19.
- **Consistency check (assert):** for k in {1, 2, 3, 5} the point estimates match `outputs/results/results_table.csv` / `five_review_final.csv` to 1e-6. If they don't, stop and report; don't "fix" the old numbers.
- Runtime: 19 does one k with `C.N_BOOT` resamples. Ten k values is ~10×. Run it in the background with progress prints. If it's too slow, add a `--boot N` flag and say in the output and the doc which N was used. Never silently lower it.
- Write `web/data/budget.json`:
  ```json
  {"source": "scripts/20_budget_sweep.py", "n_boot": 1000,
   "A": {"1": {"septris": {"caught": 12.7, "lo": 9.3, "hi": 16.9, "false_per_shift": 0.84}, "random": {...}, "sirs": {...}}, "...": {}},
   "B": {...}}
  ```
  Percent values rounded to 1 dp, matching `septris.json` `results`. "Septris" for test group T = the model trained on the same hospital (`T:lgbm_gru_blend`); also export the other-hospital model as `septris_new_hospital` (Task 7 reuses it).
- Add `make budget`.

## UI: `web/src/ui/budget.js`

Stub exists. Requirements:

- `<input type="range" min=1 max=10 step=1 value=5>` with a visible label "Reviews per shift: 5". Keyboard accessible.
- A small line chart (canvas or inline SVG, reuse the look of `web/src/ui/chart.js`): x = reviews per shift 1–10, y = % caught early, three lines with shaded intervals; a vertical marker at the slider value. Below it, the three numbers with intervals for the selected k.
- Mark k = 5 as "our budget" and k = 3 as "pre-registered".
- Test-group toggle A / B.
- One honest sentence under it: more reviews means more catches for every method; the question is the gap. Don't claim any value in a fixed k is "optimal".
- Put it on the Results page (`pages.js` `resultsHTML`) or as its own section in the same style.

## Tests

`tests/test_budget_sweep.py` (stub exists): budget.json has k 1–10 for each
group and policy, `lo ≤ caught ≤ hi`, and Septris's catch rate is
non-decreasing in k within noise (allow a drop ≤ 1 pt). The k ∈ {1,2,3,5} match check lives in the script.
