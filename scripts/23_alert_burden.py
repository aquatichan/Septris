"""Feature 1: alert burden, calibration and decision curves for Septris.

Reads the frozen hourly scores (data/processed/scores/*.npy); fits nothing.
Evaluated on the held-out test patients of each hospital, the same split as
docs/results.md, with the home model (Septris = calibrated LightGBM + GRU
blend) and, alongside, the model trained at the other hospital.

Unit: one patient-hour of a test patient before sepsis onset (in_training
rows, as in hourly_metrics.csv). Label: onset within the next 12 hours.

Alerts: an alert fires at hour h if the score is >= threshold and the patient
had no alert in the previous 12 hours (the repo's 12-hour review snooze).
Sensitivity: share of eligible sepsis patients whose score reached the
threshold at some hour 0-12 h before onset. PPV: share of alerts fired 0-12 h
before onset. Alerts per 100 patient-days counts alerts over all evaluable
patient-hours.

Operating points, all chosen on validation patients (no test outcome used):
  utility  threshold maximising the official PhysioNet utility on home
           validation rows (outputs/results/utility_scores.csv, 03_evaluate.py)
  budget   threshold giving 50 alerts per 100 patient-days on home
           validation patients = the k = 5 review budget (5 reviews x 2
           shifts / 20 beds = 0.5 per patient-day). Computed here on
           validation rows only.
  matched  thresholds giving the same alerts per 100 patient-days as
           SIRS >= 2 and SIRS >= 3 on home validation patients, so Septris
           and SIRS are compared at (nearly) equal alarm burden.
Paired differences (Septris minus comparator) use the same patient resamples
for both arms, so their CIs account for the shared patients.

qSOFA: the dataset has no mental-status/GCS field, so full qSOFA cannot be
computed. We report "qSOFA without mentation": positive when RR >= 22 and
SBP <= 100 on carried-forward values (the two criteria that exist).

Outputs: outputs/results/alert_burden.json, outputs/configs/alert_burden.json,
outputs/figures/calibration_{A,B}.png, outputs/figures/decision_curve_{A,B}.png
"""
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from src import alerts as AL, config as C, features as F, rescore as R  # noqa: E402
from src.labels import ELIGIBLE  # noqa: E402

SC = ROOT / "data/processed/scores"
RES, FIG, CFG = ROOT / "outputs/results", ROOT / "outputs/figures", ROOT / "outputs/configs"
TABLE_THRESHOLDS = [round(0.05 * i, 2) for i in range(1, 11)]       # 0.05 ... 0.50
DCA_GRID = [round(0.005 * i, 3) for i in range(1, 101)]            # 0.005 ... 0.500
BUDGET_ALERTS_PER_100_DAYS = 100 * 5 * 2 / C.BEDS                   # k = 5 review budget
SIRS_CUTS = [1, 2, 3, 4]
CONFIG = {
    "script": "scripts/23_alert_burden.py", "split": "test", "unit": "patient-hour before onset (in_training)",
    "label": "sepsis onset within the next 12 hours", "n_boot": C.N_BOOT,
    "bootstrap_seed": "numpy default_rng([2026, ord(hospital), b]); same patient resamples as 03_evaluate.py",
    "snooze_hours": C.SNOOZE_HOURS, "calibration_bins": AL.N_BINS, "calibration_binning": "equal-frequency",
    "table_thresholds": TABLE_THRESHOLDS, "dca_grid": DCA_GRID,
    "budget_alerts_per_100_patient_days": BUDGET_ALERTS_PER_100_DAYS,
    "sirs_primary_cut": 2, "qsofa": "RR >= 22 and SBP <= 100; GCS not in the dataset",
}


def log(m):
    print(time.strftime("%H:%M:%S"), m, flush=True)


def qsofa_partial(ids) -> np.ndarray:
    """RR >= 22 and SBP <= 100 on carried-forward current values (0/1/2)."""
    base = F.causal_base(R.load_hourly(ids), R.variables())
    var = base["variables"]
    with np.errstate(invalid="ignore"):
        rr = base["current"][:, var.index("Resp")] >= 22
        sbp = base["current"][:, var.index("SBP")] <= 100
    return rr.astype(int) + sbp.astype(int), F.sirs_count(base)


