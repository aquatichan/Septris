"""Rebuild hourly predictions using committed model weights and calibration constants.

Run after make data and make audit. The original LR baseline was not saved.
03_evaluate.build_cohorts accepts a policy subset so the budget sweep can run
independently of that baseline. No model or calibration is fitted here.
"""
import importlib
import json
import sys
from pathlib import Path

import lightgbm as lgb
import numpy as np
import torch
from scipy.special import expit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src import config as C, features as F, features_v2 as F2

gru = importlib.import_module("08_temporal_gru")
ensemble = importlib.import_module("09_validated_ensemble")
mix = importlib.import_module("15_final_mix")
OUT = ROOT / "outputs"
MODELS = OUT / "models"
PROCESSED = ROOT / "data/processed"
SCORES = PROCESSED / "scores"


def calibrated(scores, params):
    return expit(params["coefficient"] * ensemble.logit(scores) + params["intercept"])


def main():
    SCORES.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(2)
    df, variables = gru.load()
    bounds = gru.patient_bounds(df.patient_id.to_numpy())
    base = F.causal_base(df, variables)
    rows = df[["patient_id", "hospital", "hour", "split", "target", "in_training",
               "t_onset", "group", "hours_to_onset"]].copy()
    del df
    rows.to_parquet(PROCESSED / "rows.parquet")
    for name, scores in [("sirs", F.sirs_count(base)), ("news", F.news_score(base))]:
        np.save(SCORES / f"{name}.npy", scores.astype(np.float32))
    settings = json.loads((OUT / "ensemble_selection.json").read_text())["models"]
    selection = json.loads((OUT / "blend_selection.json").read_text())
    if selection["final"]["chosen"] != "max(L, G)":
        raise ValueError("Unsupported frozen percentile blend selection")
    for hospital in C.HOSPITALS:
        def save(name, scores):
            np.save(SCORES / f"{hospital}_{name}.npy", scores.astype(np.float32))
            print(hospital, name, len(scores), flush=True)

        home = rows.hospital == hospital
        train = (home & (rows.split == "train") & rows.in_training).to_numpy()
        val = (home & (rows.split == "val")).to_numpy()
        # Sorted observed training values used by the original deterministic gap fill.
        pools = F.fit_pools(base, train)
        for kind in ("missing", "values", "combined", "shortcuts"):
            frame = F.assemble(base, pools, kind)
            names = [kind, "queue_tuned"] if kind == "combined" else [kind]
            for name in names:
                model = lgb.Booster(model_file=str(MODELS / f"{hospital}_lgbm_{name}.txt"))
                prediction = model.predict(frame, validate_features=True, num_threads=2).astype(np.float32)
                save("lgbm_" + name, prediction)
                if name == "combined":
                    lightgbm = prediction
            del frame
        percentile_grus = []
        for name in selection["gru_ensemble"]["seeds"]:
            # These local, version-controlled checkpoints include NumPy normalization arrays.
            checkpoint = torch.load(MODELS / f"{hospital}_{name}.pt", map_location="cpu", weights_only=False)
            if checkpoint["variables"] != variables:
                raise ValueError(f"{hospital} {name}: feature order differs")
            ds = gru.PatientSequences(base, rows.target.to_numpy(), rows.in_training.to_numpy(),
                                      bounds, np.arange(len(bounds[0])), checkpoint["median"], checkpoint["scale"])
            model = gru.build_model(ds[0][0].shape[1])
            model.load_state_dict(checkpoint["state_dict"])
            prediction = gru.score(model, ds, torch.device("cpu"))
            save(name, prediction)
            percentile_grus.append(mix.pct(prediction[val], prediction))
            if name == "temporal_gru":
                gru_scores = prediction
        averaged = np.mean(percentile_grus, axis=0)
        save("temporal_gru_ens", averaged)
        save("blend", np.maximum(mix.pct(lightgbm[val], lightgbm), averaged))
        params = settings[hospital]
        weights = params["chosen"]
        save("lgbm_gru_blend", weights["alpha_lgbm"] * calibrated(lightgbm, params["lgbm_platt"])
             + weights["alpha_gru"] * calibrated(gru_scores, params["gru_platt"]))

    rescore_v2(base, rows)


def rescore_v2(base, rows):
    inference = importlib.import_module("07_v2_train")
    extra = F2.extra_base(base)
    for hospital in C.HOSPITALS:
        train = ((rows.hospital == hospital) & (rows.split == "train") & rows.in_training).to_numpy()
        pools = F.fit_pools(base, train)
        pools2 = F2.fit_pools_v2(extra, train)
        model = lgb.Booster(model_file=str(MODELS / f"{hospital}_lgbm_v2.txt"))
        prediction = inference.predict_all(model, base, extra, pools, pools2)
        np.save(SCORES / f"{hospital}_lgbm_v2.npy", prediction)
        print(hospital, "lgbm_v2", len(prediction), flush=True)


if __name__ == "__main__":
    main()
