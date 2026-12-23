"""Rides that tell a correct filter from one with a small mistake, on the real phone bundle
(docs/reviews/W04-round3-mutants.md, M2b: the traces that kill the mutants which every
stored fixture let pass). Rebuilt with the generator's own trace kit.

Each case names in its docstring the mistake it shows. In most of them the wrong filter
loses an honest ride or a part of it; none of the mistakes publishes more."""

from __future__ import annotations

from .edge_real import AIRPORT, NAVON, PM
from .edge_recheck import BIN, COAST, HOF, NETANYA, Trace, expect
from .edge_station_stay import Mover, break_of_journey, stand
from .edge_track_stop import A1, A1_AIRPORT, A1_NAVON, ATLIT, M, path_s
from .motion import Path

CAES = 73967.0
CASES = []


def case(rule):
    def deco(fn):
        CASES.append({"id": f"mutant-{fn.__name__.replace('_', '-')}", "rule": rule, "build": fn})
        return fn
    return deco


def journey(bundle, geom, pieces, stops, pairs, phase=0, cruise=36.0, crawls=(), dark=(), no_speed=()):
    """Platform, one train over `pieces`, platform. stops: (line, m, seconds); crawls:
    (line, m, speed, metres); dark, no_speed: (line, m, line, m) stretches of the path."""
    path = Path(bundle, pieces)
    tr = Trace(bundle)
    tr.at(*path.pos(0.0), 6, "platform", 60 + phase)

    def spans(xs):
        return tuple((path_s(path, l1, m1), path_s(path, l2, m2)) for l1, m1, l2, m2 in xs)
    events = [("stop", path_s(path, line, m), t, 0.0) for line, m, t in stops]
    events += [("crawl", path_s(path, line, m), v, metres) for line, m, v, metres in crawls]
    Mover(tr, path, dark=spans(dark), no_speed=spans(no_speed), cruise=cruise).run(events)
    tr.at(*path.pos(path.length), 6, "platform", 60)
    rec, labels = tr.recording(geom)
    return rec, labels, expect(labels, pairs)


# ---- F5 rule 2, station stop -----------------------------------------------------------------
@case("F5")
def stay_240s_last_fix_outside_zone(bundle, geom):
    """240 s on the platform of Binyamina between two trains; the second has no fix until 100 m
    past the zone. The mistake: rule 2 looks only at the fixes from G's last to H's first when
    those two lie in the station (the rule before the review), and publishes the stay."""
    rec, labels = break_of_journey(stand(240), leave=("dark", 100.0))(bundle, 0).recording(geom)

    def check(r):
        stay = [s for x in r["rides"] for s in x["samples"] if labels[s["tick"]] == "stay"]
        return not stay and (HOF, BIN) in [(x["from_station"], x["to_station"]) for x in r["rides"]]
    return rec, labels, check


@case("F5")
def no_fix_between_two_stations(bundle, geom):
    """Binyamina to Herzliya; no fix for more than 180 s from inside the zone of Netanya to
    inside the zone of Netanya Sapir. The mistake: fixes in two stations count as one stop."""
    return journey(bundle, geom, [(COAST, M[BIN], 113577.0)],
                   [(COAST, m, 40) for m in (CAES, 81678.0, M[NETANYA], 101892.0)], [(BIN, "herzliya")],
                   crawls=[(COAST, M[NETANYA], 18.0, 4900.0)], dark=[(COAST, 95850.0, COAST, 99400.0)])


def _airport_stop(bundle, geom, dark1, fix_s, dark2):
    """HaHagana to the airport (underground, a station on the way), the train stands there
    without a fix except fix_s seconds, then on to Paatei Modiin."""
    tr = Trace(bundle)
    p1 = Path(bundle, [(A1, 10.0, A1_AIRPORT)])
    p2 = Path(bundle, [(A1, A1_AIRPORT, 24391.0), ("modiin", 0.0, 2098.0)])
    tr.at(A1, 10.0, 5, "platform", 60)
    Mover(tr, p1, dark=((p1.length - 80.0, p1.length),), cruise=33.0).run()
    tr.add(None, "train", dark1)
    if fix_s:
        tr.at(A1, A1_AIRPORT, 3, "train", fix_s, acc=8.0)
    tr.add(None, "train", dark2)
    Mover(tr, p2, dark=((0.0, 70.0),), cruise=33.0).run()
    tr.at("modiin", 2098.0, 5, "platform", 60)
    rec, labels = tr.recording(geom)
    return rec, labels, expect(labels, [("tel-aviv-hahagana", AIRPORT), (AIRPORT, PM)])


@case("F5")
def airport_200s_no_fix(bundle, geom):
    """200 s at the airport without a fix. The mistake: G's last and H's first fix are left out
    of rule 2; the rides stay, the F7 notes in `legs` are gone."""
    return _airport_stop(bundle, geom, 200, 0, 0)


