"""Feature 3a: where Septris is weaker, by hospital, age band and sex.

Hourly AUROC and AUPRC (label: onset within the next 12 hours) on held-out
test patients, for the home Septris blend, the blend trained at the other
hospital, and SIRS. 95% CIs from 200 patient-level bootstrap replicates (same
resamples as scripts/03_evaluate.py; resampled patients outside the subgroup
are dropped). Differences between subgroups or models (e.g. men minus women)
are taken inside each replicate, so both arms use the same resampled
patients. Age bands: under 45, 45 to under 65, 65 and over. Sex is the
dataset's Gender field (0 = female, 1 = male, per the PhysioNet 2019 docs).

A subgroup is flagged "too small to trust" when it has fewer than 30 eligible
sepsis patients or its AUROC interval is wider than 0.15.

Outputs: outputs/results/subgroups.json, outputs/configs/subgroups.json,
outputs/figures/subgroups_auroc.png
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from src import alerts as AL, config as C  # noqa: E402

SC = ROOT / "data/processed/scores"
RES, FIG, CFG = ROOT / "outputs/results", ROOT / "outputs/figures", ROOT / "outputs/configs"
MIN_CASES, MAX_CI_WIDTH = 30, 0.15
CONFIG = {"script": "scripts/25_subgroups.py", "split": "test", "n_boot": C.N_BOOT,
          "bootstrap_seed": "numpy default_rng([2026, ord(hospital), b]); same as 03_evaluate.py",
          "age_bands": ["<45", "45-64", ">=65"], "sex": {"0": "female", "1": "male"},
          "too_small_rule": f"< {MIN_CASES} eligible sepsis patients or AUROC CI wider than {MAX_CI_WIDTH}"}


def groups(p):
    age, sex = p["age"].to_numpy(), p["gender"].to_numpy()
    return {"all": np.ones(len(p), bool), "age <45": age < 45, "age 45-64": (age >= 45) & (age < 65),
            "age >=65": age >= 65, "female": sex == 0, "male": sex == 1}


def metrics(ts, score, members):
    """Point AUROC/AUPRC, CIs, and the per-replicate values (NaN when a
    replicate has one class) so paired differences can be taken later."""
    sel = np.flatnonzero(members)
    rr = AL.expand(ts, sel)
    y, s = ts.y[rr], score[rr]
    point = {"auroc": roc_auc_score(y, s), "auprc": average_precision_score(y, s)}
    boot = {"auroc": [], "auprc": []}
    for b in range(C.N_BOOT):
        idx = AL.boot_indices(ts.hospital, ts.n, b)
        rr = AL.expand(ts, idx[members[idx]])
        if ts.y[rr].min() == ts.y[rr].max():
            boot["auroc"].append(np.nan)
            boot["auprc"].append(np.nan)
            continue
        boot["auroc"].append(roc_auc_score(ts.y[rr], score[rr]))
        boot["auprc"].append(average_precision_score(ts.y[rr], score[rr]))
    return {**point, "auroc_ci": AL.ci(boot["auroc"]), "auprc_ci": AL.ci(boot["auprc"]),
            "positive_rate": float(y.mean())}, {k: np.array(v) for k, v in boot.items()}


def diff(T, a, b, pa, pb, ba, bb, what):
    """a - b on the same bootstrap replicates (same resampled patients)."""
    return {"test_hospital": T, "comparison": what, "a": a, "b": b,
            "auroc_diff": pa["auroc"] - pb["auroc"], "auroc_diff_ci": AL.ci(ba["auroc"] - bb["auroc"]),
            "auprc_diff": pa["auprc"] - pb["auprc"], "auprc_diff_ci": AL.ci(ba["auprc"] - bb["auprc"])}


def main():
    for d in (RES, FIG, CFG):
        d.mkdir(parents=True, exist_ok=True)
    CFG.joinpath("subgroups.json").write_text(json.dumps(CONFIG, indent=1))
    rows = pd.read_parquet(ROOT / "data/processed/rows.parquet")
    patients = pd.read_csv(ROOT / "outputs/patients.csv")
    sirs = np.load(SC / "sirs.npy")
    out = {"config": CONFIG, "results": [], "paired_differences": []}
    for T in C.HOSPITALS:
        O = "B" if T == "A" else "A"
        ts = AL.test_set(rows, patients, T)
        p = patients.set_index("patient_id").loc[ts.ids]
        scores = {"Septris (home)": np.load(SC / f"{T}_lgbm_gru_blend.npy")[ts.row_idx],
                  f"Septris trained at {O}": np.load(SC / f"{O}_lgbm_gru_blend.npy")[ts.row_idx],
                  "SIRS count": sirs[ts.row_idx].astype(float)}
        cache = {}
        for g, members in groups(p).items():
            members = members & (ts.lens > 0)
            size = {"patients": int(members.sum()),
                    "eligible_sepsis_patients": int((members & (ts.group == "eligible_septic")).sum()),
                    "patient_hours": int(ts.lens[members].sum())}
            for model, s in scores.items():
                m, bt = metrics(ts, s, members)
                cache[(g, model)] = (m, bt)
                width = m["auroc_ci"][1] - m["auroc_ci"][0]
                small = size["eligible_sepsis_patients"] < MIN_CASES or width > MAX_CI_WIDTH
                out["results"].append({"test_hospital": T, "subgroup": g, "model": model, **size, **m,
                                       "too_small_to_trust": bool(small)})
                print(T, g, model, size["eligible_sepsis_patients"], round(m["auroc"], 3),
                      [round(x, 3) for x in m["auroc_ci"]], "SMALL" if small else "")
        home, other = "Septris (home)", f"Septris trained at {O}"
        pairs = [("male", home, "female", home, "men minus women, home model"),
                 ("male", other, "female", other, "men minus women, other hospital's model")]
        for g in ("all", "age <45", "age 45-64", "age >=65", "female", "male"):
            pairs.append((g, home, g, other, f"home minus other hospital's model, {g}"))
            pairs.append((g, home, g, "SIRS count", f"Septris (home) minus SIRS, {g}"))
        pairs += [("age <45", home, "age >=65", home, "under 45 minus 65 and over, home model")]
        for ga, ma, gb, mb, what in pairs:
            (pa, ba), (pb, bb) = cache[(ga, ma)], cache[(gb, mb)]
            d = diff(T, f"{ma}, {ga}", f"{mb}, {gb}", pa, pb, ba, bb, what)
            out["paired_differences"].append(d)
            print("  ", what, round(d["auroc_diff"], 3), [round(x, 3) for x in d["auroc_diff_ci"]])
    (RES / "subgroups.json").write_text(json.dumps(AL.clean(out), indent=1, allow_nan=False))
    plot(out["results"])


def plot(results):
    df = pd.DataFrame(results)
    df = df[df.model.str.startswith("Septris (home)") | (df.model == "SIRS count")]
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.8), sharey=True)
    for ax, T in zip(axes, C.HOSPITALS):
        d = df[df.test_hospital == T]
        labels = list(dict.fromkeys(d.subgroup))
        for k, (model, col) in enumerate([("Septris (home)", "#1f5fbf"), ("SIRS count", "#c0392b")]):
            m = d[d.model == model].set_index("subgroup").loc[labels]
            yv = np.arange(len(labels)) + (k - 0.5) * 0.3
            lo = m.auroc - [c[0] for c in m.auroc_ci]
            hi = [c[1] for c in m.auroc_ci] - m.auroc
            ax.errorbar(m.auroc, yv, xerr=[lo, hi], fmt="o", color=col, ms=4, capsize=2, label=model)
            for y_, small, x in zip(yv, m.too_small_to_trust, m.auroc):
                if small:
                    ax.annotate("small", (x, y_), xytext=(6, -3), textcoords="offset points", fontsize=6, color="0.4")
        ax.set_yticks(range(len(labels)), [f"{l} (n={int(d[(d.subgroup == l)].eligible_sepsis_patients.iloc[0])})" for l in labels])
        ax.axvline(0.5, color="0.8", lw=0.8)
        ax.set_title(f"Hospital {T} test patients", fontsize=10)
        ax.set_xlabel("Hourly AUROC (95% CI)")
        ax.invert_yaxis()
    axes[0].legend(fontsize=7, frameon=False, loc="lower left")
    fig.suptitle("AUROC by subgroup (n = eligible sepsis patients)", fontsize=10)
    fig.tight_layout()
    fig.savefig(FIG / "subgroups_auroc.png", dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    main()
