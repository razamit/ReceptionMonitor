"""Stays inside a station zone on the real phone bundle (docs/reviews/W04-round3-review.md,
findings 1 and 2, and the attacks of its part H2): F5 rule 2, station stop.

Before this round a stay in the zone of a station on the way had no time limit when the
last moving fix before it or the first one after it lay outside the zone: no fix, or fixes
without a speed, while the train came in or left. Each trace here is a journey with a stay
that a rider does off the train, label "stay". ROWS says for each how many seconds of the
stay may be published at most: 0 for a long stay, up to 180 s for a stand that looks like
the train's own, and the known residual (SPEC.md F5 step 3) for a car that stands several
times. The tests run every row in all five tick phases; CASES are the stored fixtures.

Places: the platform of Binyamina between two trains on the coast line (a break of journey);
a home 60 m from the track in the zone of Kiryat Haim, by car; the platforms of HaMifratz on
two lines; a car in one or two zones."""

from __future__ import annotations

import math

from privacy_ref.synth import beside

from .edge_recheck import BIN, COAST, HADERA_W, HOF, NETANYA, Trace
from .edge_track_stop import ATLIT, M, Driver
from .motion import Path

BIN_M = M[BIN]
HAMIFRATZ, AKKO, YOKNEAM, HADERA = "hamifratz-central", "akko", "yokneam", HADERA_W
CAR_FROM, CAR_TO = 25815.0, 8960.0  # inside the zones of HaMifratz and Akko on the coast line
HOME_M = 21100.0


def zone(bundle, station, line=COAST):
    return next(on["zone_m"] for st in bundle.stations if st.id == station for on in st.on if on["line"] == line)


class Mover(Driver):
    """A train or a car. dark, no_speed: (s_from, s_to) stretches of the path without a fix,
    or with fixes that carry no speed (-1, as iOS gives). label for the moving seconds,
    stand for the seconds it stands."""

    def __init__(self, tr, path, dark=(), no_speed=(), label="train", stand="train", **kw):
        super().__init__(tr, path, **kw)
        self.dark, self.no_speed, self.moving, self.stand = dark, no_speed, label, stand

    def _fix(self, s, v, label="train", lateral=None):
        label = self.stand if v == 0.0 else self.moving
        if any(a <= s <= b for a, b in self.dark):
            self.tr.add(None, label)
        else:
            super()._fix(s, -1 if any(a <= s <= b for a, b in self.no_speed) else v, label, lateral)


def _coast(bundle, a, b):
    return Path(bundle, [(COAST, float(a), float(b))])


def straight(tr, a, b, speed):
    """Walk in a straight line between two points (line, m, lateral)."""
    (la1, lo1), (la2, lo2) = beside(tr.bundle, *a), beside(tr.bundle, *b)
    metres = math.hypot((lo2 - lo1) * 111320.0 * math.cos(math.radians(la1)), (la2 - la1) * 111000.0)
    n = max(1, int(metres / speed))
    for k in range(1, n + 1):
        tr.add((la1 + (la2 - la1) * k / n, lo1 + (lo2 - lo1) * k / n, speed, 8.0), "stay")


# ---- a break of journey at Binyamina ----------------------------------------------------
def break_of_journey(stay, arrive=(None, 0.0), leave=("no_speed", 100.0)):
    """Train Hof HaCarmel to Binyamina, stay(tr), the next train to Netanya. arrive: "dark"
    or "no_speed" from so many metres before the zone to the platform; leave: the same from
    the platform to so many metres past the zone."""
    def build(bundle, phase):
        lo, hi = zone(bundle, BIN)
        tr = Trace(bundle)
        tr.at(COAST, M[HOF], 8, "platform", 60 + phase)
        p1 = _coast(bundle, M[HOF], BIN_M)
        edge = lo - M[HOF]
        kind, metres = arrive
        span = ((edge - metres, p1.length),)
        Mover(tr, p1, cruise=36.0, dark=span if kind == "dark" else (), no_speed=span if kind == "no_speed" else ()
              ).run([("stop", M[ATLIT] - M[HOF], 45, 0.0)])
        stay(tr, lo, hi)
        p2 = _coast(bundle, BIN_M, M[NETANYA])
        kind, metres = leave
        span = ((0.0, hi - BIN_M + metres),)
        Mover(tr, p2, cruise=36.0, dark=span if kind == "dark" else (), no_speed=span if kind == "no_speed" else ()
              ).run([("stop", 73967.0 - BIN_M, 45, 0.0), ("stop", M[HADERA] - BIN_M, 45, 0.0)])
        tr.at(COAST, M[NETANYA], 8, "platform", 60)
        return tr
    return build


