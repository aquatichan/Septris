"""Alert-style evaluation of frozen hourly scores (alert burden, calibration,
decision curves, lead time, subgroups).

Everything here reads existing scores; nothing is fitted. The unit of
resampling is the patient, with the same generator seeds as
scripts/03_evaluate.py: rng = default_rng([2026, ord(T), b]) and
idx = rng.integers(0, n, n) over the test patients of hospital T, in the
order build_cohorts() uses (first appearance in rows.parquet).

Rows used: test rows of one hospital with in_training == True, i.e. every
hour of non-septic patients and the hours *before* onset of eligible septic
patients. Uncertain-onset patients (label already on at admission) have no
such rows and drop out, as in hourly_metrics.csv.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.special import expit, logit

from .config import N_BOOT, SNOOZE_HOURS, TARGET_HOURS
from .labels import ELIGIBLE, NON_SEPTIC

N_BINS = 10  # equal-frequency calibration bins


@dataclass
class TestSet:
    """Evaluable test rows of one hospital, grouped by patient."""
    hospital: str
    row_idx: np.ndarray      # positions in rows.parquet
    pat: np.ndarray          # patient index (0..n-1) of every kept row
    hour: np.ndarray
    y: np.ndarray            # onset within the next 12 h
    hours_to_onset: np.ndarray
    group: np.ndarray        # per patient
    ids: np.ndarray          # per patient, bootstrap order
    starts: np.ndarray       # first kept row of each patient (kept-row positions)
    lens: np.ndarray         # kept rows per patient (0 for uncertain onset)

    @property
    def n(self):
        return len(self.ids)


def test_set(rows, patients, T: str) -> TestSet:
    mask = (rows["hospital"].to_numpy() == T) & (rows["split"].to_numpy() == "test")
    ids = rows.loc[mask, "patient_id"].drop_duplicates().to_numpy()
    keep = mask & rows["in_training"].to_numpy(bool)
    r = rows[keep]
    pos = {p: i for i, p in enumerate(ids)}
    pat = r["patient_id"].map(pos).to_numpy()
    lens = np.bincount(pat, minlength=len(ids))
    starts = np.r_[0, np.cumsum(lens)[:-1]]
    group = patients.set_index("patient_id").loc[ids, "group"].to_numpy(object)
    assert np.all(np.diff(pat) >= 0), "rows must be sorted by patient"
    return TestSet(T, np.flatnonzero(keep), pat, r["hour"].to_numpy(),
                   r["target"].to_numpy(np.int8), r["hours_to_onset"].to_numpy(float),
                   group, ids, starts, lens)


def boot_indices(T: str, n: int, b: int) -> np.ndarray:
    """Patient resample b, identical to scripts/03_evaluate.py."""
    return np.random.default_rng([2026, ord(T), b]).integers(0, n, n)


def expand(ts: TestSet, idx: np.ndarray) -> np.ndarray:
    """Kept-row positions for a patient resample (duplicates repeated)."""
    lens = ts.lens[idx]
    total = int(lens.sum())
    first = np.repeat(ts.starts[idx], lens)
    within = np.arange(total) - np.repeat(np.r_[0, np.cumsum(lens)[:-1]], lens)
    return first + within


def ci(x) -> list:
    x = np.asarray(x, float)
    x = x[~np.isnan(x)]
    if len(x) == 0:
        return [None, None]
    return [float(v) for v in np.percentile(x, [2.5, 97.5])]


# ---------------- calibration ----------------

def platt(raw, params):
    """Apply a frozen Platt calibration (coefficient, intercept on logit)."""
    p = np.clip(raw.astype(np.float64), 1e-6, 1 - 1e-6)
    return expit(params["coefficient"] * logit(p) + params["intercept"])


def ece(p, y, bins: int = N_BINS) -> float:
    """Expected calibration error with equal-frequency bins."""
    order = np.argsort(p, kind="stable")
    parts = np.array_split(order, bins)
    n = len(p)
    return float(sum(len(s) / n * abs(p[s].mean() - y[s].mean()) for s in parts if len(s)))


def calibration_curve(p, y, bins: int = N_BINS):
    order = np.argsort(p, kind="stable")
    return [{"mean_predicted": float(p[s].mean()), "observed": float(y[s].mean()), "rows": int(len(s))}
            for s in np.array_split(order, bins) if len(s)]


def brier(p, y) -> float:
    return float(np.mean((p - y) ** 2))


# ---------------- decision curves ----------------

def net_benefit(tp, fp, n, pt):
    return tp / n - fp / n * pt / (1 - pt)


def per_patient_tp_fp(ts: TestSet, alert_rows: np.ndarray):
    """Per-patient counts of positive-flagged rows that are true/false."""
    tp = np.bincount(ts.pat, weights=(alert_rows & (ts.y == 1)), minlength=ts.n)
    fp = np.bincount(ts.pat, weights=(alert_rows & (ts.y == 0)), minlength=ts.n)
    return tp, fp


# ---------------- alerts with a 12-hour snooze ----------------

def snoozed_alerts(ts: TestSet, above: np.ndarray, snooze: int = SNOOZE_HOURS) -> np.ndarray:
    """Boolean over kept rows: an alert fires at hour h if the score is at or
    above threshold and the patient had no alert in the previous `snooze` hours."""
    fired = np.zeros(len(above), bool)
    for i in np.flatnonzero(ts.lens):
        a, b = ts.starts[i], ts.starts[i] + ts.lens[i]
        hits = np.flatnonzero(above[a:b])
        last = -10 ** 9
        for j in hits:
            h = ts.hour[a + j]
            if h - last >= snooze:
                fired[a + j] = True
                last = h
    return fired


def alert_stats(ts: TestSet, score: np.ndarray, thr: float) -> dict:
    """Per-patient arrays needed for the threshold table and lead time.

    score is over kept rows. Returns per-patient:
      rows        evaluable patient-hours
      alerts      alerts fired (12-hour snooze)
      true_alerts alerts fired 0-12 h before onset
      caught      eligible septic patient whose score reached thr in the 12 h before onset
      first_lead  hours from first pre-onset alert to onset (NaN if none)
      first_hour  record hour of first alert (NaN if none)
    """
    above = score >= thr
    fired = snoozed_alerts(ts, above)
    in_window = (ts.hours_to_onset > 0) & (ts.hours_to_onset <= TARGET_HOURS)
    n = ts.n
    out = {
        "rows": ts.lens.astype(float),
        "alerts": np.bincount(ts.pat, weights=fired, minlength=n),
        "true_alerts": np.bincount(ts.pat, weights=fired & in_window, minlength=n),
        "caught": np.bincount(ts.pat, weights=above & in_window, minlength=n) > 0,
    }
    first_lead = np.full(n, np.nan)
    first_hour = np.full(n, np.nan)
    hit = np.flatnonzero(above)
    if len(hit):
        p = ts.pat[hit]
        first = hit[np.r_[True, p[1:] != p[:-1]]]
        first_hour[ts.pat[first]] = ts.hour[first]
        first_lead[ts.pat[first]] = ts.hours_to_onset[first]
    out["first_hour"] = first_hour
    out["first_lead"] = np.where(ts.group == ELIGIBLE, first_lead, np.nan)
    out["caught"] = out["caught"] & (ts.group == ELIGIBLE)
    return out


def table_row(ts: TestSet, st: dict, idx: np.ndarray | None = None) -> dict:
    """Threshold-table metrics from per-patient stats (optionally resampled)."""
    if idx is None:
        idx = np.arange(ts.n)
    g = ts.group[idx]
    elig = g == ELIGIBLE
    alerts = st["alerts"][idx].sum()
    true_alerts = st["true_alerts"][idx].sum()
    caught = st["caught"][idx].sum()
    days = st["rows"][idx].sum() / 24
    return {
        "sensitivity": float(caught / max(elig.sum(), 1)),
        "ppv": float(true_alerts / alerts) if alerts else float("nan"),
        "alerts_per_100_patient_days": float(100 * alerts / days),
        "alerts_per_case_caught": float(alerts / caught) if caught else float("nan"),
        "cases_caught": int(caught),
        "eligible_cases": int(elig.sum()),
        "alerts": int(alerts),
        "patient_days": float(days),
    }


def lead_summary(ts: TestSet, st: dict, idx: np.ndarray | None = None) -> dict:
    """Lead-time summary for eligible septic patients and false alerts for
    non-septic patients, from per-patient stats."""
    if idx is None:
        idx = np.arange(ts.n)
    g = ts.group[idx]
    elig, non = g == ELIGIBLE, g == NON_SEPTIC
    lead = st["first_lead"][idx][elig]
    alerted = ~np.isnan(lead)
    q = np.percentile(lead[alerted], [25, 50, 75]) if alerted.any() else [np.nan] * 3
    non_alerts = st["alerts"][idx][non]
    non_days = st["rows"][idx][non].sum() / 24
    return {
        "eligible_cases": int(elig.sum()),
        "alerted_before_onset": float(alerted.mean()),
        "median_lead_h": float(q[1]), "lead_q1_h": float(q[0]), "lead_q3_h": float(q[2]),
        "share_ge_3h": float((lead >= 3).mean()),
        "share_ge_6h": float((lead >= 6).mean()),
        "share_ge_12h": float((lead >= 12).mean()),
        "share_first_alert_in_first_hour": float(
            (st["first_hour"][idx][elig][alerted] == 0).mean()) if alerted.any() else float("nan"),
        "non_septic_patients": int(non.sum()),
        "non_septic_share_alerted": float((non_alerts > 0).mean()),
        "non_septic_alerts_per_100_patient_days": float(100 * non_alerts.sum() / non_days),
    }


def bootstrap(T: str, n: int, fn, n_boot: int = N_BOOT) -> list:
    """Apply fn(idx) to every patient resample; returns the list of results."""
    return [fn(boot_indices(T, n, b)) for b in range(n_boot)]


def clean(obj):
    """JSON-safe copy: NaN/inf become None, numpy scalars become Python."""
    if isinstance(obj, dict):
        return {str(k): clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [clean(v) for v in obj]
    if isinstance(obj, (np.floating, float)):
        v = float(obj)
        return v if np.isfinite(v) else None
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.bool_):
        return bool(obj)
    return obj
