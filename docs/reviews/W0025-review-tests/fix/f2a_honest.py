"""Review of the zone edge fix (ticket 0050), F2a: honest recordings at the places where the three
rules meet, through the unchanged privacy filter (tools/privacy_ref) and then through the database.

    python f2a_honest.py <repository root> <database url> <place> <seed> <recordings> <out.jsonl>

Places: hahagana, switch_a1, switch_coast, edges, kiryat. Every ride the filter publishes is uploaded
as the phone would (5 decimals, whole seconds) to app.ride_positions and asked of app.leg_recheck,
app.filter_recheck_ends and app.slow_stretch_s, which is what app.finish_check does after C2. A ride is
refused when a rule fails, when the ends find no pair, or when the pair is not the filter's.

How far each ride reached a rule is counted with the helpers of the Python model on the positions the
database found. The verdict never comes from the model.
"""
import collections
import json
import os
import random
import sys

ROOT, DSN, PLACE, SEED, COUNT, OUT = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5]), sys.argv[6]
os.environ["RM_DB_URL"] = DSN
sys.path[:0] = [ROOT + "/supabase/harness", ROOT + "/tools/ingest_ref", ROOT + "/tools/privacy_ref"]

import psycopg  # noqa: E402
from ends_checks import quicken  # noqa: E402
from geometry_checks import full_track  # noqa: E402
from ingest_ref import recheck_legs as legs  # noqa: E402
from ingest_ref.config import load_config  # noqa: E402
from ingest_ref.paths import bundle_path, latest_geom_version  # noqa: E402
from ingest_ref.recheck_track import Limits, RideTrack, Row, parts  # noqa: E402
from privacy_ref.geo import Bundle, along  # noqa: E402
from privacy_ref.model import filter_recording  # noqa: E402
from privacy_ref.paths import load_params  # noqa: E402
from privacy_ref.synth import beside  # noqa: E402

V = latest_geom_version()
G = Bundle.load(bundle_path(V))
PARAMS = load_params()
TICKS = [250, 500, 1000, 2000, 3000, 5000, 5000, 5000, 7000, 10000, 15000]


# ---- a train on a path ---------------------------------------------------------------------------
class Path:
    """The way over the given positions (line, m), as pieces (line, m1, m2)."""

    def __init__(self, *waypoints):
        self.start, self.pieces = waypoints[0], []
        for a, b in zip(waypoints, waypoints[1:]):
            self.pieces += G.step(a, b)[2]
        self.length = sum(abs(m2 - m1) for _, m1, m2 in self.pieces)

    def at(self, s):
        return along(self.pieces, min(max(s, 0.0), self.length), self.start)

    def s_of(self, line, m):
        """Distance along the path of a position on it, None when the path does not pass there."""
        done = 0.0
        for name, m1, m2 in self.pieces:
            if name == line and min(m1, m2) <= m <= max(m1, m2):
                return done + abs(m - m1)
            done += abs(m2 - m1)
        return None


