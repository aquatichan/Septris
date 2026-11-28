"""Review budget sweep: k = 1..10 reviews per shift. Task: docs/tasks/02_budget_slider.md

Same cohorts, admission-order seeds and bootstrap resamples as
scripts/19_five_review_final.py (copy its main() loop; K becomes a loop).

Outputs: outputs/results/budget_sweep.csv, web/data/budget.json
"""
import argparse
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src import config as C  # noqa: E402
from src import simulation as S  # noqa: E402

spec = importlib.util.spec_from_file_location("ev", ROOT / "scripts/03_evaluate.py")
ev = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ev)

K_VALUES = list(range(1, 11))
POLICIES = ["random", "sirs"] + [f"{H}:lgbm_gru_blend" for H in C.HOSPITALS]
METRICS = ["caught6", "false_per_shift", "caught_any", "missed"]
CSV_OUT = ROOT / "outputs/results/budget_sweep.csv"
JSON_OUT = ROOT / "web/data/budget.json"


def point_estimates(cohort, k):
    runs = []
    for seed in C.SIM_SEEDS:
        metrics, _, _ = S.sweep(cohort, POLICIES, k=k, seed=seed)
        runs.append(pd.DataFrame.from_dict(metrics, orient="index")[["eligible", *METRICS]])
    return pd.concat(runs).groupby(level=0).mean()


def check_against_existing(points, test, k):
    """Verify all published points for these policies before bootstrapping."""
    if k not in (1, 2, 3, 5):
        return
    results = CSV_OUT.parent
    references = [pd.read_csv(results / "results_table.csv").query("subgroup == 'all'")]
    if k == 5:
        references.append(pd.read_csv(results / "five_review_final.csv"))
    for reference in references:
        rows = reference.loc[(reference.test == test) & (reference.k == k)
                             & reference.policy.isin(POLICIES)].set_index("policy")
        for policy, expected in rows.iterrows():
            for metric in ["eligible", *METRICS]:
                actual = points.at[policy, metric]
                if not np.isclose(actual, expected[metric], rtol=0, atol=1e-6):
                    raise ValueError(f"Published result mismatch: {test} k={k} {policy} "
                                     f"{metric}: expected {expected[metric]}, got {actual}")


def sweep_one_k(cohort_entry, k: int, n_boot: int) -> list[dict]:
    cohort = cohort_entry["cohort"]
    test = cohort_entry["rows"]["hospital"].iloc[0]
    points = point_estimates(cohort, k)
    check_against_existing(points, test, k)
    samples = []
    n = len(cohort_entry["ids"])
    for b in range(n_boot):
        rng = np.random.default_rng([2026, ord(test), b])
        metrics, _, _ = S.sweep(cohort, POLICIES, k=k, seed=100_000 + b,
                                resample=rng.integers(0, n, n))
        samples.extend({"policy": policy, **{m: metrics[policy][m] for m in METRICS}}
                       for policy in POLICIES)
        if (b + 1) % 50 == 0:
            print(f"{test} k={k}: bootstrap {b + 1}/{n_boot}", flush=True)
    bootstrap = pd.DataFrame(samples).groupby("policy")
    out = []
    for policy, point in points.iterrows():
        row = {"test": test, "k": k, "policy": policy, "eligible": int(point.eligible)}
        for m in METRICS:
            row[m] = point[m]
            row[f"{m}_lo"], row[f"{m}_hi"] = ev.ci(bootstrap.get_group(policy)[m])
        out.append(row)
    return out


def to_web_json(df, n_boot: int) -> dict:
    result = {"source": "scripts/20_budget_sweep.py", "n_boot": n_boot}
    for row in df.itertuples():
        group = result.setdefault(row.test, {}).setdefault(str(row.k), {})
        name = row.policy
        if ":" in name:
            name = "septris" if name.startswith(row.test + ":") else "septris_new_hospital"
        group[name] = {"caught": round(100 * row.caught6, 1),
                       "lo": round(100 * row.caught6_lo, 1),
                       "hi": round(100 * row.caught6_hi, 1),
                       "false_per_shift": round(row.false_per_shift, 2)}
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--boot", type=int, default=C.N_BOOT, help="bootstrap resamples (default: same as the main evaluation)")
    args = ap.parse_args()
    if args.boot < 1:
        ap.error("--boot must be positive")
    rows = pd.read_parquet(ROOT / "data/processed/rows.parquet")
    patients = pd.read_csv(ROOT / "outputs/patients.csv")
    cohorts, _ = ev.build_cohorts(rows, patients)
    out = []
    for T, c in cohorts.items():
        for k in K_VALUES:
            out += sweep_one_k(c, k, args.boot)
            print(f"{T} k={k} done", flush=True)
    df = pd.DataFrame(out)
    CSV_OUT.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(to_web_json(df, args.boot), allow_nan=False)
    df.to_csv(CSV_OUT, index=False)
    JSON_OUT.write_text(payload + "\n")
    print("wrote", CSV_OUT, JSON_OUT)


if __name__ == "__main__":
    main()