def val_set(rows, patients, H):
    """Home validation patients, in the same TestSet form."""
    return AL.test_set(rows.assign(split=np.where(rows.split == "val", "test", "x")), patients, H)


def rate_of(ts, score, thr):
    st = AL.alert_stats(ts, score, thr)
    return 100 * st["alerts"].sum() / (st["rows"].sum() / 24)


def threshold_for_rate(vs, s, rate) -> float:
    """Septris threshold giving `rate` alerts per 100 patient-days on validation rows (bisection)."""
    lo, hi = 0.0, 1.0
    for _ in range(30):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if rate_of(vs, s, mid) > rate else (lo, mid)
    return hi


def paired(ts, st_a, st_b, name_a, name_b):
    """Paired bootstrap differences (a - b) of the alert-table metrics on the same patient resamples."""
    metrics = ("sensitivity", "ppv", "alerts_per_100_patient_days", "alerts_per_case_caught")
    pa, pb = AL.table_row(ts, st_a), AL.table_row(ts, st_b)
    diffs = {m: [] for m in metrics}
    for b in range(C.N_BOOT):
        idx = AL.boot_indices(ts.hospital, ts.n, b)
        ra, rb = AL.table_row(ts, st_a, idx), AL.table_row(ts, st_b, idx)
        for m in metrics:
            diffs[m].append(ra[m] - rb[m])
    out = {"a": name_a, "b": name_b}
    for m in metrics:
        out[m + "_a"], out[m + "_b"] = pa[m], pb[m]
        out[m + "_diff"] = pa[m] - pb[m]
        out[m + "_diff_ci"] = AL.ci(diffs[m])
    return out


def table_for(ts, score, thresholds, label):
    out = []
    for name, thr in thresholds:
        st = AL.alert_stats(ts, score, thr)
        r = {"score": label, "threshold_name": name, "threshold": float(thr), **AL.table_row(ts, st)}
        boot = AL.bootstrap(ts.hospital, ts.n, lambda idx: AL.table_row(ts, st, idx))
        for m in ("sensitivity", "ppv", "alerts_per_100_patient_days", "alerts_per_case_caught"):
            r[m + "_ci"] = AL.ci([b[m] for b in boot])
        out.append(r)
    return out


def calibration_block(ts, name, p, y):
    boot_ece, boot_brier = [], []
    for b in range(C.N_BOOT):
        rr = AL.expand(ts, AL.boot_indices(ts.hospital, ts.n, b))
        boot_ece.append(AL.ece(p[rr], y[rr]))
        boot_brier.append(AL.brier(p[rr], y[rr]))
    return {"model": name, "ece": AL.ece(p, y), "ece_ci": AL.ci(boot_ece),
            "brier": AL.brier(p, y), "brier_ci": AL.ci(boot_brier),
            "mean_predicted": float(p.mean()), "observed_rate": float(y.mean()),
            "observed_to_expected": float(y.mean() / p.mean()),
            "brier_of_constant_prevalence": AL.brier(np.full(len(y), y.mean()), y),
            "curve": AL.calibration_curve(p, y)}


def decision_curves(ts, flags: dict):
    """flags: name -> function(pt) giving a boolean over rows."""
    y, n = ts.y, len(ts.y)
    prev = y.mean()
    curves, per_patient = {}, {}
    for name, f in flags.items():
        tp_m, fp_m = [], []
        for pt in DCA_GRID:
            tp, fp = AL.per_patient_tp_fp(ts, f(pt))
            tp_m.append(tp)
            fp_m.append(fp)
        per_patient[name] = (np.array(tp_m), np.array(fp_m))
        curves[name] = [AL.net_benefit(t.sum(), f_.sum(), n, pt) for t, f_, pt in zip(tp_m, fp_m, DCA_GRID)]
    curves["treat_all"] = [prev - (1 - prev) * pt / (1 - pt) for pt in DCA_GRID]
    curves["treat_none"] = [0.0] * len(DCA_GRID)
    return curves, per_patient


