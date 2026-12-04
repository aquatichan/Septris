# Pre-registration

Committed before any model was trained or any test-set number was computed.
The git timestamp of this file is the freeze time. Values are also in
`src/config.py`.

**Rule:** nothing in this table changes after the first external test
result. Any bug-forced change is logged at the bottom with the reason and time.

| Frozen item | Value |
| --- | --- |
| Data | PhysioNet/CinC Challenge 2019 training sets A (20,336 patients) and B (20,000) |
| Onset | T_onset = first hour with SepsisLabel = 1, plus 6 hours |
| Eligibility | Non-septic; uncertain onset (label already 1 in the first row: excluded from training and timing metrics, reviews reported separately); eligible septic (label turns on after the first row); fully observed (eligible, onset ≥ 12 h after first row) as a sensitivity denominator |
| Training target | 1 for hours T_onset − 12 ≤ h < T_onset; 0 otherwise; hours at/after onset removed from training |
| Splits | Per hospital, 70/15/15 train/val/test by patient, stratified on ever-septic, seed 2026 |
| Comparisons | A→A, B→B, A→B, B→A; external always compared with the home model on the same test patients |
| Cross-hospital variable rule | Drop a variable observed for < 1% of patients at one hospital but not the other (result: EtCO2). The stricter 1%-of-patient-hours version is reported in `outputs/availability.csv` |
| Feature sets | Values-only, missingness-only, combined (definitions in `src/features.py`) |
| Excluded fields | ICULOS, HospAdmTime, Unit1, Unit2 (shortcut ablation only) |
| Imputation | Within-patient carry-forward; stale after 6 h (vitals) or 24 h (labs); then a draw from the training hospital's observed values, indexed by a hash of (patient, hour, variable) |
| Model | LightGBM, binary objective, early stopping on validation log-loss (50 rounds, max 2,000) |
| Search | 6 configurations: num_leaves {15, 31, 63} × learning_rate {0.03, 0.06}; min_data_in_leaf 200, feature_fraction 0.8, lambda_l2 1, positive-class weight = negatives ÷ positives in training |
| Selection | Highest validation PR-AUC on the home hospital only |
| Logistic regression | Current carried-forward values plus age and sex, standardized, balanced class weights |
| Clinical rules | SIRS count and NEWS-inspired score on current values; missing values score 0; no consciousness field; NEWS treats FiO2 > 0.21 as supplemental oxygen (FiO2 > 1 read as percent) |
| Policy | k review slots per 12-hour shift, evenly spaced (offsets ⌊i·12/k⌋); 12-hour snooze after a review; ties broken at random |
| Primary budget | k = 3 per 20 beds (Tier 1: k = 1, 2, 5 for random-k, SIRS and LightGBM combined) |
| Primary metric | Share of eligible septic patients whose review came 6–12 hours before onset |
| Review classes | Early (0 < lead ≤ 12), early 6 h+ (6 ≤ lead ≤ 12), late (lead ≤ 0), false (non-septic or lead > 12), uncertain (uncertain-onset group) |
| Simulation | Full-cohort sweep, 20 beds, admission orders seeds 1–5; every test patient passes through once |
| Intervals | 200 patient-level bootstrap replicates (resample test patients, new admission order, all policies on the same replicate); 2.5th and 97.5th percentiles; paired differences inside each replicate |
| Failure cases | Miss: eligible septic patient never caught early by LightGBM combined at A→A with the most hours in its 12-hour window. False alert: patient with the most false reviews by LightGBM combined at A→A |
| Before-new-testing signal | First hour within 24 h before onset where lactate, WBC, pH or PaCO2 appears after ≥ 12 h unmeasured, or ≥ 2 labs are new in the same hour; frequency checked on training patients only before test results are opened |

## Deviations log

