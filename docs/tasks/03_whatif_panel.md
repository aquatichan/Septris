# Task 3 — What-if panel

**Goal.** On a selected bed, change one vital or lab (or the review budget) and
see the queue reorder and the "why now" line update.

## Constraint that shapes this

The deployed web app is static. The full Septris model (LightGBM + GRU) does
**not** run in the browser. The only in-browser model is the **lite tree
model** in `web/data/lite.json`, used by `web/src/manual.js` (`liteRisk`,
`liteReasons`). Its test AUROC is in `lite.auroc` (lower than Septris).

So the what-if panel must say plainly: **"What-if uses the simplified
in-browser model, not full Septris."** Show `lite.auroc.lite_test` vs
`septris_test` next to it. Don't pretend it is the main model.

## Build (`web/src/ui/whatif.js`, stub exists)

1. Open from the bed panel: "What if…?" button.
2. Prefill with the bed's latest readings (`patient.hr/map/resp/temp/lactate/wbc` at the current record hour; fall back to `lite.typical`).
3. One control per lite field (number input + small slider), bounded to the lite quantile range ±50%. Out-of-range → reuse the Task 5 validation.
4. On change: recompute `liteRisk` for this bed with the edited values and for the other beds with their actual values (lite model too, so it's apples to apples), re-rank, and show the top 5 with ▲/▼ moves vs. before.
5. Update the "why now" line with `liteReasons(lite, edited)`.
6. Budget control: k 1–10 changes how many of the ranked list are highlighted as "reviewed this slot".
7. Reset button. Nothing here writes to the real store/overlay.

## Tests

Pure functions in `whatif.js` (`rerank(beds, editedBed, values, lite)`) should be importable without the DOM. If there is no JS test runner, add a tiny Node script `web/tests/whatif.test.mjs` runnable with `node` (no npm install) and mention it in `web/README.md`.