def paired_nb_diff(ts, per_patient, a, b):
    """Bootstrap 95% CIs at every grid threshold of
       NB(a) - NB(b)  and  NB(a) - max(NB(b), treat-all, treat-none)."""
    pts = np.array(DCA_GRID)
    w = pts / (1 - pts)
    rows = ts.lens.astype(float)
    pos = np.bincount(ts.pat, weights=ts.y, minlength=ts.n)
    diffs, best = [], []
    for bi in range(C.N_BOOT):
        idx = AL.boot_indices(ts.hospital, ts.n, bi)
        n = rows[idx].sum()
        prev = pos[idx].sum() / n
        nb = {}
        for k in (a, b):
            tp, fp = per_patient[k]
            nb[k] = tp[:, idx].sum(1) / n - fp[:, idx].sum(1) / n * w
        treat_all = prev - (1 - prev) * w
        diffs.append(nb[a] - nb[b])
        best.append(nb[a] - np.maximum.reduce([nb[b], treat_all, np.zeros_like(w)]))
    d, e = np.array(diffs), np.array(best)
    return (np.percentile(d, 2.5, axis=0), np.percentile(d, 97.5, axis=0),
            np.percentile(e, 2.5, axis=0), np.percentile(e, 97.5, axis=0))


def ranges(mask):
    """Contiguous [lo, hi] threshold ranges where mask is True."""
    out, start = [], None
    for pt, m in zip(DCA_GRID + [None], list(mask) + [False]):
        if m and start is None:
            start = pt
        if not m and start is not None:
            out.append([start, prev])
            start = None
        prev = pt
    return out


