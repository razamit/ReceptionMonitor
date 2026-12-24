"""Mode `legs` of run_privacy_fixtures.py: rules C, D, F and G in SQL (migration 20261223300300)
against the reference model, on the same positions, so only the rules can differ
(docs/plans/2026-12-23-server-recheck.md, sections 1 and 4; stage S6). A quick look: the full
comparison, from the samples and through the finish, is stage S7.

- made: a path between two stations cut into blocks (fast fixes, stands, slow fixes, gaps,
  interpolated samples, crawls with a fast speed field, turns), many with a number at or beside a limit
  of a rule. One ride in four has samples with a second position.
- at a switch: over a junction, from one line to the other, with a stand within 60 m of it, on the
  positions that app.ride_positions finds. There a sample keeps two lines and rule J decides, also with a
  sample every 5 s, which the simplified track of the whole rides (recheck_checks.py) does not show. The
  mode prints how many rides reach the rule, and for how many the model's answer hangs on it.
- beside an edge: a slow way into every station zone from each side that has room, with one sample 5 mm
  before the edge and one 5 mm after it. The made rides stand on an edge to the metre, and there an edge that is
  1 cm off gives the same answer as a tie of floats; here it does not.
- stored: the expected rides of the privacy fixtures, as they are and with one or two changes, on the
  positions that app.ride_positions finds.

The answer is the names of the rules that refuse, the stations in which the ride stood (for rule H) and
the seconds of the longest slow stretch. A
difference is a tie of floats, counted apart, only when the model gives the database's whole answer with
position_tol_m, or the zones of rule G, moved by a micrometre one way or the other. Each tie is printed with its
ride and the samples that lie so close to an edge. Any other difference fails."""

from __future__ import annotations

import collections
import dataclasses
import json
import multiprocessing
import random

from ends_checks import WORKERS, quicken
from ends_rides import EXTRA, GPS, INTER, Maker, stored_rides
from geometry_checks import full_track
from rpcdb import connect

from ingest_ref import recheck_legs as legs  # noqa: E402
from ingest_ref.config import load_config  # noqa: E402
from ingest_ref.paths import bundle_path  # noqa: E402
from ingest_ref.recheck_track import Limits, RideTrack, kept_lines  # noqa: E402
from privacy_ref.geo import Bundle  # noqa: E402

SQL = """
with p as materialized (select (select array_agg(row((r.v->>0)::int, r.v->>1, (r.v->>2)::float8,
  array(select l.x->>0 from jsonb_array_elements(r.v->3) with ordinality l(x, o) order by l.o),
  array(select (l.x->>1)::float8 from jsonb_array_elements(r.v->3) with ordinality l(x, o) order by l.o))::app.ride_position order by r.o)
  from jsonb_array_elements(%(rows)s) with ordinality r(v, o)) as s)
select l.failed, l.stood, app.slow_stretch_s(%(v)s, p.s) from p, app.leg_recheck(%(v)s, p.s) l
"""
TIE_M = 1e-6
BESIDE_M = 0.005
PLACE = "select jsonb_agg(jsonb_build_array(x.line_ids, x.ms) order by o) from unnest(app.ride_positions(%(v)s, %(rows)s)) with ordinality x(t, source, speed, line_ids, ms, o)"


def model(track):
    names = [name for name, rule in (("C", legs.rule_c), ("D", legs.rule_d), ("F", legs.rule_f)) if rule(track)]
    return names, sorted(legs.legs(track).stood), legs.slow_stretch_s(track)