class Train:
    """Fixes (t_ms, s, speed or None) one after the other along a path."""

    def __init__(self, rng):
        self.rng, self.s, self.t, self.fixes, self.last_fast = rng, 0.0, 0, [], 0
        self.tick = rng.choice(TICKS)
        self.stand_tick = self.tick if rng.random() < 0.7 else rng.choice(TICKS)
        self.bursts = rng.choice([0, 0, 0.05, 0.3])
        self.no_fix = rng.choice([0, 0, 0, 0.03])
        self.no_speed = rng.choice([0, 0, 0, 0.1, 0.3])
        self.no_speed_stand = rng.choice([0, 0, 0.1, 0.5, 1.0])
        self.noise = rng.choice([0, 0, 0.5, 2.0])
        self.cruise = rng.uniform(16, 42)

    def _ms(self, tick):
        if self.rng.random() < self.bursts:
            return self.rng.randint(250, 900)
        return min(15000, max(250, tick + self.rng.randint(-60, 60)))

    def _fix(self, ms, speed, noise=0.0, lost=None):
        self.t += ms
        if self.rng.random() >= self.no_fix:
            known = speed is not None and self.rng.random() >= (self.no_speed if lost is None else lost)
            self.fixes.append((self.t, self.s + self.rng.uniform(-noise, noise), speed if known else None))
            if known and speed >= 8:
                self.last_fast = self.t

    def go(self, to, mps=None, field="same"):
        mps = mps or self.cruise
        while to - self.s > 1e-6:
            ms = self._ms(self.tick)
            self.s += min(mps * ms / 1000, to - self.s)
            self._fix(ms, mps if field == "same" else field)

    def arrive(self, at):
        """To a place, the last metres now and then slowly or without a speed."""
        kind = self.rng.choice(["sharp", "sharp", "sharp", "slow", "quiet"])
        if kind == "slow":
            self.go(at - self.rng.uniform(10, 80))
            self.go(at, self.rng.uniform(2, 7.5))
        elif kind == "quiet":
            self.go(at - self.rng.uniform(100, 600))
            self.go(at, field=None)
        else:
            self.go(at)

    def stand(self, end, fast):
        """At rest until `end` ms. fast: the first and the last fix carry a fast speed field, which
        makes them fixes of the moving groups beside the stand."""
        if fast:
            self.t += 1000
            self.fixes.append((self.t, self.s, 12.0))
        while self.t < end:
            self._fix(min(self._ms(self.stand_tick), max(250, end - self.t)), 0.0, self.noise, self.no_speed_stand)
        if fast:
            self.t += 1000
            self.fixes.append((self.t, self.s, 12.0))

    def zigzag(self, end):
        """To and fro at 8 m/s and a little more, without speeds: train steps for the filter."""
        way, home = 1, self.s
        while self.t < end:
            ms = self._ms(self.stand_tick)
            self.s += way * self.rng.uniform(8.03, 9.5) * ms / 1000
            self._fix(ms, None)
            way = -1 if self.s > home else 1

    def halt(self, at, seconds):
        """A stand at a place. `seconds` is what the filter measures at most: from the last fix with a
        fast speed field before the stand to the first one after it, slow metres on both sides included."""
        self.arrive(at)
        fast, slow = self.rng.random() < 0.6, self.rng.random() < 0.25
        metres, mps = self.rng.uniform(5, 45), self.rng.uniform(3, 7.5)
        after = (self.tick + 60) * (1 + int(metres / (mps * self.tick / 1000))) + self.tick + 60 if slow else (
            1000 if fast else self.tick + 60)
        end = max(self.t + 2000, self.last_fast + int(1000 * seconds) - after)
        if self.rng.random() < 0.1:
            self.zigzag(end)
        else:
            self.stand(end, fast)
        if slow:
            self.go(self.s + metres, mps)


def near(rng, limit):
    """Seconds: most often a little under what the filter allows, now and then over it."""
    kind = rng.random()
    if kind < 0.65:
        return limit - rng.uniform(0.5, 14)
    return limit + rng.uniform(0.2, 9) if kind < 0.8 else rng.uniform(15, limit)


def recording(rng, train, path, dark=False):
    """The train's fixes beside the path. dark: no fix deep inside a tunnel, as on a real phone."""
    ticks, bias = [], rng.choice([0.0, rng.uniform(-6, 6), rng.uniform(-6, 6), rng.uniform(-15, 15)])
    sigma, acc = rng.choice([0.3, 2.0, 2.0, 5.0]), rng.choice([4.0, 8.0, 8.0, 20.0])
    for t, s, speed in train.fixes:
        line, m = path.at(s)
        if dark and G.by_id[line].tunnel_interior(m, 150):
            ticks.append({"t_ms": t})
            continue
        lat, lon = beside(G, line, m, bias + rng.gauss(0, sigma))
        fix = {"lat": lat, "lon": lon, "acc_m": acc, "fix_t_ms": t, "mock": False}
        ticks.append({"t_ms": t, "fix": fix if speed is None else {**fix, "speed_mps": speed}})
    return {"filter_version": 1, "geom_version": V, "wall_ms_at_t0": 1798000000000, "ticks": ticks}


def run(rng, path, halts, way, dark=False):
    """halts: [(s, seconds)] along the path as given. way -1: the same places from the other end."""
    if way < 0:
        path, halts = Path(*reversed(path.waypoints)), [(path.length - s, sec) for s, sec in halts]
    train = Train(rng)
    for s, seconds in sorted(halts):
        if s > train.s + 1:
            train.halt(s, seconds)
    train.go(path.length)
    return recording(rng, train, path, dark), train


def way_of(*waypoints):
    path = Path(*waypoints)
    path.waypoints = waypoints
    return path


