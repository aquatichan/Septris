"""Feature 3b: robustness of the frozen Septris models to missing and noisy data.

At prediction time only (models, gap-fill pools, calibration and blend
weights are all frozen), the raw hourly records of the held-out test
patients are perturbed and re-scored with src/rescore.py:

  drop labs     each recorded lab value removed with probability 10/30/50%
                (as if never drawn: the carry-forward and missingness
                features change accordingly)
  drop vitals   same for vital signs
  noise vitals  Gaussian noise added to each recorded vital, SD = 10% or 25%
                of that vital's SD in the home hospital's training rows

Each condition is repeated with 3 fixed seeds. Reported: hourly AUROC and
AUPRC of the Septris blend, its LightGBM part and SIRS, plus the alert rate
(alerts per 100 patient-days, 12-hour snooze) and sensitivity at the
validation-utility operating point from scripts/23_alert_burden.py.

Outputs: outputs/results/robustness.json, outputs/configs/robustness.json,
outputs/figures/robustness.png
"""
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from src import alerts as AL, config as C, features as F, rescore as R  # noqa: E402
from src.data_io import LABS, VITALS  # noqa: E402

RES, FIG, CFG = ROOT / "outputs/results", ROOT / "outputs/figures", ROOT / "outputs/configs"
REPEATS = (0, 1, 2)
CONDITIONS = [("baseline", None, 0.0)] \
    + [(f"drop labs {int(p * 100)}%", "drop_labs", p) for p in (0.1, 0.3, 0.5)] \
    + [(f"drop vitals {int(p * 100)}%", "drop_vitals", p) for p in (0.1, 0.3, 0.5)] \
    + [(f"noise vitals {int(p * 100)}% SD", "noise_vitals", p) for p in (0.1, 0.25)]
CONFIG = {"script": "scripts/26_robustness.py", "split": "test", "repeats": list(REPEATS),
          "seed": "numpy default_rng([2026, ord(hospital), condition_index, repeat])",
          "conditions": [c[0] for c in CONDITIONS],
          "noise_sd": "fraction of the vital's SD over observed values in home training rows",
          "operating_point": "validation utility threshold (outputs/results/alert_burden.json)",
          "models": "frozen; only the input records are perturbed"}


def perturb(df, kind, p, sd, rng):
    df = df.copy()
    cols = [v for v in (LABS if kind == "drop_labs" else VITALS) if v in R.variables()]
    for v in cols:
        x = df[v].to_numpy(float, copy=True)
        obs = ~np.isnan(x)
        if kind in ("drop_labs", "drop_vitals"):
            x[obs & (rng.random(len(x)) < p)] = np.nan
        else:
            x[obs] += rng.normal(0, p * sd[v], obs.sum())
        df[v] = x
    return df


def evaluate(out, ts_mask, y, pat, T, thr, ts):
    s, lg, sirs = out["blend"][ts_mask], out["lgbm"][ts_mask], F.sirs_count(out["base"])[ts_mask]
    st = AL.alert_stats(ts, s, thr)
    row = AL.table_row(ts, st)
    return {"auroc": roc_auc_score(y, s), "auprc": average_precision_score(y, s),
            "lgbm_auroc": roc_auc_score(y, lg), "sirs_auroc": roc_auc_score(y, sirs),
            "alerts_per_100_patient_days": row["alerts_per_100_patient_days"],
            "sensitivity": row["sensitivity"], "ppv": row["ppv"]}