def main():
    for d in (RES, FIG, CFG):
        d.mkdir(parents=True, exist_ok=True)
    CFG.joinpath("alert_burden.json").write_text(json.dumps(CONFIG, indent=1))
    rows = pd.read_parquet(ROOT / "data/processed/rows.parquet")
    patients = pd.read_csv(ROOT / "outputs/patients.csv")
    utility = pd.read_csv(RES / "utility_scores.csv")
    sirs_all = np.load(SC / "sirs.npy")
    blend = {H: np.load(SC / f"{H}_lgbm_gru_blend.npy") for H in C.HOSPITALS}
    op = {}
    for H in C.HOSPITALS:
        u = utility[(utility.train == H) & (utility.test == H) & (utility.model == "lgbm_gru_blend")]
        vs = val_set(rows, patients, H)
        sv = blend[H][vs.row_idx]
        sirs_v = sirs_all[vs.row_idx].astype(float)
        op[H] = {"utility": float(u.threshold.iloc[0]),
                 "budget": threshold_for_rate(vs, sv, BUDGET_ALERTS_PER_100_DAYS)}
        # alert-matched to SIRS: same alerts per 100 patient-days as SIRS >= c, on validation patients
        for c in (2, 3):
            op[H][f"matched_sirs_ge_{c}"] = threshold_for_rate(vs, sv, rate_of(vs, sirs_v, c))
        log(f"{H} operating points {op[H]}")

    result = {"config": CONFIG, "operating_points": op, "hospitals": {}}
    for T in C.HOSPITALS:
        O = "B" if T == "A" else "A"
        ts = AL.test_set(rows, patients, T)
        y = ts.y.astype(float)
        idx = ts.row_idx
        q, sirs_check = qsofa_partial(ts.ids)
        # qsofa_partial scores every row of these patients; keep the evaluable ones
        all_rows = np.flatnonzero(((rows.hospital == T) & (rows.split == "test")).to_numpy())
        keep = np.isin(all_rows, idx)
        q = q[keep]
        assert np.array_equal(sirs_check[keep], sirs_all[idx]), "SIRS recomputation differs from sirs.npy"
        sirs = sirs_all[idx]
        settings = R.settings(T)
        lg_raw = np.load(SC / f"{T}_lgbm_combined.npy")[idx].astype(float)
        gr_raw = np.load(SC / f"{T}_temporal_gru.npy")[idx].astype(float)
        models = {
            "Septris (home blend)": blend[T][idx].astype(float),
            f"Septris from Hospital {O} (transfer)": blend[O][idx].astype(float),
            "LightGBM, raw": lg_raw,
            "LightGBM, Platt-calibrated": AL.platt(lg_raw, settings["lgbm_platt"]),
            "GRU, raw": gr_raw,
            "GRU, Platt-calibrated": AL.platt(gr_raw, settings["gru_platt"]),
        }
        log(f"[{T}] calibration")
        calib = [calibration_block(ts, k, v, y) for k, v in models.items()]

        log(f"[{T}] threshold tables")
        sep = models["Septris (home blend)"]
        tr = models[f"Septris from Hospital {O} (transfer)"]
        tables = {
            "septris": table_for(ts, sep, [(f"{t:.2f}", t) for t in TABLE_THRESHOLDS]
                                 + [("operating point: validation utility", op[T]["utility"]),
                                    ("operating point: k = 5 budget", op[T]["budget"]),
                                    ("alert-matched to SIRS >= 2", op[T]["matched_sirs_ge_2"]),
                                    ("alert-matched to SIRS >= 3", op[T]["matched_sirs_ge_3"])], "Septris (home blend)"),
            "septris_transfer": table_for(ts, tr, [("source operating point: validation utility", op[O]["utility"]),
                                                   ("source operating point: k = 5 budget", op[O]["budget"])],
                                          f"Septris from Hospital {O}"),
            "sirs": table_for(ts, sirs.astype(float), [(f"SIRS >= {c}", c) for c in SIRS_CUTS], "SIRS count"),
            "qsofa_without_mentation": table_for(ts, q.astype(float), [("RR >= 22 and SBP <= 100", 2)],
                                                 "qSOFA without mentation"),
        }

        log(f"[{T}] paired differences")
        st = lambda score, thr: AL.alert_stats(ts, score, thr)  # noqa: E731
        sirs_f = sirs.astype(float)
        comparisons = [
            ("Septris, validation utility", st(sep, op[T]["utility"]), "SIRS >= 2", st(sirs_f, 2)),
            ("Septris, k = 5 budget", st(sep, op[T]["budget"]), "SIRS >= 2", st(sirs_f, 2)),
            ("Septris, alert-matched to SIRS >= 2", st(sep, op[T]["matched_sirs_ge_2"]), "SIRS >= 2", st(sirs_f, 2)),
            ("Septris, alert-matched to SIRS >= 3", st(sep, op[T]["matched_sirs_ge_3"]), "SIRS >= 3", st(sirs_f, 3)),
            (f"Septris from Hospital {O}, source validation utility", st(tr, op[O]["utility"]),
             "Septris (home), validation utility", st(sep, op[T]["utility"])),
        ]
        paired_diffs = [paired(ts, sa, sb, a, b) for a, sa, b, sb in comparisons]

        log(f"[{T}] decision curves")
        flags = {
            "septris": lambda pt: sep >= pt,
            "septris_transfer": lambda pt: tr >= pt,
            "lightgbm_calibrated": lambda pt, s=models["LightGBM, Platt-calibrated"]: s >= pt,
            "gru_calibrated": lambda pt, s=models["GRU, Platt-calibrated"]: s >= pt,
            "sirs_ge_2": lambda pt: sirs >= 2,
            "qsofa_without_mentation": lambda pt: q >= 2,
        }
        curves, per_patient = decision_curves(ts, flags)
        lo, hi, ulo, uhi = paired_nb_diff(ts, per_patient, "septris", "sirs_ge_2")
        nb_s = np.array(curves["septris"])
        nb_sirs = np.array(curves["sirs_ge_2"])
        nb_all = np.array(curves["treat_all"])
        summary = {
            "useful_range_ci": ranges(ulo > 0),
            "useful_range_definition": "95% bootstrap CI of NB(Septris) - max(NB(SIRS>=2), NB(alert everyone), 0) above 0",
            "point_estimate_beats_sirs": ranges(nb_s > nb_sirs),
            "ci_beats_sirs": ranges(lo > 0),
            "septris_above_treat_none_and_treat_all": ranges((nb_s > 0) & (nb_s > nb_all)),
            "septris_net_benefit_not_positive": ranges(nb_s <= 0),
            "sirs_ge_2_above_treat_none": ranges(nb_sirs > 0),
        }
        result["hospitals"][T] = {
            "patients": int(ts.n), "eligible_sepsis_patients": int((ts.group == ELIGIBLE).sum()),
            "evaluable_patient_hours": int(len(y)), "positive_hour_rate": float(y.mean()),
            "calibration": calib, "threshold_tables": tables, "paired_differences": paired_diffs,
            "decision_curve": {"thresholds": DCA_GRID, "net_benefit": curves,
                               "septris_minus_sirs_ci": [[float(a), float(b)] for a, b in zip(lo, hi)],
                               "septris_minus_best_alternative_ci": [[float(a), float(b)] for a, b in zip(ulo, uhi)],
                               "summary": summary},
        }
        plot_calibration(T, calib)
        plot_dca(T, curves, ulo)
        log(f"[{T}] done: {summary}")
    (RES / "alert_burden.json").write_text(json.dumps(AL.clean(result), indent=1, allow_nan=False))
    log("wrote outputs/results/alert_burden.json")