@case("F5")
def airport_stop_split_tick_tie(bundle, geom):
    """One slow fix on the later of the two ticks nearest the middle of the stop. The
    mistakes: the later tick wins, or only ticks with a fix count. The F7 note moves."""
    return _airport_stop(bundle, geom, 90, 5, 90)


@case("F5")
def airport_stop_late_fix(bundle, geom):
    """One slow fix 20 s before the train leaves. The mistake: the split tick is chosen among
    the ticks with a fix. The F7 note moves."""
    return _airport_stop(bundle, geom, 185, 5, 20)


@case("F5")
def two_long_stays_split_in_the_first(bundle, geom):
    """HaHagana to Modiin; the train stands 200 s at the airport (underground) and 300 s at Paatei
    Modiin, with no moving fix from before the airport's zone until after Paatei Modiin's. The
    split belongs in the first stay: F7 then carries the ride into the airport. The mistakes: the
    station met last wins, or the longer stay. The ride to the airport is lost."""
    tr = Trace(bundle)
    p1 = Path(bundle, [(A1, 10.0, A1_AIRPORT)])
    p2 = Path(bundle, [(A1, A1_AIRPORT, 24391.0), ("modiin", 0.0, 2098.0)])
    p3 = Path(bundle, [("modiin", 2098.0, 6913.0)])
    tr.at(A1, 10.0, 5, "platform", 60)
    s0 = path_s(p1, A1, 10540.0)  # the zone starts at 10554
    Mover(tr, p1, no_speed=((s0, p1.length - 200.0),), dark=((p1.length - 199.99, p1.length),), cruise=33.0).run()
    tr.add(None, "train", 180)
    tr.at(A1, A1_AIRPORT, 3, "train", 5, acc=8.0)
    Mover(tr, p2, dark=((0.0, p2.length),), cruise=33.0).run()
    tr.at("modiin", 2098.0, 5, "train", 300)
    Mover(tr, p3, no_speed=((0.0, 450.0),), cruise=33.0).run()
    tr.add(None, "platform", 240)
    rec, labels = tr.recording(geom)
    return rec, labels, expect(labels, [("tel-aviv-hahagana", AIRPORT)])


# ---- F5 rule 1, reversal ------------------------------------------------------------------------
@case("F5")
def navon_and_back_no_speed_before_the_tunnel(bundle, geom):
    """Airport to Navon and back; the last fixes before the tunnel on the way in carry no
    speed. The mistake: the split tick is G's last fix. Both rides are lost."""
    tr = Trace(bundle)
    p1 = Path(bundle, [(A1, A1_AIRPORT, A1_NAVON)])
    tr.at(A1, A1_AIRPORT, 4, "platform", 62)
    Mover(tr, p1, no_speed=((path_s(p1, A1, 51700.0), p1.length),), cruise=40.0, lateral=3.0).run()
    tr.add(None, "platform", 300)
    Mover(tr, p1.reversed(), cruise=40.0, lateral=3.0).run()
    tr.at(A1, A1_AIRPORT, 4, "platform", 60)
    rec, labels = tr.recording(geom)
    return rec, labels, expect(labels, [(AIRPORT, NAVON), (NAVON, AIRPORT)])


# ---- F5 step 3, track stop --------------------------------------------------------------------
def _hof_caesarea(bundle, geom, stops, no_speed):
    return journey(bundle, geom, [(COAST, M[HOF], CAES)], [(COAST, m, t) for m, t in stops],
                   [(HOF, "caesarea-pardes-hana")], no_speed=[(COAST, no_speed[0], COAST, no_speed[1])])


@case("F5")
def stops_before_and_after_a_station_without_speed(bundle, geom):
    """Two stops of 220 s, before and after Atlit; the train passes Atlit and its fixes inside
    the zone carry no speed. The mistake: the 480 s sum starts again only at a moving fix in a
    zone. It then passes 480 s and the ride ends at Atlit."""
    return _hof_caesarea(bundle, geom, [(44000.0, 220), (60000.0, 220), (M[BIN], 40)], (49670.0, 50552.0))


@case("F5")
def fix_without_speed_before_a_long_stop(bundle, geom):
    """Five fixes without speed on open track (two groups, all train steps, 30 s), then a stop
    of 440 s. The mistake: the pair of train steps adds to the 480 s sum. No ride is left."""
    return _hof_caesarea(bundle, geom, [(M[ATLIT], 40), (62000.0, 440), (M[BIN], 40)], (55000.0, 55900.0))


