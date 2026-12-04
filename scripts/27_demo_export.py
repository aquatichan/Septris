"""Feature 4: data for the no-install demo page (web/demo.html).

1. Four SYNTHETIC patients written by us from typical ICU ranges (no real
   record is copied; the scenario, including whether sepsis develops, is
   part of the design). Each is scored hour by hour with the frozen Hospital A
   models exactly as the evaluation does (src/rescore.py): the full Septris
   blend, its LightGBM part, and TreeSHAP contributions of the LightGBM part
   (LightGBM pred_contrib, log-odds), summed per clinical variable.
2. The frozen Hospital A LightGBM (outputs/models/A_lgbm_combined.txt) as
   JSON, plus each synthetic patient's raw record and gap-fill draws, so the
   page can rebuild features and score edited cases in the browser
   (web/src/demo/model.js). Python reference scores for unedited and edited
   cases are written too; web/tests/demo.test.mjs checks the browser model
   reproduces them.
3. A small summary of the evaluation (numbers copied from
   outputs/results/{alert_burden,lead_time,subgroups,robustness}.json) and
   copies of the figures, for the page's "How good is it?" tab.

Outputs: web/data/demo.json, web/data/demo_model.json, web/data/eval_summary.json,
web/assets/eval/*.png
"""
import json
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src import alerts as AL, config as C, features as F, rescore as R  # noqa: E402
from src.data_io import LABS, SHORTCUTS, VITALS  # noqa: E402

H = "A"   # the demo uses the Hospital A models
WEB = ROOT / "web"
RES = ROOT / "outputs/results"
SEED = 2026
LABEL = {"HR": "Heart rate", "O2Sat": "SpO2", "Temp": "Temperature", "SBP": "Systolic BP", "MAP": "Mean arterial pressure",
         "DBP": "Diastolic BP", "Resp": "Respiratory rate", "BaseExcess": "Base excess", "HCO3": "Bicarbonate",
         "FiO2": "FiO2", "pH": "pH", "PaCO2": "PaCO2", "SaO2": "SaO2", "AST": "AST", "BUN": "BUN",
         "Alkalinephos": "Alkaline phosphatase", "Calcium": "Calcium", "Chloride": "Chloride",
         "Creatinine": "Creatinine", "Bilirubin_direct": "Direct bilirubin", "Glucose": "Glucose",
         "Lactate": "Lactate", "Magnesium": "Magnesium", "Phosphate": "Phosphate", "Potassium": "Potassium",
         "Bilirubin_total": "Total bilirubin", "TroponinI": "Troponin I", "Hct": "Haematocrit", "Hgb": "Haemoglobin",
         "PTT": "PTT", "WBC": "White cell count", "Fibrinogen": "Fibrinogen", "Platelets": "Platelets"}
UNITS = {"HR": "bpm", "O2Sat": "%", "Temp": "°C", "SBP": "mmHg", "MAP": "mmHg", "DBP": "mmHg", "Resp": "/min",
         "Lactate": "mmol/L", "WBC": "×10⁹/L", "Creatinine": "mg/dL", "Platelets": "×10⁹/L", "Glucose": "mg/dL",
         "BUN": "mg/dL", "Hgb": "g/dL", "Potassium": "mmol/L", "HCO3": "mmol/L", "pH": "", "FiO2": "fraction"}
# Fields the try-a-case sliders expose: (variable, min, max, step)
SLIDERS = [("HR", 40, 180, 1), ("MAP", 40, 120, 1), ("SBP", 60, 200, 1), ("Resp", 6, 45, 1), ("Temp", 34.0, 41.0, 0.1),
           ("O2Sat", 80, 100, 1), ("Lactate", 0.5, 10.0, 0.1), ("WBC", 1.0, 35.0, 0.1), ("Creatinine", 0.3, 6.0, 0.1),
           ("Platelets", 20, 450, 1)]


# ---------------- synthetic scenarios ----------------