# ---- made rides: rows [seconds to the next row, metres along the way, speed or None, source] ----------
class Blocks:
    def __init__(self, g, rnd):
        self.g, self.rnd, self.maker = g, rnd, Maker(g, rnd)

    def ride(self):
        rnd = self.rnd
        way = self.maker.way((False, False))
        self.rows, self.d, self.stop = [], way.zone_edge(False) + rnd.uniform(5, 300), way.length - way.zone_edge(True) - 5
        zones = way.other_zones(False, 3.0)
        if rnd.random() < 0.15:  # the ride starts with interpolated samples
            self.even()
        calm = rnd.random() < 0.5  # mostly fast fixes, so that one block decides
        while self.d < self.stop and len(self.rows) < 700:
            self.fast()
            if rnd.random() < (0.25 if calm else 0.8):
                ahead = [z for z in zones if z > self.d]
                if ahead and rnd.random() < 0.4:  # go to a place at the edge of a zone, or in it
                    edge = ahead[0] + rnd.choice((0, 0.1, -0.1, 1, -1, 6, -6, 200, 400)) + rnd.choice((0, 3, -3))
                    while self.d < edge - 200:
                        self.add(5, 150, 30)
                    self.d = edge
                rnd.choice((self.stand, self.stand, self.slow, self.gap, self.even, self.crawl, self.turns, self.quiet))()
        if rnd.random() < 0.15:
            self.even()
        self.add(5, 0, rnd.choice((30, 30, None, 0)))
        return self.placed(way)

    def add(self, dt, metres, speed, source=GPS):
        self.rows.append([dt, self.d, speed, source])
        self.d += metres

    def fast(self):
        rnd = self.rnd
        n, dt = rnd.choice((1, 2, 3, 3, 4, 10, 30)), rnd.choice((1, 2, 5, 5, 5, 15))
        v = rnd.choice((9, 25, 30, 40))
        step = rnd.choice((v * dt, v * dt, v * dt, 27, 26.9))
        for _ in range(n):
            self.add(dt, step, rnd.choice((v, v, v, v, v, v, 8)))

    def stand(self):
        rnd = self.rnd
        seconds = rnd.choice((160, 180, 235, 240, 300, 475, 480, 600)) + rnd.choice((-1, 0, 0, 1, 5, -5))
        dt, speed = rnd.choice((1, 5, 5, 5, 15)), rnd.choice((0, 0, 0, None, None, 7.9))
        noise = rnd.choice((0, 0, 1, 5))
        while seconds > 0:
            self.add(min(dt, seconds), rnd.uniform(-noise, noise), speed)
            seconds -= dt

    def slow(self):
        rnd = self.rnd
        v, dt, speed = rnd.choice((1, 5, 6.9, 7.5, 8, 9)), rnd.choice((1, 5, 5, 12)), rnd.choice((None, None, 5))
        for _ in range(rnd.choice((1, 2, 3, 8, 30, 60))):
            self.add(dt, v * dt, speed)

    def gap(self):
        dt = self.rnd.choice((15, 16, 16, 17, 60, 600))
        self.add(dt, max(0.0, 8 * (dt - 1) - 6 + self.rnd.choice((0, 0.1, -0.1, 5, -5, 500))), self.rnd.choice((30, None, 5)))

    def even(self):
        """Interpolated samples: even, or one of them at the slack of rule F."""
        rnd = self.rnd
        n, dt, v = rnd.choice((1, 3, 10, 40)), rnd.choice((1, 5, 5)), rnd.choice((5, 7, 8, 20, 30))
        self.add(dt, v * dt, rnd.choice((30, None)), rnd.choice((GPS, GPS, INTER)) if self.rows else INTER)
        length, seconds = v * dt * (n + 1), dt * (n + 1)
        off = rnd.randrange(n) if rnd.random() < 0.5 and seconds > 1 else None
        for k in range(n):
            self.add(dt, v * dt, None, INTER)
            if k == off:
                self.rows[-1][1] += rnd.choice((1, -1)) * (length / (seconds - 1) + 6 + rnd.choice((0, 0.1, -0.1, 20)))

    def crawl(self):
        rnd, dt = self.rnd, self.rnd.choice((5, 5, 10))
        source = rnd.choice((GPS, GPS, INTER))
        for _ in range(600 // dt + rnd.choice((-20, -1, 0, 1))):
            self.add(dt, dt * rnd.choice((1, 1, 1, 7.9)), 9 if source == GPS else None, source)

    def turns(self):
        rnd = self.rnd
        dt, speed, step = rnd.choice((1, 2, 5)), rnd.choice((None, None, 9)), rnd.choice((3, 5, 10, 60))
        for k in range(rnd.choice((4, 20, 60))):
            self.add(dt, step if k % 2 else -step, speed)

    def quiet(self):
        """Train speed without a speed field."""
        for _ in range(self.rnd.choice((2, 5, 40))):
            self.add(5, 150, None)

    def placed(self, way):
        rnd, t, samples, kept = self.rnd, 0, [], []
        doubles = rnd.random() < 0.25
        for dt, d, speed, source in self.rows:
            line, m = way.at(False, min(max(d, 0.0), way.length))
            places = [(line, m)]
            if doubles and rnd.random() < 0.1:
                far = min(max(m + rnd.choice((2, -2, 30, 800, -800)), 0.0), self.g.by_id[line].length_m)
                places.insert(rnd.randrange(2), (line, far))
            samples.append({"t_offset_s": t, "loc_source": source, **({} if speed is None else {"speed_mps": speed})})
            kept.append(places)
            t += dt
        return samples, kept


def at_a_switch(g, rnd):
    """Samples of a ride over a junction of the track g, with a stand near it."""
    def place(d):  # d metres after the junction, below 0 before it
        return g.latlon((a, am - before * d) if d < 0 else (b, bm + after * d))

    for _ in range(100):  # until a sample at the stand keeps two lines
        a, am, b, bm = rnd.choice(g.junctions)
        ways = [[w for w in (1, -1) if 0 <= m + w * 1500 <= g.by_id[line].length_m] for line, m in ((a, am), (b, bm))]
        if not all(ways):
            continue
        (before, after), at = map(rnd.choice, ways), rnd.uniform(-60, 60)
        if len(kept_lines(g, *place(at), 4.0)) > 1:
            break
    v, dt, field = rnd.choice((20, 30)), rnd.choice((2, 3, 5, 5, 5, 5, 15)), rnd.choice((0.0, 0.0, 0.0, 9.0, None, 7.9))
    noise = rnd.choice((0, 0, 1, 5, 13))
    seconds = rnd.choice((15, 60, 170, 200, 470, 480, 490, 590, 610, 1150)) + rnd.choice((0, 0, 1, 5))
    source = rnd.choice((GPS, GPS, GPS, GPS, INTER))
    rows = [(5, d, v, GPS) for d in range(-1500, int(at), 5 * v)]
    rows += [(dt, at + (noise if k % 2 else -noise), field, source) for k in range(max(1, seconds // dt))]
    if rnd.random() < 0.8:  # else the ride ends at rest
        rows += [(5, d, v, GPS) for d in range(int(at) + v, 1500, 5 * v)]
    if rnd.random() < 0.5:
        rows = [(rows[k - 1][0], *r[1:]) for k, r in reversed(list(enumerate(rows)))]
    t, out = 0, []
    for step, d, speed, src in rows:
        lat, lon = place(d)
        out.append({"t_offset_s": t, "lat": round(lat, 5), "lon": round(lon, 5), "loc_source": src,
                    **({"speed_mps": speed} if src == GPS and speed is not None else {})})
        t += step
    return out


def beside_the_edges(g):
    """(label, samples, kept) for each edge of a zone with 200 m of its line outside it."""
    for st in g.stations:
        for on in st.on:
            for edge, out in ((on["zone_m"][0], -1), (on["zone_m"][1], 1)):
                way = [edge + out * (BESIDE_M + 20 * k) for k in range(10, -1, -1)] + [edge - out * (BESIDE_M + 20 * k) for k in range(2)]
                if all(0 <= m <= g.by_id[on["line"]].length_m for m in way):
                    yield (f"{st.id} {on['line']} {edge}", [{"t_offset_s": 5 * k, "loc_source": GPS} for k in range(len(way))],
                           [[(on["line"], m)] for m in way])


class _WithoutJ(RideTrack):
    def _pairs(self, i, j):
        return [(a, b) for a in self.kept[i] for b in self.kept[j]]


class _ZonesMoved(RideTrack):
    """The zones of rule G grown by `by` metres. Only G asks for a zone as it is, with 0; the other rules
    ask with position_tol_m."""
    def __init__(self, *args, by):
        super().__init__(*args)
        self.by = by

    def stations_at(self, pos, grow_m):
        return super().stations_at(pos, grow_m or self.by)


def tie_of(have, full, samples, kept, limits):
    """What a micrometre has to move for the model to give the database's answer, with the samples that
    then lie on the other side of an edge; None when nothing does."""
    def tol(by):
        return RideTrack(full, samples, kept, dataclasses.replace(limits, position_tol_m=limits.position_tol_m + by))

    def zones(by):
        return _ZonesMoved(full, samples, kept, limits, by=by)

    asked = (("position_tol_m", tol, lambda track, i: (track.allowed_stations(i), track.certain_stations(i))),
             ("the zones of G", zones, lambda track, i: [track.stations_at(p, 0) for p in track.kept[i]]))
    for what, moved, places in asked:
        up, down = moved(TIE_M), moved(-TIE_M)
        if have in (model(up), model(down)):
            at = [f"sample {i} at {kept[i]}" for i in range(len(kept)) if places(up, i) != places(down, i)]
            return f"{what} moved: {'; '.join(at) or 'no sample at an edge'}"
    return None


# ---- the comparison -----------------------------------------------------------------------------------
def _part(args):
    version, seed, part, of, count = args
    conn, limits = connect(), Limits.load(load_config())
    phone, full = Bundle.load(bundle_path(version)), full_track(version)
    quicken(full)
    rnd = random.Random(f"legs {seed} {version} {part}")
    switches = random.Random(f"legs at a switch {seed} {version} {part}")  # its own, so the other rides stay as they were
    blocks, maker, n, bad, ties = Blocks(phone, rnd), Maker(phone, rnd), collections.Counter(), [], []

    def compare(kind, label, samples, kept):
        rows = [[s["t_offset_s"], s["loc_source"], s.get("speed_mps"), k] for s, k in zip(samples, kept)]
        names, stood, longest = conn.execute(SQL, {"v": version, "rows": json.dumps(rows)}).fetchone()
        have = names, sorted(set(stood)), longest
        want = model(RideTrack(full, samples, kept, limits))
        n["rides", kind] += 1
        n["samples", kind] += len(samples)
        refused = "".join(want[0]) + ("G" if want[2] > limits.slow_stretch_s else "")
        n["refused by", refused or "none"] += 1
        n["stood in", str(len(want[1]))] += 1
        if have == want:
            return
        if tie := tie_of(have, full, samples, kept, limits):
            n["tie of floats", kind] += 1
            ties.append(f"{version} {kind} {label}: database {have}, model {want}, {tie}")
        else:
            bad.append((f"{version} {kind} {label}: database {have}, model {want}", rows))

    for k in range(part, count, of):
        compare("made", f"part {part} ride {k}", *blocks.ride())
    for k in range(part, count, of):
        samples = at_a_switch(full, switches)
        kept = conn.execute(PLACE, {"v": version, "rows": json.dumps(samples)}).fetchone()[0]
        kept = [list(zip(a, b)) for a, b in kept]
        compare("at a switch", f"part {part} ride {k}", samples, kept)
        with_j, without = RideTrack(full, samples, kept, limits), _WithoutJ(full, samples, kept, limits)
        gps = list(zip(with_j.gps, with_j.gps[1:]))
        n["rule J", "reached"] += any(with_j.step(i, j) != without.step(i, j) for i, j in gps)
        n["rule J", "the answer hangs on it"] += model(with_j) != model(without)
    for ride in list(beside_the_edges(full))[part::of]:
        compare("beside an edge", *ride)
    for name, samples, _, _ in stored_rides("2026-12-20.3")[part::of]:
        for changed in (False, True):
            samples = maker.changed(samples) if changed else samples
            if EXTRA in {s["loc_source"] for s in samples} and changed:
                continue  # a change can break A0, which these rules rely on
            kept = conn.execute(PLACE, {"v": version, "rows": json.dumps(samples)}).fetchone()[0]
            compare("stored, changed" if changed else "stored", name, samples, [list(zip(a, b)) for a, b in kept])
    conn.close()
    return n, bad, ties


def run_legs(db, seed: int, count: int, dump=None) -> int:
    versions = [r[0] for r in db.conn.execute("select geom_version from app.geom_versions order by 1")]
    total, bad, ties = collections.Counter(), [], []
    with multiprocessing.get_context("spawn").Pool(WORKERS) as pool:
        for n, b, t in pool.imap_unordered(_part, [(v, seed, p, WORKERS, count) for v in versions for p in range(WORKERS)]):
            total, bad, ties = total + n, bad + b, ties + t
    for what in ("rides", "samples", "refused by", "stood in", "rule J", "tie of floats"):
        print(f"legs: {what}:", ", ".join(f"{k[1]} {v}" for k, v in sorted(total.items()) if k[0] == what) or "none")
    for text in ties:
        print("  tie", text)
    print(f"legs: seed {seed}, {len(bad)} unexplained")
    for text, _ in bad[:12]:
        print("  FAIL", text)
    if dump:
        dump.write_text(json.dumps(bad))
    return len(bad)
