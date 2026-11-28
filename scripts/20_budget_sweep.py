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

import numpy as np  # noqa: F401
import pandas as pd  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src import config as C  # noqa: E402
from src import simulation as S  # noqa: E402,F401

spec = importlib.util.spec_from_file_location("ev", ROOT / "scripts/03_evaluate.py")
ev = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ev)

K_VALUES = list(range(1, 11))
POLICIES = ["random", "sirs"] + [f"{H}:lgbm_gru_blend" for H in C.HOSPITALS]
METRICS = ["caught6", "false_per_shift", "caught_any", "missed"]
CSV_OUT = ROOT / "outputs/results/budget_sweep.csv"
JSON_OUT = ROOT / "web/data/budget.json"


def sweep_one_k(cohort_entry, k: int, n_boot: int) -> list[dict]:
    """Point estimate (mean over C.SIM_SEEDS) + bootstrap 2.5/97.5% for every policy at budget k."""
    raise NotImplementedError("copy the body of 19_five_review_final.main() for one (T, k)")


def check_against_existing(df) -> None:
    """Assert k in {1,2,3,5} matches outputs/results/results_table.csv and five_review_final.csv (1e-6)."""
    raise NotImplementedError


def to_web_json(df, n_boot: int) -> dict:
    """{'source', 'n_boot', T: {str(k): {'septris', 'septris_new_hospital', 'random', 'sirs'}}}; percents, 1 dp."""
    raise NotImplementedError


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--boot", type=int, default=C.N_BOOT, help="bootstrap resamples (default: same as the main evaluation)")
    args = ap.parse_args()
    rows = pd.read_parquet(ROOT / "data/processed/rows.parquet")
    patients = pd.read_csv(ROOT / "outputs/patients.csv")
    cohorts, _ = ev.build_cohorts(rows, patients)
    out = []
    for T, c in cohorts.items():
        for k in K_VALUES:
            out += sweep_one_k(c, k, args.boot)
            print(f"{T} k={k} done", flush=True)
    df = pd.DataFrame(out)
    check_against_existing(df)
    CSV_OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(CSV_OUT, index=False)
    JSON_OUT.write_text(json.dumps(to_web_json(df, args.boot)))
    print("wrote", CSV_OUT, JSON_OUT)


if __name__ == "__main__":
    main()