def plot_calibration(T, calib):
    fig, ax = plt.subplots(figsize=(5.2, 4.6))
    top = 0
    for c in calib:
        if "raw" in c["model"]:
            continue
        x = [b["mean_predicted"] for b in c["curve"]]
        yv = [b["observed"] for b in c["curve"]]
        top = max(top, max(x), max(yv))
        ax.plot(x, yv, marker="o", ms=3, lw=1.4, label=f"{c['model']} (ECE {c['ece']:.3f})")
    ax.plot([0, top], [0, top], color="0.6", lw=1, ls="--", label="perfect calibration")
    ax.set_xlabel("Mean predicted risk (10 equal-size bins)")
    ax.set_ylabel("Observed share with onset in next 12 h")
    ax.set_title(f"Calibration, Hospital {T} test patients")
    ax.legend(fontsize=7, frameon=False)
    fig.tight_layout()
    fig.savefig(FIG / f"calibration_{T}.png", dpi=150)
    plt.close(fig)


def plot_dca(T, curves, ulo):
    fig, ax = plt.subplots(figsize=(6, 4.4))
    x = np.array(DCA_GRID)
    style = {"septris": ("Septris (home)", "#1f5fbf", "-"), "septris_transfer": ("Septris (other hospital's model)", "#1f5fbf", ":"),
             "sirs_ge_2": ("SIRS >= 2", "#c0392b", "-"), "qsofa_without_mentation": ("qSOFA w/o mentation", "#8e44ad", "-"),
             "treat_all": ("Alert on everyone", "0.45", "--"), "treat_none": ("Alert on no one", "0.2", "-")}
    for k, (lab, col, ls) in style.items():
        ax.plot(x, curves[k], color=col, ls=ls, lw=1.5, label=lab)
    beats = ulo > 0
    if beats.any():
        ax.fill_between(x, 0, max(max(curves["septris"]), 1e-4), where=beats, color="#1f5fbf", alpha=0.08,
                        label="Septris beats SIRS, all and none (95% CI)")
    ymax = max(max(curves["septris"]), max(curves["treat_all"][:1])) * 1.15
    ax.set_ylim(-ymax * 0.3, ymax)
    ax.set_xlim(0, 0.3)
    ax.set_xlabel("Threshold probability (risk at which an alert is worth it)")
    ax.set_ylabel("Net benefit per patient-hour")
    ax.set_title(f"Decision curve, Hospital {T} test patients")
    ax.legend(fontsize=7, frameon=False)
    fig.tight_layout()
    fig.savefig(FIG / f"decision_curve_{T}.png", dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    main()
