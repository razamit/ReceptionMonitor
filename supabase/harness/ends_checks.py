"""Mode `ends` of run_privacy_fixtures.py: rules A, B, E and H in SQL (migrations 20261223300150
and 20261223300200) against the reference model, on every geometry version
(docs/plans/2026-12-23-server-recheck.md, sections 1, 4 and 5; stage S5).

Every ride (ends_rides.py) is compared by its parts: the chain of each end, the stations near
each end with their distance, whether the ride passes through them, the conditions of rules A
and E that each of them fails, and the pair of the finish. Three comparisons:

- rules: the same positions on both sides, so only the rules differ. `built` rides give theirs
  without a projection, two for some samples; for the others the model takes the positions that
  app.ride_positions found. Not compared: a limit met within EXACT_M, where floats decide.
- full track: the model places the samples itself on the server's full resolution lines.
- phone bundle: the same on the phone's lines, the answer (refused, or the pair) only.

In the last two the positions differ a little (the plan's section 4). A difference counts as
rounding, named and counted, when the samples keep other lines, when the model gives the
database's part with the position tolerance moved by `STEP_M`, or (phone) when two passing pairs lie within
`4e` of each other. Anything else is a failure. The report also has the rides that lie that
close to a limit whether or not the answers differ: the plan's ceiling for them is 2 percent
of the rides that are not made to lie there."""

from __future__ import annotations

import collections
import dataclasses
import functools
import json
import multiprocessing
import random

from ends_rides import EXTRA, Maker, stored_rides
from geometry_checks import GEOMETRY, full_track
from rpcdb import connect

from ingest_ref import recheck_ends as re_ends  # noqa: E402
from ingest_ref.config import load_config  # noqa: E402
from ingest_ref.paths import bundle_path  # noqa: E402
from ingest_ref.recheck_ends import EndLimits  # noqa: E402
from ingest_ref.recheck_track import Limits, RideTrack  # noqa: E402
from privacy_ref.geo import Bundle, project_on_segment  # noqa: E402

EXACT_M = 1e-6
EDGE_M = 2.0  # how far the limits move to count the rides beside each
STEP_M = {"full track": 0.1, "phone bundle": 1.0}  # above the chainage differences of S4: 0.032 and 0.97 m
NEAR_M = {"rules": 1e-6, "full track": 0.1}  # distances to a zone
CEILING = 0.02
WORKERS = 10

SQL = """
with p as materialized (select {positions} as s),
l as materialized (select x.stood from p, app.leg_recheck(%(v)s, p.s) x),
e as (select k.at_end, (p.s[case when k.at_end then cardinality(p.s) else 1 end]).* from p, (values (false), (true)) k(at_end))
select jsonb_build_object(
  'kept', (select jsonb_agg(jsonb_build_array(x.line_ids, x.ms)) from p, unnest(p.s) x),
  'chain', (select jsonb_build_array(app.filter_recheck_chain(%(v)s, p.s, false), app.filter_recheck_chain(%(v)s, p.s, true)) from p),
  'pair', (select jsonb_build_array(f.from_station, f.to_station) from p, l, app.filter_recheck_ends(%(v)s, p.s, l.stood) f),
  'near', (select coalesce(jsonb_agg(jsonb_build_array(e.at_end, n.station_id, n.d, app.in_station_zone(%(v)s, p.s, array[n.station_id], 3, false) or n.station_id = any(l.stood),
                                     app.filter_recheck_f7(%(v)s, p.s, e.at_end, n.station_id))), '[]')
           from p, l, e, app.near_stations(%(v)s, e.line_ids, e.ms, 306) n))
"""
PROJECTED = SQL.format(positions="app.ride_positions(%(v)s, %(rows)s)")
GIVEN = SQL.format(positions="""(select array_agg(row((r.v->>0)::int, r.v->>1, (r.v->>2)::float8,
  array(select l.x->>0 from jsonb_array_elements(r.v->3) with ordinality l(x, o) order by l.o),
  array(select (l.x->>1)::float8 from jsonb_array_elements(r.v->3) with ordinality l(x, o) order by l.o))::app.ride_position order by r.o)
  from jsonb_array_elements(%(rows)s) with ordinality r(v, o))""")