# ---- the places ----------------------------------------------------------------------------------
def hahagana(rng):
    """Tel Aviv HaHagana, where a1 (389 to 424 m) and ayalon (6,167 to 6,209 m) keep two lines on the
    server's track, inside the zone. A stand there on the way, or the ride ends or starts there."""
    north = rng.choice([("ayalon", 2128.0), ("ayalon", 3431.0), ("ayalon", 40.0)])
    south = rng.choice([("ayalon", 9792.0), ("ayalon", 12109.0), ("a1", 10942.0), ("lod", 2801.0), ("lod", 6539.0)])
    path = way_of(north, south)
    on_a1 = south[0] != "ayalon"
    spot = path.s_of("a1", rng.uniform(383, 430)) if on_a1 else path.s_of("ayalon", rng.uniform(6160, 6216))
    platform = path.s_of("ayalon", 5786.0 - rng.uniform(0, 150))
    edge = path.s_of("a1", 476.0 + rng.uniform(-4.5, 4.5)) if on_a1 else path.s_of("ayalon", 6260.0 + rng.uniform(-4.5, 4.5))
    kind = rng.choice(["way", "way", "end", "end at spot", "two", "edge"])
    if kind == "way":
        halts = [(spot, near(rng, 180))]
    elif kind == "end":  # a long stand at the platform, a short one in the two-line stretch
        halts = [(platform, rng.uniform(200, 700)), (spot, rng.uniform(10, 178))]
    elif kind == "end at spot":
        halts = [(spot, rng.uniform(185, 700))]
    elif kind == "two":
        halts = [(platform, near(rng, 180)), (spot, near(rng, 180))]
    else:
        halts = [(spot, rng.uniform(20, 170)), (edge, near(rng, 180))]
    if rng.random() < 0.3 and on_a1:  # and a signal stop on the open track of a1
        halts.append((path.s_of("a1", rng.uniform(900, 6000)), near(rng, 480)))
    return path, halts, kind, rng.random() < 0.5


def _two_stops(rng, first, later):
    """A track stop at `first` and now and then a second one in the same leg; together under 480 s."""
    if later is None or rng.random() < 0.4:
        return [(first, near(rng, 480))]
    total = near(rng, 480)
    share = rng.uniform(0.15, 0.85)
    return [(first, total * share), (later, total * (1 - share))]


def switch_a1(rng):
    """The switch of a1 and lod (a1 6,809 to 6,832 m with lod 0 to 18 m), inside a tunnel of a1: a
    fix placed on a1 there is no fix for the filter, one placed on lod is."""
    north = rng.choice([("a1", 10.0), ("ayalon", 3431.0), ("ayalon", 2128.0)])
    south = rng.choice([("a1", 10942.0), ("lod", 2801.0), ("lod", 2801.0), ("lod", 6539.0)])
    path = way_of(north, south)
    lod = south[0] == "lod"
    spots = [("a1", rng.uniform(6380, 6580)), ("a1", rng.uniform(6790, 6813.9))]
    spots += [("lod", rng.uniform(0.1, 25)), ("lod", rng.uniform(18, 150))] if lod else [("a1", rng.uniform(6814.1, 6840)), ("a1", rng.uniform(6920, 7110))]
    first = path.s_of(*rng.choice(spots))
    far = [("a1", rng.uniform(1000, 6000))] + ([("lod", rng.uniform(400, 2300))] if lod else [("a1", rng.uniform(8000, 10400))])
    kind = "lod" if lod else "a1"
    return path, _two_stops(rng, first, path.s_of(*rng.choice(far))), kind, rng.random() < 0.4


def switch_coast(rng):
    """The switch of coast and east (coast 76,364 to 76,386 m with east 0 to 21 m), on open track."""
    north = rng.choice([("coast", 70688.0), ("coast", 73967.0)])
    south = rng.choice([("coast", 81678.0), ("east", 2700.0), ("east", 2700.0)])
    path = way_of(north, south)
    east = south[0] == "east"
    spots = [("coast", rng.uniform(76325, 76364)), ("coast", rng.uniform(76364, 76367.9))]
    spots += [("east", rng.uniform(0.1, 21)), ("east", rng.uniform(21, 70))] if east else [("coast", rng.uniform(76368.1, 76386)), ("coast", rng.uniform(76386, 76440))]
    first = path.s_of(*rng.choice(spots))
    far = [("coast", rng.uniform(74500, 76200)), ("coast", 74378.0 + rng.uniform(0.3, 4.5))]
    far += [("east", rng.uniform(150, 1900)), ("east", 2065.0 - rng.uniform(0.3, 4.5))] if east else [("coast", rng.uniform(76600, 81100)), ("coast", 81236.0 - rng.uniform(0.3, 4.5))]
    kind = "east" if east else "coast"
    return path, _two_stops(rng, first, path.s_of(*rng.choice(far))), kind, False