@case("F5")
def stop_beside_a_second_line(bundle, geom):
    """Netivot to Beer Sheva North. The train stands 120 s where the south line runs 50 m
    beside it, the fixes 30 m from its own line, which F8a keeps, and 20 m from the other.
    The mistake: d is measured to the fix's own line, 30 m, over the limit of 28 m."""
    m0 = 60660.0
    tr = Trace(bundle)
    p1 = Path(bundle, [("negev-west", 32161.0, m0)])
    p2 = Path(bundle, [("negev-west", m0, 60948.0), ("south", 74605.0, 81148.0)])
    tr.at("negev-west", 32161.0, 5, "platform", 60)
    Mover(tr, p1, cruise=33.0, lateral=3.0).run([("stop", path_s(p1, "negev-west", 44194.0), 40, 0.0)])
    tr.at("negev-west", m0, 30.0, "train", 120, acc=8.0)
    Mover(tr, p2, cruise=33.0, lateral=3.0).run()
    tr.at("south", 81148.0, 5, "platform", 60)
    rec, labels = tr.recording(geom)
    return rec, labels, expect(labels, [("netivot", "beer-sheva-north")])


# ---- track graph and junctions ----------------------------------------------------------------
@case("F8")
def two_paths_of_equal_length(bundle, geom):
    """Shomron Tayibe to Bnei Brak; no fix where the east and petah-tikva lines are joined
    twice, 68 m apart, and one tick inside those 68 m. The mistake: the path that changes line
    at the second junction. That sample then lies on the east line, 0.0002 degrees off."""
    return journey(bundle, geom, [("east", 23627.0, 42398.0), ("petah-tikva", 0.0, 10966.0)],
                   [("east", 29124.0, 40), ("petah-tikva", 4157.0, 40), ("petah-tikva", 7857.0, 40)],
                   [("shomron-tayibe", "bnei-brak-ramat-hahayal")], cruise=30.0, crawls=[("east", 42040.0, 12.0, 800.0)],
                   dark=[("east", 42340.0, "petah-tikva", 130.0)])


@case("F5")
def junction_harishonim_rehovot(bundle, geom):
    """Kfar Chabad over Lod and Beer Yaakov to Rishon HaRishonim, over the junction of the
    harishonim and rehovot lines (sign -1) the way trains go. The mistake: a sign of +1 there."""
    return journey(bundle, geom, [("lod", 2801.0, 9443.0), ("south", 0.0, 755.0), ("rehovot", 0.0, 5201.0),
                                  ("harishonim", 2769.0, 28.0)],
                   [("lod", 9414.0, 40), ("rehovot", 4332.0, 40)], [("kfar-chabad", "rishon-harishonim")], cruise=28.0)


@case("F7")
def turn_off_before_the_airport(bundle, geom):
    """Ramla over Lod, then over a curve the bundle lacks from the lod line onto a1 towards the
    airport: 10 s without a fix, fixes without speed, then none. The turn-off lies between the
    last moving fix G and the last fix F. The mistake: F7's heading takes the orientation of G
    and not of F. The ride then ends at Kfar Chabad."""
    tr = Trace(bundle)
    p1 = Path(bundle, [("south", 2619.0, 0.0), ("lod", 9443.0, 975.0)])
    p2 = Path(bundle, [(A1, 8070.0, A1_AIRPORT)])
    tr.at("south", 2619.0, 6, "platform", 60)
    Mover(tr, p1, lateral=3.0).run([("stop", path_s(p1, "lod", 9414.0), 40, 0.0)], v_end=30.0)
    tr.add(None, "train", 10)
    Mover(tr, p2, lateral=3.0, no_speed=((0.0, 150.0),), dark=((150.01, p2.length),)).run(v0=30.0)
    tr.add(None, "platform", 240)
    rec, labels = tr.recording(geom)
    return rec, labels, expect(labels, [("ramla", AIRPORT)])


@case("F5")
def turn_off_over_three_lines(bundle, geom):
    """Mazkeret Batya over Ramla, no fix from the south line at km 1.81 to harishonim km 2.62 (a
    curve the bundle lacks from south to rehovot; two junctions by the graph), on to Rishon
    HaRishonim. The mistake: no turn-off on a step over three lines, so a turn-around."""
    tr = Trace(bundle)
    p1 = Path(bundle, [("south", 13160.0, 1810.0)])
    p2 = Path(bundle, [("harishonim", 2619.0, 28.0)])
    tr.at("south", 13160.0, 6, "platform", 60)
    Mover(tr, p1, lateral=3.0).run([("stop", path_s(p1, "south", 2619.0), 40, 0.0)], v_end=25.0)
    tr.add(None, "train", 225)
    Mover(tr, p2, cruise=25.0, lateral=3.0).run(v0=25.0)
    tr.at("harishonim", 28.0, 6, "platform", 60)
    rec, labels = tr.recording(geom)
    return rec, labels, expect(labels, [("mazkeret-batya", "rishon-harishonim")])
