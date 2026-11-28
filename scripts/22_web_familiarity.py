"""Export Hospital A web guard from the same training rows and rule as the API bundle exporter."""
import importlib
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from api.engine import CRITICAL_FRESHNESS_HOURS, CRITICAL_VITALS
from src import config as C, features as F, data_io as D

def export(df, variables, base):
    train = ((df.hospital == "A") & (df.split == "train") & df.in_training).to_numpy()
    current = base["current"]
    # Same observed causal values and quantiles as scripts/11_export_model_bundle.py.
    ranges = {v: np.nanquantile(current[train, i], [.01, .99]).tolist()
              for i, v in enumerate(variables)}
    ids = sorted(pd.read_parquet(ROOT / "app/artifacts/beds.parquet", columns=["patient_id"]).patient_id.unique())
    flags = []
    states = []
    lookup = {}
    critical = [variables.index(v) for v in CRITICAL_VITALS]
    bounds = np.asarray(list(ranges.values()))
    groups = df.groupby("patient_id", sort=False).indices
    for pid in ids:
        sequence = []
        for i in groups[pid]:
            values = current[i]
            missing = [variables[j] for j in critical if np.isnan(values[j]) or base["since"][i,j] > CRITICAL_FRESHNESS_HOURS]
            outside = np.flatnonzero((values < bounds[:, 0]) | (values > bounds[:, 1]))
            # Only store details needed to explain a warning.
            warnings = [(variables[j], float(values[j])) for j in outside] if not missing and len(outside) >= 2 else []
            key = (tuple(missing), tuple(warnings))
            if key not in lookup:
                lookup[key] = len(states)
                states.append({"missing": missing, "outside": [
                    {"variable": v, "value": round(x, 4), "lo": ranges[v][0], "hi": ranges[v][1]} for v,x in warnings]})
            sequence.append(lookup[key])
        flags.append(sequence)
    payload = dict(critical=CRITICAL_VITALS, freshness=CRITICAL_FRESHNESS_HOURS, ranges=ranges,
                   states=states, ward=flags, vitals=D.VITALS, vitalStale=C.VITAL_STALE_HOURS, labStale=C.LAB_STALE_HOURS)
    (ROOT / "web/data/familiarity.json").write_text(json.dumps(payload, separators=(",",":"), allow_nan=False))


if __name__ == "__main__":
    hourly, variables = importlib.import_module("08_temporal_gru").load()
    export(hourly, variables, F.causal_base(hourly, variables))
