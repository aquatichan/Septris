"""Checks on web/data/budget.json (Task 2, docs/tasks/02_budget_slider.md)."""
import importlib.util
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.labels import ELIGIBLE
from src.simulation import Cohort

BUDGET = Path(__file__).resolve().parents[1] / "web/data/budget.json"
requires_export = pytest.mark.skipif(not BUDGET.exists(), reason="run scripts/20_budget_sweep.py first")


def load():
    return json.loads(BUDGET.read_text())


@requires_export
def test_all_k_and_policies_present():
    d = load()
    for T in "AB":
        assert [str(k) for k in range(1, 11)] == sorted(d[T], key=int)
        for k in d[T].values():
            assert {"septris", "septris_new_hospital", "random", "sirs"} <= set(k)


@requires_export
def test_intervals_contain_point():
    d = load()
    for T in "AB":
        for k in d[T].values():
            for v in k.values():
                assert v["lo"] <= v["caught"] <= v["hi"]


@requires_export
def test_septris_mostly_increases_with_budget():
    d = load()
    for T in "AB":
        xs = [d[T][str(k)]["septris"]["caught"] for k in range(1, 11)]
        assert all(b >= a - 1.0 for a, b in zip(xs, xs[1:]))


def test_fixture_sweep_and_published_result_guard():
    script = BUDGET.parents[2] / "scripts/20_budget_sweep.py"
    spec = importlib.util.spec_from_file_location("budget_sweep", script)
    budget = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(budget)
    n = 20
    hours = 12
    cohort = Cohort(
        n_hours=np.full(n, hours), t_onset=np.full(n, 11.0),
        group=np.full(n, ELIGIBLE), offsets=np.arange(n) * hours,
        scores={p: np.arange(n * hours) for p in budget.POLICIES if p != "random"},
    )
    entry = {"cohort": cohort, "rows": pd.DataFrame({"hospital": ["A"]}), "ids": range(n)}
    estimates = budget.sweep_one_k(entry, k=4, n_boot=3)
    export = budget.to_web_json(pd.DataFrame(estimates), n_boot=3)
    assert export["n_boot"] == 3
    policies = export["A"]["4"]
    assert set(policies) == {"random", "sirs", "septris", "septris_new_hospital"}
    assert all(v["caught"] == v["lo"] == v["hi"] == 10 for v in policies.values())

    reference = pd.read_csv(budget.CSV_OUT.parent / "five_review_final.csv")
    points = reference.query("test == 'A'").set_index("policy").copy()
    budget.check_against_existing(points, "A", 5)
    points.loc["random", "caught6"] += 0.00001
    with pytest.raises(ValueError, match="A k=5 random caught6"):
        budget.check_against_existing(points, "A", 5)