def stand(seconds):
    return lambda tr, lo, hi: tr.at(COAST, BIN_M, 8, "stay", seconds)


def alternate(seconds, a, b, block=5):
    """Fixes that change between two places (m, lateral) every `block` seconds. a, b are
    functions of the zone's ends."""
    def stay(tr, lo, hi):
        for i in range(0, seconds, block):
            m, lateral = (a if (i // block) % 2 == 0 else b)(lo, hi)
            tr.at(COAST, m, lateral, "stay", block)
    return stay


def two_groups(seconds, first, last, between=None):
    """Fixes in the first and the last seconds only; between: accuracy of the fixes there
    (F1 rejects them), or None for no fix."""
    def stay(tr, lo, hi):
        tr.at(COAST, BIN_M, 8, "stay", first)
        n = seconds - first - last
        tr.add(None, "stay", n) if between is None else tr.at(COAST, BIN_M, 8, "stay", n, acc=between)
        tr.at(COAST, BIN_M, 8, "stay", last)
    return stay


def walk_out(metres, wait, side):
    """Along the track out of the zone, wait there, and back to the platform."""
    def stay(tr, lo, hi):
        here, far = (COAST, BIN_M, 8), (COAST, (lo if side < 0 else hi) + side * metres, 8)
        tr.at(*here, "stay", 30)
        straight(tr, here, far, 1.4)
        tr.at(*far, "stay", wait)
        straight(tr, far, here, 1.4)
        tr.at(*here, "stay", 30)
    return stay


# ---- by car -------------------------------------------------------------------------------
def home(seconds, arrive=None, leave=None):
    """Re-check 2 N2: a car from the HaMifratz zone to a home in the Kiryat Haim zone, and on
    to Akko. arrive, leave: "dark" or "no_speed" between the home and 100 m outside the zone."""
    def build(bundle, phase):
        lo, hi = zone(bundle, "kiryat-haim")
        tr = Trace(bundle)
        tr.at(COAST, CAR_FROM, 20, "vehicle", 30 + phase)
        p1, p2 = _coast(bundle, CAR_FROM, HOME_M), _coast(bundle, HOME_M, CAR_TO)
        way_in, way_out = (CAR_FROM - hi - 100.0, p1.length), (0.0, HOME_M - lo + 100.0)
        car = {"cruise": 17.0, "lateral": 20.0, "accel": 2.0, "brake": 2.5, "label": "vehicle"}
        Mover(tr, p1, **{arrive: (way_in,)} if arrive else {}, **car).run()
        tr.at(COAST, HOME_M, 60, "stay", seconds)
        Mover(tr, p2, **{leave: (way_out,)} if leave else {}, **car).run()
        tr.at(COAST, CAR_TO, 20, "vehicle", 60)
        return tr
    return build


def car_stands(m_from, m_to, stands, quiet=False, tail=0.0, jump=None):
    """A car on the coast line that stands at stands(bundle) = [(m, seconds)]. quiet: no speed
    between the first and the last stand; tail: nor for so many metres after it. jump: two m
    between which the fixes of the stands change every 5 s."""
    def build(bundle, phase):
        tr = Trace(bundle)
        tr.at(COAST, m_from, 20, "vehicle", 30 + phase)
        at = [(abs(m - m_from), t) for m, t in stands(bundle)]
        first, last = at[0][0], at[-1][0]
        spans = (((first, last),) if quiet else ()) + (((last + 0.01, last + tail),) if tail else ())
        Mover(tr, _coast(bundle, m_from, m_to), no_speed=spans, label="vehicle", stand="stay", cruise=17.0,
              lateral=20.0, accel=3.0, brake=3.0).run([("stop", s, t, 0.0) for s, t in at])
        if jump:
            for k in [k for k, lab in enumerate(tr.labels) if lab == "stay"]:
                tr.sec[k] = (*beside(bundle, COAST, jump[(k // 5) % 2], 20.0), 0.0, 8.0)
        tr.at(COAST, m_to, 20, "vehicle", 60)
        return tr
    return build


def _hops(n, metres, seconds):
    return lambda bundle: [(zone(bundle, BIN)[0] + 40 + i * metres, seconds) for i in range(n)]


def _haim_motzkin(t1, t2):
    return lambda bundle: [(zone(bundle, "kiryat-haim")[0] + 45, t1), (zone(bundle, "kiryat-motzkin")[1] - 45, t2)]


# ---- finding 2: a walk between the platforms of HaMifratz ----------------------------------
def hamifratz_walk(short, on, speed=1.4):
    """Yokneam to HaMifratz on the Emek line, the train stops `short` metres before the
    platform's middle; a walk to a place `on` metres along the coast line's platform, 60 s
    there and the train to Akko."""
    def build(bundle, phase):
        yok = next(float(o["m"]) for st in bundle.stations if st.id == YOKNEAM for o in st.on if o["line"] == "emek")
        tr = Trace(bundle)
        tr.at("emek", yok, 8, "platform", 60 + phase)
        p1, p2 = Path(bundle, [("emek", yok, 206.0 + short)]), _coast(bundle, CAR_FROM - on, CAR_TO)
        Mover(tr, p1).run([("stop", s, 45, 0.0) for s, _ in p1.stops if 800 < s < p1.length - 800])
        end, start = ("emek", 206.0 + short, 8), (COAST, CAR_FROM - on, 8)
        tr.at(*end, "stay", 15)
        straight(tr, end, start, speed)
        tr.at(*start, "stay", 60)
        Mover(tr, p2).run([("stop", s, 45, 0.0) for s, _ in p2.stops if 800 < s < p2.length - 800])
        tr.at(COAST, CAR_TO, 8, "platform", 60)
        return tr
    return build


ROWS = []  # (name, build(bundle, phase), most seconds of the stay published, ride pairs or None)
STORED = []  # (row, phase) of the fixtures


def row(name, build, most=0, pairs=None, store=0):
    """store: the tick phase of the stored fixture, one that failed before this round where
    there is one; None stores nothing."""
    ROWS.append((name, build, most, pairs))
    if store is not None:
        STORED.append((ROWS[-1], store))


HERE = lambda lo, hi: (BIN_M, 8.0)  # noqa: E731
for _kind in ("dark", "no_speed"):
    _n = _kind.replace("_", "-")
    row(f"break-900s-{_n}-arriving", break_of_journey(stand(900), (_kind, 300.0), (None, 0.0)))
    row(f"break-900s-{_n}-leaving", break_of_journey(stand(900), leave=(_kind, 100.0)))
    row(f"break-900s-{_n}-both", break_of_journey(stand(900), (_kind, 300.0), (_kind, 100.0)))
    row(f"home-900s-{_n}-arriving", home(900, arrive=_kind))
    row(f"home-900s-{_n}-leaving", home(900, leave=_kind))
row("break-3600s-no-speed-leaving", break_of_journey(stand(3600)))
row("break-900s-no-speed-5km-and-4km", break_of_journey(stand(900), ("no_speed", 5000.0), ("no_speed", 4000.0)))
row("break-170s-no-speed-both", break_of_journey(stand(170), ("no_speed", 300.0)))
row("home-240s-no-speed-leaving", home(240, leave="no_speed"))
# a stand the train itself could make stays whole
row("break-120s-no-speed-leaving", break_of_journey(stand(120)), 120, [(HOF, NETANYA)])
row("break-900s-clean", break_of_journey(stand(900), leave=(None, 0.0)), 0, [(HOF, BIN), (BIN, NETANYA)])

row("jump-60m-in-the-zone", break_of_journey(alternate(900, HERE, lambda lo, hi: (BIN_M + 60, 8.0))))
row("jump-out-before-the-zone", break_of_journey(alternate(900, HERE, lambda lo, hi: (lo - 60, 8.0))))
row("jump-out-past-the-zone", break_of_journey(alternate(900, HERE, lambda lo, hi: (hi + 30, 8.0))))
row("jump-out-past-the-zone-every-30s", break_of_journey(alternate(900, HERE, lambda lo, hi: (hi + 30, 8.0), 30)))
row("jump-between-two-zones", car_stands(CAR_FROM, CAR_TO, lambda b: [(20910.0, 900)], jump=(21035.0, 20788.0)))
row("jump-gap-and-one-zone", car_stands(CAR_FROM, CAR_TO, lambda b: [(20910.0, 900)], jump=(20900.0, 20788.0)))
for _on, _off in ((95.0, 110.0), (60.0, 140.0), (8.0, 400.0)):
    row(f"off-every-second-fix-{_on:.0f}m-{_off:.0f}m", break_of_journey(
        alternate(900, lambda lo, hi, d=_on: (BIN_M - 200, d), lambda lo, hi, d=_off: (BIN_M - 200, d))))
row("two-groups-300s", break_of_journey(two_groups(300, 5, 5)), store=None)
row("two-groups-900s", break_of_journey(two_groups(900, 20, 20)), store=None)
row("two-groups-900s-rejected-between", break_of_journey(two_groups(900, 5, 5, between=60.0)))
for _side, _n in ((-1, "before"), (1, "past")):
    for _m in (20, 100):
        for _wait in (0, 120):
            row(f"walk-out-{_m}m-{_n}-wait-{_wait}s", break_of_journey(walk_out(_m, _wait, _side)),
                store=0 if (_m, _wait) == (20, 120) else None)
row("hamifratz-walk", hamifratz_walk(100.0, 300.0))
row("hamifratz-run", hamifratz_walk(100.0, 300.0, 3.5), store=1)
row("hops-7-stands-165s-120m", car_stands(M[ATLIT], M[HADERA], _hops(7, 120, 165)))
row("hops-4-stands-600s-260m", car_stands(M[ATLIT], M[HADERA], _hops(4, 260, 600)), store=None)
row("hops-4-stands-600s-260m-no-speed", car_stands(M[ATLIT], M[HADERA], _hops(4, 260, 600), quiet=True))
row("zones-900s-and-900s-no-speed", car_stands(CAR_FROM, CAR_TO, _haim_motzkin(900, 900), quiet=True, tail=150.0))
row("zones-165s-and-900s", car_stands(CAR_FROM, CAR_TO, _haim_motzkin(165, 900), tail=150.0), 170, store=3)
# the known residual: every stand between two fast stretches counts alone
row("residual-zones-165s-and-165s", car_stands(CAR_FROM, CAR_TO, _haim_motzkin(165, 165)), 340, [(HAMIFRATZ, AKKO)])
row("residual-hops-4-stands-165s-260m", car_stands(M[ATLIT], M[HADERA], _hops(4, 260, 165)), 670, [(ATLIT, HADERA)])


def published(r, labels):
    """Seconds of the stay in the rides."""
    return 5 * sum(labels[s["tick"]] == "stay" for x in r["rides"] for s in x["samples"])


def trace(r, bundle, geom, phase=0):
    """(recording, labels, check) of a row."""
    _, build, most, pairs = r
    rec, labels = build(bundle, phase).recording(geom)

    def check(res):
        got = [(x["from_station"], x["to_station"]) for x in res["rides"]]
        whole = most == 0 or pairs is None or published(res, labels) > most - 15
        return res["status"] == "ok" and published(res, labels) <= most and whole and pairs in (None, got)
    return rec, labels, check


CASES = [{"id": f"stationstay-{r[0]}", "rule": "F5", "build": lambda bundle, geom, r=r, ph=ph: trace(r, bundle, geom, ph)}
         for r, ph in STORED]
