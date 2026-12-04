# Demo video

- **Shift replay.** Select **best** first and say, “This is Septris’s best shift relative to random review.” At the end, Septris catches 2 cases at least six hours early, SIRS catches 1, and random catches 0.
- **Typical and worst shifts.** Select **typical** next. All three catch 0 early, with 5 false alarms for Septris, 4 for random, and 3 for SIRS. Finish with **worst**, where random catches 1 and Septris and SIRS catch 0. Use the Results page for the full test-set comparison.
- **Review budget.** Start at five reviews and compare the early-catch rates and intervals. Move to the pre-registered three reviews. Both the slider and the published evaluation use 200 patient-level bootstrap resamples.
- **What-if.** Open a bed and change its breathing rate. The entire hypothetical queue uses the simplified browser model. Reset to recover the starting order.
- **Familiarity.** Load the early-warning example and set temperature to 41 and lactate to 15. Read the warning and the variables that triggered it.
- **Bad input.** Try a heart rate of 900, then try saving a second reading at the same hour. Both attempts leave the queue intact.
- **Same patient twice.** Click Re-score twice at the same hour. Entered patients use the browser model. Historical beds replay the exported score and queue.
- **Other hospital.** Keep the test group and budget fixed. Switch which hospital trained Septris and compare its interval with SIRS.
- **Replay and try a case (demo.html).** Open *Developing sepsis* and press Play: "Septris alerts at hour 37, three hours before onset; the bars show what pushed the LightGBM part up." Then show *Quiet sepsis*: "It misses this one." In Try a case, move heart rate, then lactate: "Lactate barely moves it. That is a real weakness, and the page says so."
- **How good is it?** "About half the alerts of SIRS per case caught, but still roughly 19 false alerts in 20, and useful only for decisions at about a 12% risk or lower."
