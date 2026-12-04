"""Score raw hourly records with the frozen Septris models (no fitting).

Mirrors scripts/00_rescore_frozen.py for a subset of patients, so the
robustness test and the demo can score perturbed or synthetic records with
exactly the deployed LightGBM, GRU, Platt constants and blend weights.
"""

from __future__ import annotations

import importlib.util
import json
from functools import lru_cache
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd

from . import features as F
from .alerts import platt

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
MODELS = OUT / "models"


def _module(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / file)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@lru_cache(None)
def gru_module():
    return _module("gru08", "08_temporal_gru.py")


def variables() -> list[str]:
    return json.loads((OUT / "variables_used.json").read_text())["used"]


def load_hourly(patient_ids=None) -> pd.DataFrame:
    df = pd.read_parquet(ROOT / "data/processed/hourly.parquet")
    if patient_ids is not None:
        df = df[df["patient_id"].isin(set(patient_ids))]
    return df.sort_values(["patient_id", "hour"], kind="stable").reset_index(drop=True)


@lru_cache(None)
def pools(hospital: str) -> dict:
    """Gap-fill pools from the hospital's training rows (as in 00_rescore_frozen)."""
    rows = pd.read_parquet(ROOT / "data/processed/rows.parquet",
                           columns=["patient_id", "hospital", "split", "in_training"])
    train_ids = rows.loc[(rows.hospital == hospital) & (rows.split == "train"), "patient_id"].unique()
    df = load_hourly(train_ids)
    base = F.causal_base(df, variables())
    keep = rows[rows.patient_id.isin(set(train_ids))]
    assert (keep["patient_id"].to_numpy() == df["patient_id"].to_numpy()).all()
    return F.fit_pools(base, keep["in_training"].to_numpy(bool))


@lru_cache(None)
def settings(hospital: str) -> dict:
    return json.loads((OUT / "ensemble_selection.json").read_text())["models"][hospital]


@lru_cache(None)
def booster(hospital: str) -> lgb.Booster:
    return lgb.Booster(model_file=str(MODELS / f"{hospital}_lgbm_combined.txt"))


def lgbm_features(base: dict, hospital: str) -> pd.DataFrame:
    return F.assemble(base, pools(hospital), "combined")


def score_lgbm(base: dict, hospital: str, contrib: bool = False):
    X = lgbm_features(base, hospital)
    pred = booster(hospital).predict(X, validate_features=True, num_threads=2).astype(np.float32)
    if not contrib:
        return pred
    shap = booster(hospital).predict(X, pred_contrib=True, num_threads=2)
    return pred, shap, X


def score_gru(base: dict, hospital: str) -> np.ndarray:
    import torch
    gru = gru_module()
    ck = torch.load(MODELS / f"{hospital}_temporal_gru.pt", map_location="cpu", weights_only=False)
    if ck["variables"] != base["variables"]:
        raise ValueError("feature order differs")
    bounds = gru.patient_bounds(base["pid"])
    n = base["n"]
    ds = gru.PatientSequences(base, np.zeros(n, np.int8), np.ones(n, bool), bounds,
                              np.arange(len(bounds[0])), ck["median"], ck["scale"])
    model = gru.build_model(ds[0][0].shape[1])
    model.load_state_dict(ck["state_dict"])
    return gru.score(model, ds, torch.device("cpu"))


def blend(lgbm_raw, gru_raw, hospital: str) -> np.ndarray:
    s = settings(hospital)
    w = s["chosen"]
    return (w["alpha_lgbm"] * platt(lgbm_raw, s["lgbm_platt"])
            + w["alpha_gru"] * platt(gru_raw, s["gru_platt"])).astype(np.float32)


def score_all(df: pd.DataFrame, hospital: str) -> dict:
    base = F.causal_base(df, variables())
    lg = score_lgbm(base, hospital)
    gr = score_gru(base, hospital)
    return {"base": base, "lgbm": lg, "gru": gr, "blend": blend(lg, gr, hospital)}
