import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_replay_totals_and_ward_links():
    replay = json.loads((ROOT / "web/data/replay.json").read_text())
    ward = json.loads((ROOT / "web/data/septris.json").read_text())
    slots = [dict(zip(ward["slots"]["cols"], row)) for row in ward["slots"]["rows"]]
    beds = {(r["unit_hour"], r["bed"]): r["p"] for row in ward["beds"]["rows"]
            for r in [dict(zip(ward["beds"]["cols"], row))]}
    for shift in replay["shifts"].values():
        assert len(shift["slots"]) == replay["k"]
        for policy, counts in shift["totals"].items():
            picks = [s[policy] for s in shift["slots"] if s[policy]]
            assert all(sum(p["class"] == cls for p in picks) == n for cls, n in counts.items())
            for s in shift["slots"]:
                pick = s[policy]
                if pick:
                    t = slots[s["ward_slot"]]["unit_hour"]
                    assert t == shift["start_unit_hour"] + s["hour"]
                    assert beds[t, pick["bed"]] == pick["p"]
