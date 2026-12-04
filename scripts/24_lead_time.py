"""Feature 2: lead time from first alert to recorded sepsis onset.

For each eligible sepsis patient in the held-out test set: hours between the
first hour the score reached the alert threshold (before onset) and the
recorded onset (first SepsisLabel hour + 6, src/labels.py). Same for SIRS >= 2.
Patients never alerted before onset have no lead time and count as "not
alerted" in the shares. Non-sepsis patients over their whole stay give the
false-alert side: share ever alerted and alerts per 100 patient-days
(12-hour snooze, as in scripts/23_alert_burden.py).

Thresholds come from scripts/23_alert_burden.py (both chosen on validation
patients). 95% CIs: 200 patient-level bootstrap replicates with the same
resamples as scripts/03_evaluate.py.

Also reported for "fully observed" patients (onset >= 12 h after admission),
because a patient with onset at hour 5 cannot have a 6-hour lead.

Outputs: outputs/results/lead_time.json, outputs/configs/lead_time.json,
outputs/figures/lead_time_{A,B}.png
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from src import alerts as AL, config as C  # noqa: E402

SC = ROOT / "data/processed/scores"
RES, FIG, CFG = ROOT / "outputs/results", ROOT / "outputs/figures", ROOT / "outputs/configs"
CONFIG = {"script": "scripts/24_lead_time.py", "split": "test", "n_boot": C.N_BOOT,
          "bootstrap_seed": "numpy default_rng([2026, ord(hospital), b]); same as 03_evaluate.py",
          "onset": "first SepsisLabel hour + 6", "snooze_hours": C.SNOOZE_HOURS,
          "thresholds": "operating points from outputs/results/alert_burden.json; SIRS >= 2"}
STATS = ["alerted_before_onset", "median_lead_h", "lead_q1_h", "lead_q3_h", "share_ge_3h", "share_ge_6h",
         "share_ge_12h", "share_first_alert_in_first_hour", "non_septic_share_alerted",
         "non_septic_alerts_per_100_patient_days"]


def summarize(ts, st, subset):
    point = AL.lead_summary(ts, st, subset)
    # resample all test patients (same draws as 03_evaluate.py), then keep those in the subset
    boot = AL.bootstrap(ts.hospital, ts.n, lambda idx: AL.lead_summary(ts, st, idx[np.isin(idx, subset)]))
    for m in STATS:
        point[m + "_ci"] = AL.ci([b[m] for b in boot])
    return point


def main():
    for d in (RES, FIG, CFG):
        d.mkdir(parents=True, exist_ok=True)
    CFG.joinpath("lead_time.json").write_text(json.dumps(CONFIG, indent=1))
    rows = pd.read_parquet(ROOT / "data/processed/rows.parquet")
    patients = pd.read_csv(ROOT / "outputs/patients.csv")
    ops = json.loads((RES / "alert_burden.json").read_text())["operating_points"]
    sirs = np.load(SC / "sirs.npy")
    out = {"config": CONFIG, "operating_points": ops, "hospitals": {}}
    for T in C.HOSPITALS:
        ts = AL.test_set(rows, patients, T)
        fully = patients.set_index("patient_id").loc[ts.ids, "fully_observed"].to_numpy(bool)
        everyone = np.arange(ts.n)
        # fully-observed subset keeps every non-septic patient for the false-alert side
        fo = np.flatnonzero(fully | (ts.group != "eligible_septic"))
        blend = np.load(SC / f"{T}_lgbm_gru_blend.npy")[ts.row_idx]
        policies = {
            "Septris, validation utility threshold": (blend, ops[T]["utility"]),
            "Septris, k = 5 budget threshold": (blend, ops[T]["budget"]),
            "SIRS >= 2": (sirs[ts.row_idx].astype(float), 2),
        }
        res, leads = {}, {}
        for name, (score, thr) in policies.items():
            st = AL.alert_stats(ts, score, thr)
            res[name] = {"threshold": float(thr), "all_eligible": summarize(ts, st, everyone),
                         "fully_observed": summarize(ts, st, fo)}
            leads[name] = st["first_lead"][ts.group == "eligible_septic"]
            print(T, name, {k: round(v, 3) for k, v in res[name]["all_eligible"].items() if not k.endswith("_ci")})
        out["hospitals"][T] = res
        plot(T, leads)
    (RES / "lead_time.json").write_text(json.dumps(AL.clean(out), indent=1, allow_nan=False))
    print("wrote outputs/results/lead_time.json")


def plot(T, leads):
    fig, ax = plt.subplots(figsize=(5.6, 4.2))
    x = np.arange(0, 49)
    colors = {"Septris, validation utility threshold": "#1f5fbf", "Septris, k = 5 budget threshold": "#6fa0e8",
              "SIRS >= 2": "#c0392b"}
    for name, lead in leads.items():
        ax.step(x, [(lead >= h).mean() for h in x], where="post", color=colors[name], lw=1.6, label=name)
    for h in (3, 6, 12):
        ax.axvline(h, color="0.85", lw=0.8, zorder=0)
    ax.set_xlabel("Hours before recorded onset (at least)")
    ax.set_ylabel("Share of eligible sepsis patients already alerted")
    ax.set_title(f"First-alert lead time, Hospital {T} test patients")
    ax.set_ylim(0, 1)
    ax.legend(fontsize=7, frameon=False)
    fig.tight_layout()
    fig.savefig(FIG / f"lead_time_{T}.png", dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    main()
