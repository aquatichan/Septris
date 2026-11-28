"""Side-by-side shift replay export. Task: docs/tasks/01_shift_replay.md

Runs Septris (A:lgbm_gru_blend), random and SIRS on test group A at k = 5 with
the SAME admission-order seed scripts/05_app_artifacts.py uses for the web
ward, then exports a typical / best / worst shift chosen by a written rule.

Output: web/data/replay.json
"""
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np  # noqa: F401
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src import config as C  # noqa: E402,F401
from src import simulation as S  # noqa: E402,F401

spec = importlib.util.spec_from_file_location("ev", ROOT / "scripts/03_evaluate.py")
ev = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ev)

K = 5
TEST = "A"
POLICIES = {"septris": "A:lgbm_gru_blend", "random": "random", "sirs": "sirs"}
SEED = None  # TODO: the seed scripts/05_app_artifacts.py uses for the web ward. Do not invent one.
RULE = ("typical = the shift (with >= 2 upcoming sepsis cases) whose Septris-minus-random early catches "
        "is closest to the test-set mean difference at k = 5; best / worst = max / min of the same difference")
OUT = ROOT / "web/data/replay.json"


def reviews_table(cohort, logs, schedule) -> pd.DataFrame:
    """One row per review: policy, unit_hour, shift, slot, bed, p, class (S.classify), lead."""
    raise NotImplementedError


def choose_shifts(reviews: pd.DataFrame) -> dict:
    """Apply RULE. Returns {'typical': shift_id, 'best': shift_id, 'worst': shift_id}."""
    raise NotImplementedError


def shift_payload(reviews: pd.DataFrame, shift_id: int) -> dict:
    """{'shift_id', 'start_unit_hour', 'slots': [...], 'beds': [...], 'totals': {...}} (schema in the task doc)."""
    raise NotImplementedError


def main():
    assert SEED is not None, "set SEED from scripts/05_app_artifacts.py"
    rows = pd.read_parquet(ROOT / "data/processed/rows.parquet")
    patients = pd.read_csv(ROOT / "outputs/patients.csv")
    cohorts, _ = ev.build_cohorts(rows, patients)
    cohort = cohorts[TEST]["cohort"]
    metrics, logs, schedule = S.sweep(cohort, list(POLICIES.values()), k=K, seed=SEED)
    reviews = reviews_table(cohort, logs, schedule)
    # TODO: assert per-policy early6 totals over ALL shifts == metrics[pol] counts
    picks = choose_shifts(reviews)
    payload = {"k": K, "test": TEST, "rule": RULE, "shifts": picks,
               "data": {str(s): shift_payload(reviews, s) for s in set(picks.values())}}
    OUT.write_text(json.dumps(payload))
    print("wrote", OUT, picks)


if __name__ == "__main__":
    main()
