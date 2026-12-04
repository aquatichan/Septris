"""Toy checks for src/alerts.py (alert burden, lead time, calibration, net benefit)."""
import numpy as np
import pandas as pd

from src import alerts as AL


def toy():
    # p1: eligible septic, onset at hour 20, record cut before onset (hours 0..19)
    # p2: non-septic, 30 hours.  p3: uncertain onset (no evaluable rows).
    rows, pats = [], []
    for h in range(20):
        hto = 20 - h
        rows.append(("p1", "A", h, "test", int(0 < hto <= 12), True, 20.0, hto))
    for h in range(30):
        rows.append(("p2", "A", h, "test", 0, True, np.nan, np.nan))
    for h in range(5):
        rows.append(("p3", "A", h, "test", 0, False, 3.0, 3.0 - h))
    r = pd.DataFrame(rows, columns=["patient_id", "hospital", "hour", "split", "target",
                                    "in_training", "t_onset", "hours_to_onset"])
    p = pd.DataFrame({"patient_id": ["p1", "p2", "p3"],
                      "group": ["eligible_septic", "non_septic", "uncertain_onset"]})
    return AL.test_set(r, p, "A")


def test_test_set_keeps_only_evaluable_rows():
    ts = toy()
    assert ts.n == 3 and list(ts.lens) == [20, 30, 0]
    assert ts.y.sum() == 12


def test_snooze_and_lead_time():
    ts = toy()
    score = np.zeros(len(ts.y))
    score[[5, 6, 10, 17, 18]] = 1.0          # p1 above threshold at hours 5, 6, 10, 17, 18
    score[20 + 3] = 1.0                       # p2 above at hour 3 (a false alert)
    st = AL.alert_stats(ts, score, 0.5)
    # p1 alerts at hour 5 and 17 (6, 10 snoozed; 18 snoozed after 17)
    assert st["alerts"][0] == 2 and st["true_alerts"][0] == 1
    assert st["caught"][0] and not st["caught"][1]
    assert st["first_lead"][0] == 15          # first alert at hour 5, onset at 20
    row = AL.table_row(ts, st)
    assert row["sensitivity"] == 1.0
    assert row["ppv"] == 1 / 3
    assert row["alerts_per_case_caught"] == 3.0
    assert np.isclose(row["alerts_per_100_patient_days"], 100 * 3 / (50 / 24))
    lead = AL.lead_summary(ts, st)
    assert lead["share_ge_12h"] == 1.0 and lead["non_septic_share_alerted"] == 1.0


def test_bootstrap_matches_evaluate_resamples():
    idx = AL.boot_indices("A", 10, 3)
    ref = np.random.default_rng([2026, ord("A"), 3]).integers(0, 10, 10)
    assert np.array_equal(idx, ref)
    ts = toy()
    rr = AL.expand(ts, np.array([1, 0, 0]))
    assert len(rr) == 70 and rr[0] == 20 and rr[30] == 0


def test_ece_brier_net_benefit():
    y = np.array([0, 0, 1, 1])
    assert AL.ece(np.array([0.0, 0.0, 1.0, 1.0]), y, bins=2) == 0
    assert AL.brier(np.full(4, 0.5), y) == 0.25
    # alerting everyone at threshold 0.5 with prevalence 0.5 has net benefit 0
    assert AL.net_benefit(2, 2, 4, 0.5) == 0
    assert AL.platt(np.array([0.5]), {"coefficient": 1.0, "intercept": 0.0})[0] == 0.5
