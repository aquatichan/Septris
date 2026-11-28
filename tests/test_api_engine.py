import numpy as np

from api.engine import _logit


def test_logit_is_monotonic_and_finite_at_extremes():
    values = _logit(np.array([0.0, 0.1, 0.5, 0.9, 1.0]))
    assert np.all(np.isfinite(values))
    assert np.all(np.diff(values) > 0)


def test_feature_patient_id_is_accepted_by_the_feature_code():
    """Any API patient id must map to an id the feature code can parse.

    Regression: the engine used the literal id "inference_patient", which
    src.features cannot parse, so every scoring call raised ValueError.
    """
    from api.engine import FrozenLightGBMEngine as E
    from src.features import _pid_int
    import pandas as pd

    assert E._feature_patient_id([{"patient_id": "p000123"}]) == "p000123"  # dataset ids pass through
    for pid in ("MRN-88.1", "inference_patient", "a", ""):
        mapped = E._feature_patient_id([{"patient_id": pid}])
        assert mapped == E._feature_patient_id([{"patient_id": pid}])  # stable
        _pid_int(pd.Series([mapped]))  # parses without error


def test_same_history_same_score():
    """Replay the same inputs through a real frozen booster with fixture preprocessing."""
    import json
    from pathlib import Path
    from lightgbm import Booster
    from api.engine import FrozenLightGBMEngine
    from src import features as F

    root = Path(__file__).resolve().parents[1]
    history = [{"patient_id": "fixture-1", "icu_hour": h, "age": 65, "sex": 1,
                "values": {"HR": 88 + h, "Temp": 37, "SBP": 115, "O2Sat": 98, "Resp": 17}}
               for h in range(8)]
    engine = FrozenLightGBMEngine.__new__(FrozenLightGBMEngine)
    variables = json.loads((root / "outputs/variables_used.json").read_text())["used"]
    base = F.causal_base(engine._frame(history), variables)
    engine.model = Booster(model_file=str(root / "outputs/models/A_lgbm_combined.txt"))
    ranges = json.loads((root / "web/data/familiarity.json").read_text())["ranges"]
    engine.bundle = dict(variables=variables, pools=F.fit_pools(base, np.ones(len(history),bool)),
                         features=engine.model.feature_name(), familiarity=ranges, platt={"coefficient":1,"intercept":0},
                         minimum_queue_priority=0, model_name="fixture", model_version="fixture")
    assert engine.score(history) == engine.score(history)