def _off(rng):
    return rng.choice([1.0, 1.0, rng.uniform(0.2, 4.5)])


def edges(rng):
    """A station on the way on any line. A track stop that ends 1 m outside an edge of its zone, a stand
    1 m inside one, or both in one ride with the station between them."""
    while True:
        line = rng.choice(G.lines)
        zones = sorted(on["zone_m"] for st in G.stations for on in st.on if on["line"] == line.id)
        ways = [(a, mid, b) for x, a in enumerate(zones) for mid, b in zip(zones[x + 1:x + 4], zones[x + 2:x + 5])
                if 7000 < b[0] - a[1] < 16000 and mid[0] - a[1] > 400 and b[0] - mid[1] > 400]
        if ways:
            break
    a, mid, b = rng.choice(ways)
    path = way_of((line.id, a[0] + 20.0), (line.id, b[1] - 20.0))
    out_in, in_in = mid[0] - _off(rng), mid[0] + _off(rng)
    in_out, out_out = mid[1] - _off(rng), mid[1] + _off(rng)
    kind = rng.choice(["stop then stand", "stand then stop", "stop", "stand", "two stands", "two stops", "ends"])
    if kind == "stop then stand":
        places = [(out_in, 480), (in_out, 180)]
    elif kind == "stand then stop":
        places = [(in_in, 180), (out_out, 480)]
    elif kind == "stop":
        places = [(rng.choice([out_in, out_out]), 480)]
    elif kind == "stand":
        places = [(rng.choice([in_in, in_out]), 180)]
    elif kind == "two stands":
        places = [(in_in, 180), (in_out, 180)]
    elif kind == "two stops":  # the sum of the stops of one leg; the second one starts again after the zone
        places = [(a[1] + rng.uniform(300, 2000), 235), (out_in, 235)] if rng.random() < 0.5 else [(out_in, 470), (out_out, 470)]
    else:  # just outside the zones of the ride's own end stations
        places = [(a[1] + _off(rng), 480), (b[0] - _off(rng), 480)][:rng.choice([1, 2])]
    halts = [(path.s_of(line.id, m), near(rng, limit)) for m, limit in places]
    return path, halts, kind, False


def kiryat(rng):
    """Kiryat Motzkin (zone to 20,808 m of coast) and Kiryat Haim (from 21,015 m), 207 m apart: stands
    at both edges and between them, and rides that end or start in one of the two."""
    path = way_of(("coast", 8960.0), ("coast", rng.choice([23383.0, 25815.0])))
    m_in, gap, h_in = 20808.0 - _off(rng), rng.uniform(20808.3, 21014.7), 21015.0 + _off(rng)
    kind = rng.choice(["way", "way", "gap", "ends motzkin", "ends haim", "edges"])
    if kind == "way":
        places = [(rng.choice([m_in, h_in]), near(rng, 180))]
    elif kind == "gap":
        places = [(rng.choice([gap, 20808.0 + _off(rng), 21015.0 - _off(rng)]), near(rng, 480))]
    elif kind == "ends motzkin":  # a long stand at Motzkin's platform, a short one in Haim or between
        places = [(20369.0 + rng.uniform(-100, 100), rng.uniform(200, 700)), rng.choice([(h_in, near(rng, 180)), (gap, near(rng, 480))])]
    elif kind == "ends haim":
        places = [(21416.0 + rng.uniform(-100, 100), rng.uniform(200, 700)), rng.choice([(m_in, near(rng, 180)), (gap, near(rng, 480))])]
    else:
        places = [(m_in, near(rng, 180)), (h_in, near(rng, 180))]
    return path, [(path.s_of("coast", m), seconds) for m, seconds in places], kind, False


PLACES = {"hahagana": hahagana, "switch_a1": switch_a1, "switch_coast": switch_coast, "edges": edges, "kiryat": kiryat}