# ---- both answers, by part ------------------------------------------------------------------
def database(conn, version, samples, kept=None):
    """{part: answer} and the kept lines of every sample. Without `kept` the database places them."""
    rows = samples if kept is None else [
        [s["t_offset_s"], s["loc_source"], s.get("speed_mps"), k] for s, k in zip(samples, kept)]
    out = conn.execute(PROJECTED if kept is None else GIVEN, {"v": version, "rows": json.dumps(rows)}).fetchone()[0]
    parts = {"pair": tuple(out["pair"]) if out["pair"][0] else None, "chain start": out["chain"][0], "chain end": out["chain"][1]}
    for end in (False, True):
        near = {sid: (d, through, frozenset(names)) for at_end, sid, d, through, names in out["near"] if at_end == end}
        parts["near " + ("end" if end else "start")] = near
    return parts, [list(zip(lines or [], ms or [])) for lines, ms in out["kept"]]


def model(track: RideTrack, ends: EndLimits):
    """The model's answer by the same parts; the pair alone when rule A0 refuses the ride. A
    station has every set of failing conditions that is as small as the smallest: two pairs of
    positions can fail equally many, and the model and the database look at them in another order.
    E beside A1 is left out: app.station_near has underground targets only, and A1 refuses."""
    if re_ends.rule_a0(track):
        return {"pair": None}
    runs = {end: re_ends.run_at(track, end) for end in (False, True)}
    chains = {end: not (runs[end] and re_ends._chain_to_a_group(track, runs[end])) for end in runs}
    stations = {st.id: st for st in track.g.stations}
    out = {"chain start": chains[False], "chain end": chains[True]}
    for end, run in runs.items():
        out["near " + ("end" if end else "start")] = {
            sid: (d, re_ends.passes_through(track, sid), _names(track, ends, run, stations[sid]))
            for sid, d in re_ends.stations_within(track, ends, len(track) - 1 if end else 0).items()}
    out["pair"] = re_ends.stations_pair(track, ends) if all(chains.values()) else None
    return out


def _names(track, ends, run, station):
    if not run:
        return {frozenset()}
    found = set(re_ends.run_failures(track, ends, run, station)) & {"A1", "span", "E"}
    if "A1" in found:  # a station above ground: the model asks rule E of it as well
        found.discard("E")
    paths = [frozenset(re_ends._path_failures(track, ends, run, station, start, (on["line"], float(on["m"]))))
             for start in track.kept[run.f] for on in station.on]
    least = min(len(p) for p in paths)
    return {frozenset(found | p) for p in paths if len(p) == least}


def differences(have, want, near_m):
    """The parts in which the database's answer is not the model's."""
    out = {}
    for part, answer in want.items():
        if not part.startswith("near"):
            if have[part] != answer:
                out[part] = (have[part], answer)
            continue
        for sid in have[part].keys() | answer.keys():
            a, b = have[part].get(sid), answer.get(sid)
            if a is None or b is None or abs(a[0] - b[0]) > near_m or a[1] != b[1] or a[2] not in b[2]:
                out[part, sid] = (a, b)
    return out


def quicken(g: Bundle):
    """Saves time only: the nearest place on a line, looking at runs of 32 segments that can hold
    it, with the model's formula and its rule for ties; the paths and points kept once found."""
    for line in g.lines:
        v, runs = line.verts, []
        for k in range(0, len(v) - 1, 32):
            part = v[k:k + 33]
            box = min(p[1] for p in part), max(p[1] for p in part), min(p[0] for p in part), max(p[0] for p in part)
            runs.append((k, min(k + 32, len(v) - 1), dataclasses.replace(line, bbox=box)))
        line.distance = functools.partial(_distance, v, runs)
    merged = g.same_place(Limits.load(load_config()).same_place)
    for b in {id(g): g, id(merged): merged}.values():
        b.step, b.latlon = functools.lru_cache(200000)(b.step), functools.lru_cache(200000)(b.latlon)