def path(hours, keys, noise, rng, decimals=0):
    """Piecewise-linear trajectory through (hour, value) keypoints plus noise."""
    hs, vs = zip(*keys)
    x = np.interp(np.arange(hours), hs, vs) + rng.normal(0, noise, hours)
    return np.round(x, decimals)


def labs_at(hours, times, keys, rng, noise, decimals=1):
    col = np.full(hours, np.nan)
    hs, vs = zip(*keys)
    for t in times:
        if t < hours:
            col[t] = round(float(np.interp(t, hs, vs) + rng.normal(0, noise)), decimals)
    return col


SCENARIOS = [
    {"id": "sepsis", "pid": "p900001", "title": "Developing sepsis", "age": 67, "sex": 1, "hours": 44, "onset_hour": 40,
     "kind": "sepsis",
     "story": "67-year-old man admitted after abdominal surgery. Stable for the first day, then heart rate, temperature "
              "and breathing rate climb, blood pressure drifts down, and the team starts drawing lactate and cultures "
              "more often. In this scenario sepsis onset is written in at hour 40.",
     "vitals": {"HR": [(0, 84), (18, 86), (30, 104), (43, 122)], "Temp": [(0, 37.0), (20, 37.2), (32, 38.4), (43, 38.9)],
                "Resp": [(0, 17), (20, 18), (32, 24), (43, 29)], "SBP": [(0, 128), (22, 124), (34, 104), (43, 94)],
                "MAP": [(0, 86), (22, 83), (34, 70), (43, 62)], "DBP": [(0, 65), (22, 63), (34, 54), (43, 47)],
                "O2Sat": [(0, 97), (24, 97), (36, 94), (43, 91)]},
     "labs": {"times": [2, 14, 26, 30, 34, 37, 40, 42],
              "WBC": [(0, 9.5), (20, 10.5), (34, 16.0), (43, 18.5)], "Lactate": [(0, 1.2), (24, 1.4), (34, 2.6), (43, 3.9)],
              "Creatinine": [(0, 0.9), (24, 1.0), (36, 1.6), (43, 1.9)], "Platelets": [(0, 230), (24, 210), (43, 128)],
              "Glucose": [(0, 120), (43, 165)], "BUN": [(0, 16), (43, 30)], "Hgb": [(0, 11.5), (43, 10.6)],
              "Potassium": [(0, 4.1), (43, 4.6)], "HCO3": [(0, 24), (43, 18)], "pH": [(0, 7.40), (43, 7.31)]}},
    {"id": "false_alarm", "pid": "p900002", "title": "False alarm", "age": 54, "sex": 0, "hours": 36, "onset_hour": None,
     "kind": "false_alarm",
     "story": "54-year-old woman after a long orthopaedic operation. Fever, fast heart rate and a raised white count "
              "in the first hours (a normal response to surgery), with extra labs drawn, then everything settles. "
              "In this scenario she never develops sepsis.",
     "vitals": {"HR": [(0, 112), (8, 110), (16, 92), (35, 80)], "Temp": [(0, 38.4), (8, 38.3), (18, 37.3), (35, 36.9)],
                "Resp": [(0, 23), (8, 22), (18, 17), (35, 16)], "SBP": [(0, 108), (10, 112), (35, 124)],
                "MAP": [(0, 72), (10, 76), (35, 84)], "DBP": [(0, 55), (10, 58), (35, 64)],
                "O2Sat": [(0, 95), (12, 97), (35, 98)]},
     "labs": {"times": [1, 4, 8, 12, 24],
              "WBC": [(0, 14.5), (12, 12.5), (35, 9.8)], "Lactate": [(0, 2.2), (12, 1.3), (35, 1.0)],
              "Creatinine": [(0, 0.8), (35, 0.8)], "Platelets": [(0, 210), (35, 200)], "Glucose": [(0, 150), (35, 115)],
              "BUN": [(0, 14), (35, 13)], "Hgb": [(0, 10.2), (35, 10.0)], "Potassium": [(0, 3.9), (35, 4.0)],
              "HCO3": [(0, 23), (35, 25)], "pH": [(0, 7.37), (35, 7.41)]}},
    {"id": "stable", "pid": "p900003", "title": "Stable patient", "age": 72, "sex": 0, "hours": 36, "onset_hour": None,
     "kind": "stable",
     "story": "72-year-old woman monitored after a fall. Normal vital signs, routine morning labs. "
              "In this scenario she never develops sepsis.",
     "vitals": {"HR": [(0, 76), (35, 74)], "Temp": [(0, 36.8), (35, 36.9)], "Resp": [(0, 16), (35, 16)],
                "SBP": [(0, 134), (35, 130)], "MAP": [(0, 90), (35, 88)], "DBP": [(0, 68), (35, 67)],
                "O2Sat": [(0, 97), (35, 97)]},
     "labs": {"times": [3, 27],
              "WBC": [(0, 7.2), (35, 7.0)], "Lactate": [(0, 1.0), (35, 1.0)], "Creatinine": [(0, 0.9), (35, 0.9)],
              "Platelets": [(0, 250), (35, 245)], "Glucose": [(0, 105), (35, 100)], "BUN": [(0, 15), (35, 15)],
              "Hgb": [(0, 12.4), (35, 12.3)], "Potassium": [(0, 4.2), (35, 4.1)], "HCO3": [(0, 25), (35, 25)],
              "pH": [(0, 7.41), (35, 7.40)]}},
    {"id": "quiet_sepsis", "pid": "p900004", "title": "Quiet sepsis (hard case)", "age": 84, "sex": 1, "hours": 40,
     "onset_hour": 36, "kind": "sepsis",
     "story": "84-year-old man with few labs drawn. No fever: his temperature drifts low, heart rate rises only a "
              "little, blood pressure sags slowly and one late lactate is mildly raised. In this scenario sepsis "
              "onset is written in at hour 36. Older patients often present like this.",
     "vitals": {"HR": [(0, 82), (20, 84), (39, 97)], "Temp": [(0, 36.6), (20, 36.3), (39, 35.7)],
                "Resp": [(0, 18), (39, 21)], "SBP": [(0, 122), (20, 116), (39, 102)], "MAP": [(0, 80), (20, 76), (39, 68)],
                "DBP": [(0, 60), (20, 57), (39, 51)], "O2Sat": [(0, 96), (39, 94)]},
     "labs": {"times": [4, 30],
              "WBC": [(0, 8.0), (39, 9.5)], "Lactate": [(0, 1.5), (39, 2.4)], "Creatinine": [(0, 1.2), (39, 1.5)],
              "Platelets": [(0, 190), (39, 160)], "Glucose": [(0, 110), (39, 125)], "BUN": [(0, 24), (39, 32)],
              "Hgb": [(0, 11.0), (39, 10.7)], "Potassium": [(0, 4.3), (39, 4.5)], "HCO3": [(0, 24), (39, 22)],
              "pH": [(0, 7.40), (39, 7.36)]}},
]
NOISE = {"HR": 2.0, "Temp": 0.1, "Resp": 1.0, "SBP": 3.0, "MAP": 2.0, "DBP": 2.0, "O2Sat": 0.6}
DEC = {"Temp": 1}
LAB_NOISE = {"WBC": 0.3, "Lactate": 0.1, "Creatinine": 0.05, "Platelets": 6, "Glucose": 6, "BUN": 1, "Hgb": 0.2,
             "Potassium": 0.1, "HCO3": 0.6, "pH": 0.01}