def main():
    for d in (RES, FIG, CFG):
        d.mkdir(parents=True, exist_ok=True)
    CFG.joinpath("robustness.json").write_text(json.dumps(CONFIG, indent=1))
    rows = pd.read_parquet(ROOT / "data/processed/rows.parquet")
    patients = pd.read_csv(ROOT / "outputs/patients.csv")
    ops = json.loads((RES / "alert_burden.json").read_text())["operating_points"]
    var = R.variables()
    result = {"config": CONFIG, "hospitals": {}}
    for T in C.HOSPITALS:
        ts = AL.test_set(rows, patients, T)
        df = R.load_hourly(ts.ids)
        test_rows = np.flatnonzero(((rows.hospital == T) & (rows.split == "test")).to_numpy())
        assert (rows.patient_id.to_numpy()[test_rows] == df.patient_id.to_numpy()).all()
        keep = np.isin(test_rows, ts.row_idx)
        pools = R.pools(T)
        sd = {v: float(np.std(pools["current"][var.index(v)])) for v in VITALS if v in var}
        thr = ops[T]["utility"]
        stored = np.load(ROOT / f"data/processed/scores/{T}_lgbm_gru_blend.npy")[ts.row_idx]
        res = []
        for ci_, (name, kind, p) in enumerate(CONDITIONS):
            for rep in (REPEATS if kind else (0,)):
                rng = np.random.default_rng([2026, ord(T), ci_, rep])
                d = df if kind is None else perturb(df, kind, p, sd, rng)
                out = R.score_all(d, T)
                if kind is None:
                    gap = float(np.abs(out["blend"][keep] - stored).max())
                    assert gap < 1e-5, f"baseline rescoring differs from stored scores by {gap}"
                m = evaluate(out, keep, ts.y, ts.pat, T, thr, ts)
                res.append({"condition": name, "kind": kind or "baseline", "fraction": p, "repeat": rep, **m})
                print(time.strftime("%H:%M:%S"), T, name, rep, {k: round(v, 3) for k, v in m.items()}, flush=True)
        df_res = pd.DataFrame(res)
        summary = []
        base = df_res[df_res.kind == "baseline"].iloc[0]
        for name, g in df_res.groupby("condition", sort=False):
            r = {"condition": name, "repeats": int(len(g))}
            for m in ("auroc", "auprc", "lgbm_auroc", "sirs_auroc", "alerts_per_100_patient_days", "sensitivity", "ppv"):
                r[m + "_mean"] = float(g[m].mean())
                r[m + "_min"], r[m + "_max"] = float(g[m].min()), float(g[m].max())
                r[m + "_change"] = float(g[m].mean() - base[m])
            summary.append(r)
        result["hospitals"][T] = {"operating_threshold": thr, "runs": res, "summary": summary}
    (RES / "robustness.json").write_text(json.dumps(AL.clean(result), indent=1, allow_nan=False))
    plot(result)
    print("wrote outputs/results/robustness.json")


def plot(result):
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.6))
    for T, col in zip(C.HOSPITALS, ("#1f5fbf", "#e67e22")):
        s = pd.DataFrame(result["hospitals"][T]["summary"])
        y = np.arange(len(s))
        axes[0].errorbar(s.auroc_mean, y + (0.15 if T == "B" else -0.15),
                         xerr=[s.auroc_mean - s.auroc_min, s.auroc_max - s.auroc_mean], fmt="o", ms=4, color=col,
                         label=f"Hospital {T}")
        axes[1].errorbar(s.alerts_per_100_patient_days_mean, y + (0.15 if T == "B" else -0.15),
                         xerr=[s.alerts_per_100_patient_days_mean - s.alerts_per_100_patient_days_min,
                               s.alerts_per_100_patient_days_max - s.alerts_per_100_patient_days_mean],
                         fmt="o", ms=4, color=col, label=f"Hospital {T}")
    for ax in axes:
        ax.set_yticks(y, s.condition)
        ax.invert_yaxis()
    axes[1].set_yticklabels([])
    axes[0].set_xlabel("Hourly AUROC (mean, min-max of 3 repeats)")
    axes[1].set_xlabel("Alerts per 100 patient-days at operating point")
    axes[0].legend(fontsize=7, frameon=False)
    fig.suptitle("Septris with data removed or noised at prediction time (models frozen)", fontsize=10)
    fig.tight_layout()
    fig.savefig(FIG / "robustness.png", dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    main()