def _distance(v, runs, lat, lon):
    best = None
    for bound, first, last in sorted((part.lower_bound(lat, lon), first, last) for first, last, part in runs):
        if best and bound > best[0] + 1e-6:
            break
        for k in range(first, last):
            d, t = project_on_segment(lat, lon, v[k][1], v[k][0], v[k + 1][1], v[k + 1][0])
            if best is None or (d, k) < best[:2]:
                best = (d, k, v[k][2] + t * (v[k + 1][2] - v[k][2]))
    return best[0], best[2]


# ---- one geometry version ---------------------------------------------------------------------
class Side:
    """The model on one track, with its limits and with the limits a step to either side."""

    def __init__(self, g: Bundle, cfg, step_m):
        limits, ends = Limits.load(cfg), EndLimits.load(cfg)
        self.g, self.limits, self.ends = g, limits, ends
        self.moved = [(dataclasses.replace(limits, position_tol_m=limits.position_tol_m + a * step_m), ends) for a in (1, -1)]

    def answers(self, samples, kept=None):
        """(track, the model's answer, [the answers with moved limits])"""
        track = RideTrack.place(self.g, samples, self.limits) if kept is None else RideTrack(self.g, samples, kept, self.limits)
        near = []
        for limits, ends in self.moved:
            near.append(model(RideTrack(self.g, samples, track.kept, limits), ends))
        return track, model(track, self.ends), near


def _flips(want, moved, near_m=1e9):
    return any(differences_of_models(want, m, near_m) for m in moved)


def differences_of_models(a, b, near_m):
    for part, answer in a.items():
        if not part.startswith("near"):
            if b[part] != answer:
                return True
        elif answer.keys() != b[part].keys() or any(answer[s][1:] != b[part][s][1:] for s in answer):
            return True
    return False


def _moves(a, b):
    """The names of the rules whose answer is another one in the two answers of the model."""
    names = set()
    for part in a.keys() & b.keys() - {"pair"}:
        if part.startswith("chain"):
            names |= {"B"} if a[part] != b[part] else set()
            continue
        names |= {"H far"} if a[part].keys() != b[part].keys() else set()
        for sid in a[part].keys() & b[part].keys():
            (_, through, x), (_, through2, y) = a[part][sid], b[part][sid]
            names |= {"H through"} if through != through2 else set()
            names |= min(x, key=sorted) ^ min(y, key=sorted) if not x & y else set()
    return names


def _rounding(have, want, moved, diff, near_m):
    """True when every differing part is the answer of the model with moved limits."""
    return all(any(part not in differences(have, m, near_m) for m in moved) for part in diff)


def _pairs_too_close(track, ends):
    """Two passing pairs of stations with sums within 4e: the two tracks can order them differently."""
    a, b = (re_ends.end_stations(track, ends, end) for end in (False, True))
    sums = sorted(d1 + d2 for s, d1 in a.items() for t, d2 in b.items() if s != t)
    return len(sums) > 1 and sums[1] - sums[0] <= 4 * track.limits.position_tol_m