LAB_DEC = {"pH": 2, "Platelets": 0, "Glucose": 0, "BUN": 0, "HCO3": 0}


def build_record(sc, rng) -> pd.DataFrame:
    n = sc["hours"]
    cols = {"patient_id": [sc["pid"]] * n, "hospital": [H] * n, "hour": np.arange(n)}
    for v in VITALS + LABS:
        cols[v] = np.full(n, np.nan)
    for v, keys in sc["vitals"].items():
        x = path(n, keys, NOISE[v], rng, DEC.get(v, 0))
        cols[v] = np.minimum(x, 100) if v == "O2Sat" else x
    for v, keys in sc["labs"].items():
        if v != "times":
            cols[v] = labs_at(n, sc["labs"]["times"], keys, rng, LAB_NOISE[v], LAB_DEC.get(v, 1))
    cols["Age"] = np.full(n, float(sc["age"]))
    cols["Gender"] = np.full(n, sc["sex"])
    for s in SHORTCUTS:
        cols[s] = np.full(n, np.nan)
    cols["ICULOS"] = np.arange(1, n + 1, dtype=float)
    cols["SepsisLabel"] = np.zeros(n, int)
    return pd.DataFrame(cols)


# ---------------- SHAP grouping ----------------

def group_of(name: str) -> str:
    if name == "m_labs_24h":
        return "Number of labs in last 24 h"
    if name == "shock_index":
        return "Shock index (HR / SBP)"
    if name in ("age", "sex"):
        return {"age": "Age", "sex": "Sex"}[name]
    if name.startswith("m_"):
        v = name[2:].rsplit("_", 1)[0]
        return f"{LABEL[v]}: when last measured"
    v = name if name in LABEL else name.rsplit("_", 1)[0]   # HR, HR_delta, HR_min6 ...
    return f"{LABEL[v]}: value"


