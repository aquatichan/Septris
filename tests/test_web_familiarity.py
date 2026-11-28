import json
from pathlib import Path
import pickle

import numpy as np
import pandas as pd
import pytest

from api.engine import CRITICAL_VITALS, CRITICAL_FRESHNESS_HOURS
from src import config as C, data_io as D

ROOT = Path(__file__).resolve().parents[1]
GUARD = ROOT / "web/data/familiarity.json"


def test_web_guard_matches_server_contract():
    guard = json.loads(GUARD.read_text())
    assert guard["critical"] == list(CRITICAL_VITALS)
    assert guard["freshness"] == CRITICAL_FRESHNESS_HOURS
    assert guard["vitalStale"] == C.VITAL_STALE_HOURS
    assert guard["labStale"] == C.LAB_STALE_HOURS


def test_web_ranges_match_bundle_or_original_training_rows():
    ranges = json.loads(GUARD.read_text())["ranges"]
    bundle = ROOT / "outputs/models/A_lgbm_combined.bundle.pkl"
    if bundle.exists():
        with bundle.open("rb") as f:
            expected = pickle.load(f)["familiarity"]
        assert ranges == {k: list(v) for k,v in expected.items()}
        return
    processed = ROOT / "data/processed"
    if not (processed / "hourly.parquet").exists():
        pytest.skip("requires the original bundle or reconstructed training rows")
    rows = pd.read_parquet(processed / "rows.parquet", columns=["patient_id","hospital","split","in_training"])
    mask = (rows.hospital == "A") & (rows.split == "train") & rows.in_training
    hourly = pd.read_parquet(processed / "hourly.parquet", columns=["patient_id","hour",*ranges],
                             filters=[("hospital","==","A")]).sort_values(["patient_id","hour"])
    hourly = hourly[hourly.patient_id.isin(rows.patient_id[mask].unique())].reset_index(drop=True)
    # The in-training cutoff may fall inside a stay; retain earlier hourly context for the carry-forward.
    eligible_rows = rows[rows.patient_id.isin(hourly.patient_id.unique())].in_training.to_numpy()
    for name, limits in ranges.items():
        stale = C.VITAL_STALE_HOURS if name in D.VITALS else C.LAB_STALE_HOURS
        current = hourly.groupby("patient_id",sort=False)[name].ffill(limit=stale)
        observed = current[eligible_rows].dropna().to_numpy(np.float32)
        np.testing.assert_array_equal(np.quantile(observed,[.01,.99]), limits)