class Worker:
    def __init__(self, version):
        self.version, self.conn, cfg = version, connect(), load_config()
        phone, full = Bundle.load(bundle_path(version)), full_track(version)
        for line in full.lines:  # the server's own tunnel ranges, whole metres
            line.tunnels = [list(r) for r in self.conn.execute(
                "select km_start * 1000, km_end * 1000 from app.tunnels where geom_version = %s and line_id = %s order by 1",
                (version, line.id))]
        quicken(phone)
        quicken(full)
        self.rules, self.full, self.phone = Side(full, cfg, EXACT_M), Side(full, cfg, STEP_M["full track"]), Side(phone, cfg, STEP_M["phone bundle"])
        self.edge = Side(full, cfg, EDGE_M).moved
        self.count, self.bad = collections.Counter(), []

    def close(self):
        self.conn.close()
        return self.count, self.bad

    def fail(self, name, label, what, samples):
        self.count[name, "UNEXPLAINED"] += 1
        self.bad.append((f"{name}: {label}: {what}"[:700], samples))

    def compare(self, kind, label, samples, kept=None, honest=None):
        """honest: the pair of stations of a ride that the filter made; it must pass."""
        n = self.count
        n["rides", kind] += 1
        n["samples", "all"] += len(samples)
        have, placed = database(self.conn, self.version, samples, kept)
        if honest and have["pair"] != honest:
            self.fail("honest", label, (have, honest), samples)
        # the rules on the same positions
        track, want, moved = self.rules.answers(samples, kept or placed)
        self._tally(kind, track, want)
        if kept is not None:
            for name in _moves(*(model(RideTrack(track.g, samples, track.kept, l), e) for l, e in self.edge)):
                n["beside a limit", name] += 1
        self._judge("rules", kind, label, samples, have, want, moved)
        if kept is not None:
            return
        # the whole way from the samples
        track, want, moved = self.full.answers(samples)
        other = [i for i, (a, b) in enumerate(zip(track.kept, placed)) if {p[0] for p in a} != {p[0] for p in b}
                 or max(abs(dict(a)[line] - m) for line, m in b) > STEP_M["full track"]]
        self._judge("full track", kind, label, samples, have, want, moved, other)
        track, want, moved = self.phone.answers(samples)
        other = [i for i, (a, b) in enumerate(zip(track.kept, placed)) if {p[0] for p in a} != {p[0] for p in b}
                 or max(abs(dict(a)[line] - m) for line, m in b) > STEP_M["phone bundle"]]
        pairs = not re_ends.rule_a0(track) and _pairs_too_close(track, self.phone.ends)
        only = lambda answer: {"pair": answer["pair"]}
        self._judge("phone bundle", kind, label, samples, have, only(want), [only(m) for m in moved], other, pairs)

    def _judge(self, name, kind, label, samples, have, want, moved, other=(), pairs=False):
        n, near_m = self.count, NEAR_M.get(name, 0)
        n[name, "compared"] += 1
        flips = _flips(want, moved)
        n[name, "close to a limit", kind] += flips
        n[name, "other lines kept", kind] += bool(other)
        n[name, "two pairs within 4e", kind] += pairs
        diff = differences(have, want, near_m)
        if not diff:
            n[name, "equal"] += 1
        elif name != "rules" and other:
            n[name, "differs: other lines kept"] += 1
        elif _rounding(have, want, moved, diff, near_m):
            n[name, "differs: within the step of a limit"] += 1
        elif pairs and set(diff) == {"pair"} and have["pair"] and want["pair"]:
            n[name, "differs: two pairs within 4e"] += 1
        else:
            self.fail(name, label, diff, samples)

    def _tally(self, kind, track, want):
        """Which rules refuse the ride: a rule that never does would show here."""
        n, runs = self.count, track.source.count(EXTRA) > 0
        n["with a run", kind] += runs
        n["passes", kind] += want["pair"] is not None
        n["two positions", kind] += any(len(k) > 1 for k in track.kept)
        if "chain end" not in want:
            n["refuses", "A0"] += 1
            return
        names = set() if want["chain start"] and want["chain end"] else {"B"}
        for part in ("near start", "near end"):
            sets = [min(sets, key=sorted) | ({"H through"} if through else set()) for _, through, sets in want[part].values()]
            names |= min(sets, key=lambda s: (len(s), sorted(s))) if sets else {"H far"}
        if not names and want["pair"] is None:
            names = {"H pair"}
        for name in names:
            n["refuses", name] += 1
        if len(names) == 1:
            n["alone", *names] += 1