| When (Central) | Change | Reason |
| --- | --- | --- |
| Sat Nov 14, 00:31 | Validation rows get the same positive-class weight as training rows when computing the early-stopping log-loss | With weighted training and unweighted validation, validation log-loss rose from the first round (class weighting inflates predicted probabilities), so every LightGBM fit stopped after 1 round. No test-set result had been computed. Model selection is still by validation PR-AUC, which weighting does not affect |
| Sat Nov 14, 10:12 | Post-hoc version 2 (SOFA, 24 h trends, baseline changes, local adaptation) built and compared with version 1 on validation patients only | Asked whether the model could be improved after seeing version 1. Rule fixed beforehand: test version 2 only if it beats version 1 on the review-slot metric at both hospitals on validation. It did not (A +0.3, B −4.0 points), so version 2 was never run on the test set and version 1 stands. See docs/version2_attempt.md |
| Sat Nov 14, 10:25 | Exploratory zero-shot test of the frozen version 1 models on the eICU demo (third hospital system) | Asked for more data. The eICU onset label is an approximation, fixed in scripts/08_eicu_external.py before any model was scored on eICU. Reported separately as exploratory; it does not change any version 1 result. See docs/eicu_external.md |
| Sat Nov 14, 10:55 | Exploratory label-free check of the frozen version 1 models on PhysioNet 2012 (in-hospital death) | Team downloaded more open data. Different outcome (death, not sepsis); reported separately; changes no version 1 result. See docs/challenge2012_check.md |
| Sat Nov 14, 12:40 | Miheer's masked temporal GRU (scripts/08_temporal_gru.py) evaluated with the same splits, simulator and bootstrap | Exploratory comparator added by a teammate after version 1 results were known. Its own early stopping uses home validation PR-AUC only. Reported alongside version 1; see docs/model_mix.md |
| Sat Nov 14, 12:41 | First mix rule (weighted average of the two models' validation percentiles, w in {0, .25, .5, .75, 1}, chosen by mean validation catch share over both hospitals and k = 3, 5) picked w = 0, the GRU alone | Asked to find the best mix of the two models. Rule written before any mix was scored on test patients |
| Sat Nov 14, 12:50 | Two more candidates added to the mix rule ("max": the higher of the two percentiles; "alternate": slots take turns), rule re-run on validation only; it picked "max" (33.94% vs 33.88% for the GRU alone, a near-tie) | The test-set comparison of the single models showed they catch largely different patients, which motivated candidates that can use both. The choice was still made on validation patients only, so the test number for the mix was not used to pick it; it is a post-hoc demo model, and version 1 LightGBM stays the pre-registered result |
| Sat Nov 14, 13:00 | Rule fixed before training: two more GRU seeds (2027, 2028) are trained with Miheer's unchanged recipe. The GRU inside the mix is replaced by the average of the three seeds' validation percentiles only if that new mix beats the current mix on the same validation criterion (mean catch share over both hospitals, k = 3 and 5, seeds 1-5). Otherwise the current mix stays | Seed ensembles usually rank more steadily; the decision again uses validation patients only |
| Sat Nov 14, 16:45 | Miheer's two further candidates (LightGBM with hyperparameters chosen on the validation review queue; a Platt-calibrated LightGBM + GRU blend) compared with the current mix and 7 other combinations in scripts/15_final_mix.py, on validation patients only | Asked to find the best way to combine everything. Same validation rule as before. The current mix, max(LightGBM, 3-seed GRU), stayed best (35.2% vs 34.4% with the queue-tuned LightGBM and 33.6% for the Platt blend), so nothing changed. A bug in the queue-tuned training code (undefined variable) was fixed first. Test numbers for the two candidates are reported in docs/model_mix.md for information only |
| Sat Nov 14, 21:50 | "Septris Lite" (scripts/16_lite_model.py): a small LightGBM on 9 current readings plus age and sex, exported to run in the browser | Used only to score patients typed into the 3D app by hand, where no hourly history exists. It is not part of any reported result; its own test AUROC (0.68 vs 0.79 for the full mix at Hospital A) is shown in the app |
| Sun Nov 15, 18:30 | Main reporting budget changed from 3 to 5 reviews per 20-bed shift for the final calibrated blend; 3 per shift is still reported next to it (scripts/19_five_review_final.py) | The team plans around 5 careful chart reviews per shift and the app already ran at 5. The blend weight was chosen at k = 3 on validation patients only and was not re-tuned; the k = 5 run uses the same cohorts, admission orders and bootstrap resamples as the k = 3 evaluation. This is a post-hoc change to which budget is headlined, not to any model or test result |
| Fri Dec 4, 00:15–01:10 | Post-hoc alert analyses of the frozen final blend: calibration, decision curves, alert table, first-alert lead time, subgroup AUROC with paired differences, missing/noisy-input robustness (scripts/23–26), and a synthetic-patient demo (scripts/27) | Asked to evaluate Septris as an alarm for a hackathon. Not pre-registered. No model, calibration or blend weight changed; every alert threshold comes from validation patients (validation utility, k = 5 alert rate, or the SIRS alert rate) or is fixed in advance (0.05–0.50 grid). Reported in docs/results.md under clearly marked post-hoc sections; no earlier result changes |
