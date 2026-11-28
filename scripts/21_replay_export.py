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
# This artifact records SEED_DEMO, K_DEMO and the policy from scripts/05_app_artifacts.py.
DEMO = json.loads((ROOT / "app/artifacts/demo.json").read_text())
RULE = ("Consider complete shifts with at least two eligible sepsis onsets during the shift. "
        "Typical is closest to the average Septris-minus-random early catches per shift over "
        "the whole admission order. Best and worst maximize and minimize that difference. "
        "Ties go to the earliest shift.")
OUT = ROOT / "web/data/replay.json"


def export(entry):
    cohort = entry["cohort"]
    metrics, logs, schedule = S.sweep(cohort, list(POLICIES.values()), k=K, seed=DEMO["seed"])
    order = schedule["run_patients"]
    onsets = schedule["admit"] + cohort.t_onset[order]
    valid = (cohort.group[order] == S.ELIGIBLE) & (cohort.t_onset[order] < cohort.n_hours[order])
    num_shifts = metrics["random"]["shifts"]
    upcoming = np.bincount(onsets[valid].astype(int) // C.SHIFT_HOURS, minlength=num_shifts)
    web_beds = pd.read_parquet(ROOT / "app/artifacts/beds.parquet")
    web_slot = {int(t): i for i, t in enumerate(sorted(web_beds.unit_hour.unique()))}
    ward = web_beds.set_index(["unit_hour", "bed"]).patient_id
    pids = {p: i for i, p in enumerate(sorted(set(web_beds.patient_id)))}
    picks = {}
    totals = {}
    for name, policy in POLICIES.items():
        log = logs[policy]
        patients = log.cohort_idx.to_numpy()
        classes = S.classify(cohort.t_onset, cohort.group, patients, log.record_hour.to_numpy())
        early = classes == S.EARLY6
        assert int(early.sum()) == metrics[policy]["caught6_n"]
        totals[name] = np.bincount(log.unit_hour.to_numpy()[early] // C.SHIFT_HOURS, minlength=num_shifts)
        picks[name] = {}
        for row, cls in zip(log.itertuples(), classes):
            t, pat = row.unit_hour, row.cohort_idx
            bed = int(schedule["bed"][row.queue_pos]) + 1
            pid = entry["ids"][pat]
            # Check every replay pick against the shipped ward when a chart exists.
            if t in web_slot and ward.loc[t, bed] != pid:
                raise ValueError(f"Patient mismatch at hour {t}, bed {bed}")
            lead = cohort.t_onset[pat] - row.record_hour
            picks[name][t] = dict(bed=bed, p=pids.get(pid), **{"class": cls},
                                  lead=float(lead) if np.isfinite(lead) else None)
    diff = totals["septris"] - totals["random"]
    candidates = [s for s in range(schedule["end"] // C.SHIFT_HOURS) if upcoming[s] >= 2]
    if not candidates:
        raise ValueError("No complete shifts meet the published selection rule")
    selected = dict(typical=min(candidates, key=lambda s: abs(diff[s]-diff.mean())),
                    best=max(candidates, key=lambda s: diff[s]), worst=min(candidates, key=lambda s: diff[s]))
    shifts = {}
    for name, shift in selected.items():
        start = shift * C.SHIFT_HOURS
        slots = []
        for offset in S.slot_hours(K):
            t = start + offset
            hour = (7 + t) % 24
            slots.append({"hour": offset, "clock": f"{hour % 12 or 12}:00 {'AM' if hour < 12 else 'PM'}",
                          "ward_slot": web_slot[t], **{n: by_hour.get(t) for n, by_hour in picks.items()}})
        scores = {n: {cls: sum(bool(s[n]) and s[n]["class"] == cls for s in slots)
                      for cls in (S.EARLY6, S.FALSE)} for n in picks}
        stop = start + C.SHIFT_HOURS
        occupied = (schedule["admit"] < stop) & (schedule["admit"] + cohort.n_hours[order] > start)
        beds = [{"bed": int(schedule["bed"][q]) + 1, "p": pids.get(entry["ids"][order[q]]),
                 "onset_hour_in_shift": int(onsets[q] - start) if valid[q] and start <= onsets[q] < stop else None}
                for q in np.flatnonzero(occupied)]
        shifts[name] = dict(shift_id=shift + 1, start_unit_hour=start, slots=slots, beds=beds, totals=scores)
    print(RULE, selected, flush=True)
    return dict(rule=RULE, k=K, test=TEST, hours=C.SHIFT_HOURS, shifts=shifts)


def main():
    rows = pd.read_parquet(ROOT / "data/processed/rows.parquet")
    patients = pd.read_csv(ROOT / "outputs/patients.csv")
    cohorts, _ = ev.build_cohorts(rows, patients, policies=POLICIES.values())
    OUT.write_text(json.dumps(export(cohorts[TEST]), allow_nan=False))


if __name__ == "__main__":
    main()
