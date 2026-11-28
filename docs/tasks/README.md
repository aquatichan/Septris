# Final feature push — task list

Rubric codes in brackets (points). Read [AGENTS.md](../../AGENTS.md) first.

| # | Task | Rubric | File | Stubs already in place |
| --- | --- | --- | --- | --- |
| 1 | Side-by-side shift replay | D4 5, R2 6, A2 6 | [01_shift_replay.md](01_shift_replay.md) | `scripts/21_replay_export.py`, `web/src/ui/replay.js` |
| 2 | Review budget slider (1–10) | D4, A2 | [02_budget_slider.md](02_budget_slider.md) | `scripts/20_budget_sweep.py`, `web/src/ui/budget.js`, `tests/test_budget_sweep.py` |
| 3 | What-if panel | D4 5, A2 6 | [03_whatif_panel.md](03_whatif_panel.md) | `web/src/ui/whatif.js` |
| 4 | Familiarity warning in the web app | A3 4, R3 4 | [04_small_items.md](04_small_items.md#4-familiarity-warning) | `web/src/familiarity.js` |
| 5 | Bad-input handling in Add a patient | R3 4 | [04_small_items.md](04_small_items.md#5-bad-input-handling) | — |
| 6 | Same patient twice → same rank | R2 4 | [04_small_items.md](04_small_items.md#6-same-patient-twice) | — |
| 7 | Harder case: other hospital | R2 6 | [04_small_items.md](04_small_items.md#7-harder-case-other-hospital) | — |

**Not doing:** Claude-written shift handoff note (untested AI output; hurts A3/A4).

## Order and time

Do 2 before 1: the budget sweep is the smaller, safer win and its script
proves the simulator plumbing that the replay reuses. Then 1, then 4 → 5 → 6 → 7
(each under an hour), then 3 if time remains.

If time runs out, a finished task 2 beats a half-finished task 1. Never leave
`main` with a broken page: keep unfinished UI behind a missing nav link.

## Definition of done (every task)

- Numbers come from a script output, with the script named in a code comment.
- `python -m pytest -q` is green; new logic has at least one test.
- Works at desktop and ~390 px width, light and dark.
- One short paragraph added to `docs/results.md` or the FAQ page saying what the feature shows and its limits.
- A 1–2 line "what to say on camera" note added to [demo_script.md](demo_script.md).