# ---- the rides, in parts for several processes --------------------------------------------------
def _part(args):
    version, seed, part, of, count = args
    w, phone = Worker(version), Bundle.load(bundle_path(version))
    maker = Maker(phone, random.Random(f"{seed} {version} {part}"))
    given_of = lambda rows: [{"t_offset_s": t, "loc_source": source, **({} if speed is None else {"speed_mps": speed})}
                             for t, _, speed, source in rows]
    for k, rows in enumerate(maker.ties()[part::of]):
        w.compare("equal distances, positions given", f"{version} part {part} tie {k}", given_of(rows), [[r[1]] for r in rows])
    for k in range(part, count, of):
        rows = maker.small()
        w.compare("small, positions given", f"{version} part {part} small ride {k}", given_of(rows), [[r[1]] for r in rows])
    for k in range(part, count, of):
        rows = maker.built()
        given = given_of(rows)
        w.compare("built, positions given", f"{version} part {part} ride {k}", given, maker.kept(rows))
        if k % 2 == 0:
            w.compare("built", f"{version} part {part} ride {k} placed", maker.samples(rows))
    stored = stored_rides("2026-12-20.3")  # the fixtures hold rides on this version only
    for k in range(part, len(stored), of):
        name, samples, pair, has_run = stored[k]
        if version != "2026-12-20.3" and not has_run and k // of % 5:
            continue  # rule H alone, and nearly the same stations
        w.compare("stored", f"{version} {name}", samples, honest=pair if version == "2026-12-20.3" else None)
        for j in range(4 if has_run else 1):
            w.compare("stored, changed", f"{version} {name} change {j}", maker.changed(samples))
    for k in range(part, count // 5, of):
        for samples, pair in maker.filtered():
            w.compare("filtered", f"{version} part {part} recording {k}", samples, honest=pair)
            w.compare("filtered, changed", f"{version} part {part} recording {k} changed", maker.changed(samples))
    return version, *w.close()


def run_ends(db, seed: int, count: int, dump=None) -> int:
    versions = [r[0] for r in db.conn.execute("select geom_version from app.geom_versions order by 1")]
    fails = versions != sorted(p.parent.name for p in GEOMETRY.glob("*/phone_bundle.json"))
    for v in versions:  # the order that breaks ties between station pairs
        ids = [s.id for s in Bundle.load(bundle_path(v)).stations]
        fails += ids != sorted(ids, key=str.encode)
        print(f"ends {v}: {len(ids)} stations, {'in the order of their ids' if ids == sorted(ids, key=str.encode) else 'FAIL, not in the order of their ids'}")
    total, bad = collections.Counter(), []
    with multiprocessing.get_context("spawn").Pool(WORKERS) as pool:
        for version, n, b in pool.imap_unordered(_part, [(v, seed, p, WORKERS, count) for v in versions for p in range(WORKERS)]):
            total, bad = total + n, bad + b
    rides = {k[1]: v for k, v in total.items() if k[0] == "rides"}
    print(f"ends: seed {seed}, {sum(rides.values())} rides of {total['samples', 'all']} samples on {len(versions)} versions")
    for kind, v in sorted(rides.items()):
        print(f"  {kind}: {v}, {total['with a run', kind]} with a run, {total['passes', kind]} pass, "
              f"{total['two positions', kind]} with a sample of two positions or more")
    for what in ("refuses", "alone", "beside a limit"):
        print(f"  {what}:", ", ".join(f"{k[1]} {v}" for k, v in sorted(total.items()) if k[0] == what))
    for name in ("rules", "full track", "phone bundle"):
        print(f"  {name}: {total[name, 'compared']} compared, " + ", ".join(
            f"{k[1]} {v}" for k, v in sorted(total.items(), key=str) if k[0] == name and len(k) == 2 and k[1] != "compared"))
        for why in ("close to a limit", "other lines kept", "two pairs within 4e"):
            print(f"    {why}: " + (", ".join(f"{k[2]} {v}" for k, v in sorted(total.items(), key=str) if k[:2] == (name, why)) or "none"))
    # the plan's ceiling, on the rides nobody placed at a limit
    honest = sum(v for k, v in rides.items() if k in ("stored", "filtered"))
    close = sum(total["phone bundle", "close to a limit", k] for k in ("stored", "filtered"))
    fails += close > CEILING * honest
    print(f"  honest rides close to a limit on the phone bundle: {close} of {honest}{', FAIL: above 2 percent' if close > CEILING * honest else ''}")
    fails += sum(v for k, v in total.items() if k[-1] == "UNEXPLAINED")
    print(f"ends: {len(bad)} unexplained")
    for text, _ in bad[:12]:
        print("  FAIL", text)
    if dump:
        dump.write_text(json.dumps(bad))
    return int(fails)