# ---- the database --------------------------------------------------------------------------------
SQL = """
with p as materialized (select app.ride_positions(%(v)s, %(samples)s::jsonb) as s)
select l.failed, l.stood, e.from_station, e.to_station, app.slow_stretch_s(%(v)s, p.s),
       (select jsonb_agg(jsonb_build_array(x.line_ids, x.ms) order by x.o)
        from unnest(p.s) with ordinality x(t, source, speed, line_ids, ms, o))
from p, app.leg_recheck(%(v)s, p.s) l, app.filter_recheck_ends(%(v)s, p.s, l.stood) e
"""


def upload(ride):
    """The samples as the phone sends them: offsets from 0, 5 decimals, speed and accuracy on gps only."""
    out = []
    for s in ride["samples"]:
        row = {"t_offset_s": s["t_offset_s"], "lat": round(s["lat"], 5), "lon": round(s["lon"], 5), "loc_source": s["loc_source"]}
        if s["loc_source"] == "gps":
            row.update({k: s[k] for k in ("accuracy_m", "speed_mps") if s.get(k) is not None})
        out.append(row)
    return out


# ---- how far a ride reached each rule (helpers of the model, positions of the database) ------------
def old_step_metres(track, i, j):
    return max(track.length(a, b) for a in track.kept[i] for b in track.kept[j])


def chain_before_s1(track, end):
    """chain_steps of the model without rule S: only the outer sample of a step is asked."""
    steps = list(zip(track.gps, track.gps[1:]))
    chain, row = [False] * len(steps), Row(track.limits)
    for k in reversed(range(len(steps))) if end else range(len(steps)):
        step = track.step(*steps[k])
        outer = steps[k][1] if end else steps[k][0]
        if step.seconds > track.limits.max_fix_gap_s:
            break
        if track.speed[outer] is None:
            if not row.add(step):
                break
        elif track.fast_field(outer):
            row.clear()
        else:
            break
        chain[k] = True
    return chain


def reach(track, ride):
    lim, n = track.limits, collections.Counter()
    chains = [dict(zip(track.gps, legs.chain_steps(track, end))) for end in (False, True)]
    for end in (False, True):
        before = dict(zip(track.gps, chain_before_s1(track, end)))
        for i, j in zip(track.gps, track.gps[1:]):
            if before[i] and not chains[end][i]:
                n["S ends the chain a step earlier"] = 1
                if track.slow(i, j):
                    n["that step is slow for certain"] = 1
    n["gps sample on two lines"] = int(any(len(track.kept[i]) > 1 for i in track.gps))
    for i, j in zip(track.gps, track.gps[1:]):
        if len(track._pairs(i, j)) < len(track.kept[i]) * len(track.kept[j]):
            n["J leaves out a pair"] = 1
            old = old_step_metres(track, i, j)
            if old > track.step(i, j).metres + 1e-6:
                n["J shortens a step"] = 1
                slow_old = lim.min_speed_mps * (track.t[j] - track.t[i] - 1) - 2 * lim.position_tol_m > old
                if track.slow(i, j) and not slow_old:
                    n["J makes a step slow for certain"] = 1
    stops, held_max, stop_max = [], 0, 0
    for part in parts(track):
        a, b = part.samples[0], part.samples[-1]
        seconds = track.t[b] - track.t[a]
        stands = legs.stand_steps(track, part, *chains)
        open_track = part.between and legs._on_open_track(track, part)
        at_edge = [i for i in part.samples if track.allowed_stations(i) - track.certain_stations(i)]
        n["part with a sample within 3 m of an edge"] |= int(bool(at_edge))
        if stands:
            n["stand step (D1)"] = 1
            if any(i in at_edge or j in at_edge for i, j, _ in stands):
                n["stand step with a sample within 3 m of an edge"] = 1
            if open_track and seconds <= lim.track_stop_s:
                n["stand steps left to a track stop (H.2)"] = 1
        trains = legs._train_steps(track, part, *chains)
        held = legs.held_times(track, part, stands, chains)
        longest = max(held.values(), default=0)
        held_max = max(held_max, longest)
        if trains and longest <= lim.station_stop_s:
            continue
        n["part asked as a track stop (C.2)"] = 1
        in_zone = max((i for i in track.gps if i < a and track.allowed_stations(i)
                       and not any(first <= i <= last for first, last, _ in stops)), default=-1)
        earlier = [s for _, last, s in stops if last > in_zone]
        if stops and len(earlier) < len(stops):
            n["sum started again after a zone"] = 1
        if earlier:
            n["second stop in the sum"] = 1
        if any(track.allowed_stations(i) for i in part.samples):
            n["track stop with a sample within 3 m before a zone"] = 1
        if open_track and seconds + sum(earlier) <= lim.track_stop_s + len(earlier):
            stops.append((a, b, seconds))
            stop_max = max(stop_max, seconds + sum(earlier))
    n["held 150 s or more"] = int(held_max >= 150)
    n["held 170 s or more"] = int(held_max >= 170)
    n["stops of 400 s or more"] = int(stop_max >= 400)
    n["stops of 460 s or more"] = int(stop_max >= 460)
    ends = {ride["from_station"], ride["to_station"]}
    close = lambda i: any(ends & track.stations_at(p, lim.position_tol_m) for p in track.kept[i])  # noqa: E731
    n["sample within 3 m of an end station's zone (H.1)"] = int(any(close(i) for i in range(len(track))))
    n["interpolated sample at an end"] = int(track.source[0] != "gps" or track.source[-1] != "gps")
    return n, held_max, stop_max


