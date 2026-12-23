"""Two readings of SPEC.md that a port must not take (docs/reviews/W04-round3-recheck.md, findings
6 and 7): the time of a fix is the `t_ms` of its tick, and a position past a line's end has the
line's end as its point."""

import copy

from gen import edge_line_end
from privacy_ref import edge_cases, geo, legs
from privacy_ref.geo import Bundle
from privacy_ref.model import filter_recording
from privacy_ref.paths import bundle_path, latest_geom_version
from privacy_ref.properties import check_invariants, ni4

GEOM = latest_geom_version()
BUNDLE = Bundle.load(bundle_path(GEOM))
PAST_END = edge_line_end.CASES[0]


def _pair(name):
    return {c["side"]: c for c in edge_cases.CASES if name in c["id"]}


def test_a_filter_that_takes_the_time_of_the_fix_in_rule_2_fails(params, monkeypatch):
    pair = _pair("station_stay_180s_last_fix_3s_old")
    assert set(pair) == {"at", "over"}
    real = legs._station_stop

    def fix_time(run, g, h, infos, bundle, p):
        infos = [copy.copy(i) for i in infos]
        for i in infos:
            if i.f1_ok:
                i.t_ms = i.fix["fix_t_ms"]
        return real(run, g, h, infos, bundle, p)

    def passes():
        out = {}
        for side, c in pair.items():
            rec, b, check = edge_cases.build(c)
            out[side] = check(filter_recording(rec, b, params))
        return out
    assert passes() == {"at": True, "over": True}
    monkeypatch.setattr(legs, "_station_stop", fix_time)
    assert passes() == {"at": True, "over": False}


def test_a_filter_without_a_point_past_the_line_end_fails(params, monkeypatch):
    rec, _, check = PAST_END["build"](BUNDLE, GEOM)
    debug = []
    r = filter_recording(rec, BUNDLE, params, None, debug)
    assert check(r)
    assert check_invariants(rec, BUNDLE, params, r) + ni4(rec, BUNDLE, params, r, debug) == []
    real = geo.Bundle.latlon
    ends = {(a, m) for a, m, _, _ in BUNDLE.junctions} | {(b, m) for _, _, b, m in BUNDLE.junctions}

    def strict(self, pos):  # the junction sign may ask for a junction's own m: its text says to clamp
        if pos[1] > self.by_id[pos[0]].verts[-1][2] and pos not in ends:
            raise ValueError("no segment holds m")
        return real(self, pos)
    monkeypatch.setattr(geo.Bundle, "latlon", strict)
    assert filter_recording(rec, BUNDLE, params)["status"] == "error"


def test_the_tick_past_the_line_end_is_in_no_station(params):
    """The zone of Tel Aviv University ends at the line's end. A filter that clamps the position
    itself, not only its point, takes the tick into the zone."""
    end = BUNDLE.by_id["coast"].length_m
    past = end + edge_line_end.PAST_M
    assert legs.station_at(BUNDLE, ("coast", end)) == "tel-aviv-university"
    assert legs.station_at(BUNDLE, ("coast", past)) is None
    assert BUNDLE.latlon(("coast", past)) == BUNDLE.latlon(("coast", end))