def tree_json(booster):
    """Flat arrays per tree: f (feature, -1 = leaf), t (threshold), l, r, v (leaf value), c (cover)."""
    trees = []
    for info in booster.dump_model()["tree_info"]:
        f, t, l, r, v, c = [], [], [], [], [], []

        def add(node):
            i = len(f)
            for a in (f, t, l, r, v, c):
                a.append(None)
            if "leaf_value" in node:
                f[i], t[i], l[i], r[i], v[i], c[i] = -1, 0, -1, -1, node["leaf_value"], node["leaf_count"]
                return i
            assert node["decision_type"] == "<=" and node["missing_type"] == "None"
            f[i], t[i], v[i], c[i] = node["split_feature"], node["threshold"], 0, node["internal_count"]
            l[i] = add(node["left_child"])
            r[i] = add(node["right_child"])
            return i
        add(info["tree_structure"])
        trees.append({"f": f, "t": t, "l": l, "r": r, "v": v, "c": c})
    return trees


def fills(base, pools, variables):
    pid, hour = base["pid"], base["hour"]
    cur = [F._fill(np.full(base["n"], np.nan, np.float32), pools["current"][j], pid, hour, 1000 + j).tolist()
           for j in range(len(variables))]
    dl = {v: F._fill(np.full(base["n"], np.nan, np.float32), pools["delta"][j], pid, hour, 2000 + j).tolist()
          for j, v in enumerate(variables) if v in base["vitals"]}
    return cur, dl


def nan_to_none(a):
    return [None if (x is None or (isinstance(x, float) and np.isnan(x))) else x for x in a]


