"""Checks on web/data/budget.json (Task 2, docs/tasks/02_budget_slider.md)."""
import json
from pathlib import Path

import pytest

BUDGET = Path(__file__).resolve().parents[1] / "web/data/budget.json"
pytestmark = pytest.mark.skipif(not BUDGET.exists(), reason="run scripts/20_budget_sweep.py first")


def load():
    return json.loads(BUDGET.read_text())


def test_all_k_and_policies_present():
    d = load()
    for T in "AB":
        assert [str(k) for k in range(1, 11)] == sorted(d[T], key=int)
        for k in d[T].values():
            assert {"septris", "septris_new_hospital", "random", "sirs"} <= set(k)


def test_intervals_contain_point():
    d = load()
    for T in "AB":
        for k in d[T].values():
            for v in k.values():
                assert v["lo"] <= v["caught"] <= v["hi"]


def test_septris_mostly_increases_with_budget():
    d = load()
    for T in "AB":
        xs = [d[T][str(k)]["septris"]["caught"] for k in range(1, 11)]
        assert all(b >= a - 1.0 for a, b in zip(xs, xs[1:]))
