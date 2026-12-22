"""Exact threshold cases: one just under and one just over every threshold."""

import pytest

from privacy_ref import edge_cases
from privacy_ref.model import filter_recording


@pytest.mark.parametrize("c", edge_cases.CASES, ids=[c["id"] for c in edge_cases.CASES])
def test_threshold_case(c, params):
    rec, bundle, check = edge_cases.build(c)
    result = filter_recording(rec, bundle, params)
    assert check(result), (result["status"], result.get("error"), result["legs"],
                           [(r["from_station"], r["to_station"]) for r in result["rides"]])


def test_every_rule_has_both_sides():
    rules = {}
    for c in edge_cases.CASES:
        rules.setdefault(c["rule"], set()).add(c["side"])
    for rule in [f"F{i}" for i in range(1, 12)]:
        if rule == "F11":
            assert "over" in rules[rule] and "under" in rules[rule]
        else:
            assert {"under", "over"} <= rules.get(rule, set()) <= {"under", "over", "at"}, rule