def main():
    rng = np.random.default_rng(SEED)
    variables = R.variables()
    booster = R.booster(H)
    names = booster.feature_name()
    groups = sorted(set(group_of(n) for n in names))
    gidx = np.array([groups.index(group_of(n)) for n in names])
    ab = json.loads((RES / "alert_burden.json").read_text())
    blend_thr = ab["operating_points"][H]["utility"]
    util = pd.read_csv(RES / "utility_scores.csv")
    raw_thr = float(util[(util.train == H) & (util.test == H) & (util.model == "lgbm_combined")].threshold.iloc[0])
    lgbm_platt = R.settings(H)["lgbm_platt"]
    lgbm_thr = float(AL.platt(np.array([raw_thr]), lgbm_platt)[0])
    pools = R.pools(H)

    patients, checks = [], []
    for sc in SCENARIOS:
        df = build_record(sc, rng)
        out = R.score_all(df, H)
        lg_prob, contrib, X = R.score_lgbm(out["base"], H, contrib=True)
        g = np.zeros((len(df), len(groups)))
        for k in range(len(names)):
            g[:, gidx[k]] += contrib[:, k]
        cur_fill, delta_fill = fills(out["base"], pools, variables)
        snooze_until, alerts = -1, []
        for h, s in enumerate(out["blend"]):
            if s >= blend_thr and h >= snooze_until:
                alerts.append(h)
                snooze_until = h + C.SNOOZE_HOURS
        patients.append({
            "id": sc["id"], "pid": sc["pid"], "title": sc["title"], "kind": sc["kind"], "story": sc["story"],
            "age": sc["age"], "sex": sc["sex"], "hours": sc["hours"], "onset_hour": sc["onset_hour"],
            "raw": {v: nan_to_none(df[v].tolist()) for v in variables},
            "septris": [round(float(x), 5) for x in out["blend"]],
            "lgbm": [round(float(AL.platt(np.array([x]), lgbm_platt)[0]), 5) for x in lg_prob],
            "alerts": alerts,
            "shap": [[round(float(x), 4) for x in row] for row in g],
            "shap_base": round(float(contrib[0, -1]), 5),
            "fill_current": cur_fill, "fill_delta": delta_fill,
        })
        # Python reference for the browser model: every hour unedited, plus edited cases
        checks.append({"id": sc["id"], "edits": {}, "hour": None,
                       "lgbm_raw_prob": [float(x) for x in lg_prob]})
        for h, edits in [(sc["hours"] - 1, {"HR": 140, "Lactate": 4.5}), (10, {"Temp": 35.2, "MAP": 55, "WBC": 2.0}),
                         (sc["hours"] // 2, {"Resp": 30, "O2Sat": 88, "Platelets": 60, "Creatinine": 3.1})]:
            d2 = df.copy()
            for v, x in edits.items():
                d2.loc[d2.hour == h, v] = x
            b2 = F.causal_base(d2, variables)
            p2, c2, X2 = R.score_lgbm(b2, H, contrib=True)
            checks.append({"id": sc["id"], "edits": edits, "hour": h, "lgbm_raw_prob": float(p2[h]),
                           "features": [float(x) for x in X2.iloc[h].to_numpy()],
                           "shap": [float(x) for x in c2[h]]})
        # how much each slider can move the LightGBM part at the last hour (15 values across its range)
        last = sc["hours"] - 1
        resp = {}
        for v, lo, hi, _ in SLIDERS:
            risks = []
            for x in np.linspace(lo, hi, 15):
                d2 = df.copy()
                d2.loc[d2.hour == last, v] = round(float(x), 1)
                p2 = R.score_lgbm(F.causal_base(d2, variables), H)[last]
                risks.append(float(AL.platt(np.array([p2]), lgbm_platt)[0]))
            resp[v] = {"min": min(risks), "max": max(risks)}
        patients[-1]["slider_response"] = resp
        print(sc["id"], "max Septris", round(float(out["blend"].max()), 3), "alerts at", alerts)

    demo = {
        "note": "Synthetic patients written from typical ICU ranges; no real patient record. Scores from the frozen "
                "Hospital A models (scripts/27_demo_export.py).",
        "hospital": H, "variables": variables, "vitals": [v for v in VITALS if v in variables],
        "labs": [v for v in LABS if v in variables], "labels": LABEL, "units": UNITS,
        "stale_hours": {"vital": C.VITAL_STALE_HOURS, "lab": C.LAB_STALE_HOURS}, "roll_hours": C.ROLL_HOURS,
        "snooze_hours": C.SNOOZE_HOURS,
        "septris_threshold": blend_thr, "lgbm_threshold": lgbm_thr, "lgbm_platt": lgbm_platt,
        "blend_weights": R.settings(H)["chosen"], "groups": groups,
        "sliders": [{"var": v, "min": a, "max": b, "step": s} for v, a, b, s in SLIDERS],
        "patients": patients,
    }
    demo["slider_response_points"] = {
        v: max(p["slider_response"][v]["max"] - p["slider_response"][v]["min"] for p in patients) for v, *_ in SLIDERS}
    (WEB / "data/demo.json").write_text(json.dumps(demo, separators=(",", ":"), allow_nan=False))
    model = {"source": f"outputs/models/{H}_lgbm_combined.txt", "features": names, "groups_of_features": gidx.tolist(),
             "trees": tree_json(booster)}
    (WEB / "data/demo_model.json").write_text(json.dumps(model, separators=(",", ":")))
    (ROOT / "web/tests/demo_reference.json").write_text(json.dumps(checks, separators=(",", ":")))
    write_eval_summary()
    for d in ("data/demo.json", "data/demo_model.json"):
        print(d, (WEB / d).stat().st_size // 1024, "KB")


def write_eval_summary():
    ab = json.loads((RES / "alert_burden.json").read_text())
    lt = json.loads((RES / "lead_time.json").read_text())
    sg = json.loads((RES / "subgroups.json").read_text())
    rb = json.loads((RES / "robustness.json").read_text()) if (RES / "robustness.json").exists() else None
    out = {"source": "scripts/27_demo_export.py from outputs/results/*.json", "hospitals": {}}
    for T in C.HOSPITALS:
        h = ab["hospitals"][T]
        tab = {r["threshold_name"]: r for r in h["threshold_tables"]["septris"]}
        sirs = {r["threshold_name"]: r for r in h["threshold_tables"]["sirs"]}
        op = tab["operating point: validation utility"]
        s2 = sirs["SIRS >= 2"]
        cal = {c["model"]: c for c in h["calibration"]}
        sub = [r for r in sg["results"] if r["test_hospital"] == T]
        lead = lt["hospitals"][T]
        entry = {
            "patients": h["patients"], "eligible_sepsis_patients": h["eligible_sepsis_patients"],
            "auroc": next(r for r in sub if r["subgroup"] == "all" and r["model"] == "Septris (home)"),
            "auroc_sirs": next(r for r in sub if r["subgroup"] == "all" and r["model"] == "SIRS count"),
            "septris_at_operating_point": op, "sirs_ge_2": s2,
            "calibration": {k: {m: cal[k][m] for m in ("ece", "ece_ci", "brier", "observed_to_expected")} for k in cal},
            "useful_threshold_range": h["decision_curve"]["summary"]["useful_range_ci"],
            "lead_septris": lead["Septris, validation utility threshold"]["all_eligible"],
            "lead_sirs": lead["SIRS >= 2"]["all_eligible"],
            "subgroups": [{k: r[k] for k in ("subgroup", "model", "eligible_sepsis_patients", "auroc", "auroc_ci",
                                             "too_small_to_trust")} for r in sub if r["model"] == "Septris (home)"],
        }
        entry["paired_alerts"] = h["paired_differences"]
        entry["paired_lead"] = lt["paired_differences"][T]
        entry["paired_subgroups"] = [r for r in sg["paired_differences"] if r["test_hospital"] == T]
        if rb:
            entry["robustness"] = [{k: r[k] for k in ("condition", "auroc_mean", "auroc_change",
                                                      "alerts_per_100_patient_days_mean", "sensitivity_mean")}
                                   for r in rb["hospitals"][T]["summary"]]
        out["hospitals"][T] = entry
    (WEB / "data/eval_summary.json").write_text(json.dumps(AL.clean(out), indent=1, allow_nan=False))
    dst = WEB / "assets/eval"
    dst.mkdir(parents=True, exist_ok=True)
    for f in ["calibration_A", "decision_curve_A", "lead_time_A", "subgroups_auroc", "robustness",
              "calibration_B", "decision_curve_B", "lead_time_B"]:
        src = ROOT / f"outputs/figures/{f}.png"
        if src.exists():
            shutil.copy(src, dst / f"{f}.png")


if __name__ == "__main__":
    main()