def model_answer(track):
    names = [name for name, rule in (("C", legs.rule_c), ("D", legs.rule_d), ("F", legs.rule_f)) if rule(track)]
    return names, sorted(legs.legs(track).stood), legs.slow_stretch_s(track)


def main():
    rng = random.Random(f"f2a {PLACE} {SEED}")
    limits, full = Limits.load(load_config()), full_track(V)
    quicken(full)
    total, kinds = collections.Counter(), collections.Counter()
    with psycopg.connect(DSN, autocommit=True) as conn, open(OUT, "w") as out:
        for k in range(COUNT):
            path, halts, kind, dark = PLACES[PLACE](rng)
            way = rng.choice([1, -1])
            rec, train = run(rng, path, halts, way, dark)
            result = filter_recording(rec, G, PARAMS)
            total["recordings"] += 1
            for ride in result["rides"]:
                samples = upload(ride)
                try:
                    failed, stood, frm, to, slow, kept = conn.execute(SQL, {"v": V, "samples": json.dumps(samples)}).fetchone()
                except psycopg.errors.DivisionByZero:  # rule F in SQL, two gps neighbours in one second
                    total["rides"] += 1
                    total["database raises"] += 1
                    out.write(json.dumps({"k": k, "kind": kind, "way": way, "tick": train.tick, "stand_tick": train.stand_tick,
                                          "raises": True, "upload": samples}) + "\n")
                    continue
                refused = sorted(set(["null"] if failed is None else failed) | ({"G"} if slow is None or slow > limits.slow_stretch_s else set())
                                 | ({"ends"} if frm is None else set())
                                 | ({"pair"} if frm is not None and (frm, to) != (ride["from_station"], ride["to_station"]) else set()))
                track = RideTrack(full, samples, [list(zip(a, b)) for a, b in kept], limits)
                n, held, stop = reach(track, ride)
                try:
                    same = (sorted(failed or []), sorted(set(stood or [])), slow) == tuple(model_answer(track))
                except ZeroDivisionError:  # rule F of the model, two samples in one second
                    same = None
                    total["model raises"] += 1
                total["rides"] += 1
                total["refused"] += bool(refused)
                total["model differs"] += same is False
                total.update({name: 1 for name, v in n.items() if v})
                kinds[kind, "rides"] += 1
                kinds[kind, "refused"] += bool(refused)
                row = {"k": k, "kind": kind, "way": way, "tick": train.tick, "stand_tick": train.stand_tick, "dark": dark,
                       "from": ride["from_station"], "to": ride["to_station"], "db": [failed, stood, frm, to, slow],
                       "refused": refused, "held": held, "stop": stop, "reach": sorted(name for name, v in n.items() if v),
                       "samples": len(samples), "duration": ride["duration_s"], "same": same}
                if refused or same is not True:
                    row["upload"], row["recording"] = samples, rec
                out.write(json.dumps(row) + "\n")
    print(f"{PLACE}: seed {SEED}, {total['recordings']} recordings, {total['rides']} rides, {total['refused']} refused, "
          f"{total['model differs']} where the model differs, {total['model raises']} where it raises, "
          f"{total['database raises']} where the database raises")
    for kind in sorted({k for k, _ in kinds}):
        print(f"  kind {kind}: {kinds[kind, 'rides']} rides, {kinds[kind, 'refused']} refused")
    for name, v in sorted(total.items()):
        if name not in ("recordings", "rides", "refused", "model differs", "model raises", "database raises"):
            print(f"  {v:5} {name}")


if __name__ == "__main__":
    main()
