"""Mode `near` of run_privacy_fixtures.py: the geometry relations and functions of the server
re-check (migration 20261223300000) against the reference model, for every geometry version
(docs/plans/2026-12-23-server-recheck.md, section 5).

- relations: the track nodes, zones and station points equal those of the phone bundle; the
  tunnel ranges too, but for the server's whole metres; app.station_near equals the filter's
  own near_stations on the merged stations.
- path scan: from every 100 m of every line and in both headings, where F7 would run to an
  underground station, the server's shortest path is the path F7 takes, within the limits of
  rule A2 and through no other zone (rule A3).
- line scan: every phone line, a point each 5 m at 5 decimals, each metre where another line
  runs beside it. app.track_candidates keeps the phone's own line, at a chainage within
  position_tol_m.
- random points, half of them where lines run beside each other: app.track_candidates against recheck_track.kept_lines, once on the server's
  own full resolution track, where the answers must agree, and once on the phone bundle, where
  a line may be missing on one side only when it lies close to the limit.
- random pairs: app.track_step and app.track_path against the model's Bundle.step.
"""

from __future__ import annotations

import collections
import json
import math
import random

from rpcdb import REPO  # first: puts tools/ingest_ref on sys.path

from ingest_ref.paths import bundle_path  # noqa: E402  (puts tools/privacy_ref on sys.path)
from ingest_ref.recheck_track import kept_lines  # noqa: E402
from privacy_ref.ends import _in_reach, _touches_other_zone, near_stations  # noqa: E402
from privacy_ref.geo import Bundle, pieces_tunnel_length, point_distance  # noqa: E402

GEOMETRY = REPO / "schema" / "geometry"
PARAMS = json.loads((REPO / "schema" / "params.json").read_text())
FILTER, CHECKS = PARAMS["filter"], PARAMS["server_checks"]
TOL_M, LINE_TOL_M = CHECKS["position_tol_m"], CHECKS["line_tol_m"]
SAME_M = 0.2  # one track, two formulas: a segment is straight in degrees here, in EPSG:2039 there
TUNNEL_END_M = 0.5  # the server files have tunnel ranges in kilometres with 3 decimals
SIMPLIFIED_M = 3.0  # the phone bundle lies this close to the full resolution track
SCAN_M, HEADINGS_M = 5, 100
BESIDE_M = 12.0  # another line this close: the scan takes every metre


def full_track(version: str) -> Bundle:
    """The bundle's structure with the server's full resolution lines."""
    b = json.loads(bundle_path(version).read_text())
    features = json.loads((GEOMETRY / version / "lines.geojson").read_text())["features"]
    track = {f["properties"]["line_id"]: [[lon, lat, m] for (lon, lat), m in
                                          zip(f["geometry"]["coordinates"], f["properties"]["chainage_m"])]
             for f in features}
    return Bundle.from_json(dict(b, lines=[dict(l, v=track[l["id"]]) for l in b["lines"]]))


class Report:
    def __init__(self, version):
        self.version, self.fails = version, 0

    def line(self, name, bad, text):
        self.fails += bool(bad)
        print(f"near {self.version} {name}: {'FAIL, ' if bad else ''}{text}")
        for b in list(bad)[:5]:
            print(f"  {b}")


# ---- the database's answers, many at a time -------------------------------------------
def db_candidates(db, version, points) -> list:
    """Per (lat, lon): [(line, m, d)] in the function's own order."""
    out = [[] for _ in points]
    for i, line, m, d in db.conn.execute(
            "select p.o, c.line_id, c.m, c.d from unnest(%s::float8[], %s::float8[]) with ordinality p(lat, lon, o), "
            "lateral app.track_candidates(%s, p.lat, p.lon) with ordinality c(line_id, m, d, n) order by p.o, c.n",
            ([p[0] for p in points], [p[1] for p in points], version)):
        out[i - 1].append((line, m, d))
    return out


def db_paths(db, version, pairs) -> list:
    """Per pair of positions: (length or None, [(line, from m, to m)], open metres)."""
    args = [[a[0] for a, _ in pairs], [a[1] for a, _ in pairs], [b[0] for _, b in pairs], [b[1] for _, b in pairs]]
    unnest = "unnest(%s::text[], %s::float8[], %s::text[], %s::float8[]) with ordinality p(la, ma, lb, mb, o)"
    out = [[r[0], [], 0.0] for r in db.conn.execute(
        f"select app.track_step(%s, p.la, p.ma, p.lb, p.mb) from {unnest} order by p.o", [version, *args])]
    for i, line, m1, m2, open_m in db.conn.execute(
            f"select p.o, s.line_id, s.m_from, s.m_to, s.open_m from {unnest}, "
            "lateral app.track_path(%s, p.la, p.ma, p.lb, p.mb) s order by p.o, s.ord", [*args, version]):
        out[i - 1][1].append((line, m1, m2))
        out[i - 1][2] += open_m
    return out


# ---- relations --------------------------------------------------------------------------
def check_relations(db, rep, g):
    v, rows = rep.version, lambda sql: db.conn.execute(sql, (rep.version,)).fetchall()
    nodes = {(line, round(m, 3)) for line, m in rows("select line_id, m from app.track_nodes where geom_version = %s")}
    want = {(line, round(m, 3)) for line, ms in g.nodes.items() for m in ms}
    rep.line("nodes", nodes ^ want, f"{len(nodes)} nodes, those of the phone bundle")

    ons = {(s, line): (m, lo, hi) for s, line, m, lo, hi in rows(
        "select station_id, line_id, km * 1000, zone_km_start * 1000, zone_km_end * 1000 "
        "from app.station_lines where geom_version = %s")}
    want = {(s.id, on["line"]): (on["m"], *on["zone_m"]) for s in g.stations for on in s.on}
    bad = ons.keys() ^ want.keys() or [k for k in ons if max(abs(a - b) for a, b in zip(ons[k], want[k])) > 1e-6]
    rep.line("zones", bad, f"{len(ons)} station points and zones, those of the phone bundle")

    tunnels = rows("select line_id, km_start * 1000, km_end * 1000 from app.tunnels where geom_version = %s")
    tunnels, want = sorted(tunnels), sorted((l.id, *t) for l in g.lines for t in l.tunnels)
    off = [max(abs(a[1] - b[1]), abs(a[2] - b[2])) if a[0] == b[0] else math.inf for a, b in zip(tunnels, want)]
    bad = [t for t, o in zip(tunnels, off) if o > TUNNEL_END_M + 1e-6]
    if len(tunnels) != len(want):
        bad.append(f"the phone has {len(want)}")
    rep.line("tunnels", bad,
             f"{len(tunnels)} ranges, ends at most {max(off):.2f} m from the phone's")

    merged = g.same_place(FILTER["f6_same_place"])
    alias = {sid: group[0] for group in FILTER["f6_same_place"] for sid in group}
    near = {(alias.get(a, a), alias.get(b, b)) for a, b in rows(
        "select station_id, target_id from app.station_near where geom_version = %s")}
    want = {(s, t.id) for t in merged.stations if t.underground for s in near_stations(merged, t, FILTER)}
    rep.line("station_near", near ^ want, f"{sorted(near)}, those of the filter's near_stations")


# ---- paths ------------------------------------------------------------------------------
def path_differences(g, pairs, answers):
    """(bad, largest difference in metres, largest difference of the open length, number of
    ties) of the database's answers against the model's shortest paths. A tie: the last 4 m of
    ayalon and the first of negev-west join the same two points, so there are two shortest
    paths, and the database may take the other one."""
    bad, worst, worst_open, ties = [], 0.0, 0.0, 0
    for (a, b), (length, pieces, open_m) in zip(pairs, answers):
        want_len, want, _ = g.step(a, b)
        if length is not None and [p[0] for p in pieces] != [p[0] for p in want] \
                and _joins(g, a, b, pieces) and abs(sum(abs(p[2] - p[1]) for p in pieces) - want_len) < 1e-6:
            ties, want = ties + 1, pieces
        if length is None or [p[0] for p in pieces] != [p[0] for p in want]:
            bad.append((a, b, length, pieces, want_len, want))
            continue
        off = max([abs(length - want_len), *(abs(x - y) for p, q in zip(pieces, want) for x, y in zip(p[1:], q[1:]))])
        ends = sum(min(m1, m2) - 1 <= m <= max(m1, m2) + 1
                   for line, m1, m2 in want for t in g.by_id[line].tunnels for m in t)
        off_open = abs(open_m - (want_len - pieces_tunnel_length(g, want)))
        worst, worst_open = max(worst, off), max(worst_open, off_open)
        if off > 1e-6 or off_open > ends * TUNNEL_END_M + 1e-6:
            bad.append((a, b, length, pieces, open_m, want_len, want))
    return bad, worst, worst_open, ties


def _joins(g, a, b, pieces) -> bool:
    """The pieces lead from a to b, each starting where the one before it ends."""
    ends = [a, *(at for line, m1, m2 in pieces for at in ((line, m1), (line, m2))), b]
    return all(g.step(x, y)[0] < 1e-6 for x, y in zip(ends[::2], ends[1::2]))


def f7_choice(g, pos, heading):
    """(length, station, its position) that F7 picks for F at pos moving this way, before its
    rules on time (privacy_ref ends.f7)."""
    targets = {(on["line"], float(on["m"])): s for s in g.stations if s.underground for on in s.on}
    found = [(length, targets[t].index, targets[t], t)
             for t, (length, pieces) in g.shortest(pos, list(targets), heading, FILTER["f7_max_track_m"]).items()
             if _in_reach(g, length, pieces, FILTER) and not _touches_other_zone(g, pos, pieces, targets[t])]
    return min(found, key=lambda f: f[:2]) if found else None


def check_path_scan(db, rep, g):
    g = g.same_place(FILTER["f6_same_place"])
    pairs, picks = [], []
    for line in g.lines:
        for k in range(int(line.length_m // HEADINGS_M) + 1):
            for heading in (1, -1):
                pick = f7_choice(g, (line.id, k * HEADINGS_M), heading)
                if pick:
                    pairs.append(((line.id, k * HEADINGS_M), pick[3]))
                    picks.append(pick)
    answers = db_paths(db, rep.version, pairs)
    bad, _, worst_open, _ = path_differences(g, pairs, answers)
    for (start, _), pick, (length, pieces, open_m) in zip(pairs, picks, answers):
        crossed = [s.id for s in g.stations if s.id != pick[2].id for on in s.on
                   for line, m1, m2 in [(*start, start[1]), *pieces] if line == on["line"]
                   and max(min(m1, m2), on["zone_m"][0] + TOL_M) <= min(max(m1, m2), on["zone_m"][1] - TOL_M)]
        if abs(length - pick[0]) > 1e-6 or crossed or length > FILTER["f7_max_track_m"] + 2 * TOL_M \
                or open_m > FILTER["f7_max_open_m"] + 2 * TOL_M:
            bad.append((start, pick[2].id, length, pick[0], open_m, crossed))
    if not pairs:
        bad.append("no position of F at all")
    most = max((a[2] for a in answers), default=0.0)
    rep.line("path scan", bad,
             f"{len(pairs)} positions of F with a run, the server's path is F7's in each; open length at most "
             f"{most:.1f} m, {worst_open:.2f} m from the phone's")


def check_random_pairs(db, rep, g, rnd, count):
    marks = [(line, float(m)) for line, ms in g.nodes.items() for m in ms]
    marks += [(on["line"], float(m)) for s in g.stations for on in s.on for m in (on["m"], *on["zone_m"])]
    def position():
        if rnd.random() < 0.2:
            return rnd.choice(marks)
        line = rnd.choice(g.lines)
        return line.id, rnd.uniform(0, line.length_m)
    pairs = [(position(), position()) for _ in range(count)]
    bad, worst, worst_open, ties = path_differences(g, pairs, db_paths(db, rep.version, pairs))
    rep.line("random pairs", bad, f"{len(pairs)} ({sum(a[0] != b[0] for a, b in pairs)} over a junction), length and "
             f"stretches at most {worst:.1e} m apart, open length {worst_open:.2f} m, {ties} with two shortest paths")


# ---- points -----------------------------------------------------------------------------
def check_line_scan(db, rep, g) -> list:
    """Returns the scanned positions with another line beside them."""
    places = lambda ps: [tuple(round(x, 5) for x in g.latlon(p)) for p in ps]
    points = [(line.id, float(m)) for line in g.lines for m in range(0, int(line.length_m) + 1, SCAN_M)]
    at = places(points)
    beside = [points[r[0] - 1] for r in db.conn.execute(
        "select p.o from unnest(%s::float8[], %s::float8[]) with ordinality p(lat, lon, o) where 1 < (select count(*) "
        "from app.track t where t.geom_version = %s and extensions.st_dwithin(t.geom, app.point_2039(p.lat, p.lon), %s)) "
        "order by p.o", ([p[0] for p in at], [p[1] for p in at], rep.version, BESIDE_M))]
    more = [(line, m + k) for line, m in beside for k in range(1, SCAN_M) if m + k <= g.by_id[line].length_m]
    lost, worst, several, farthest = [], 0.0, 0, 0.0
    for (line, m), kept in zip(points + more, db_candidates(db, rep.version, at + places(more))):
        own = [(abs(there - m), d) for name, there, d in kept if name == line]
        several += len(kept) > 1
        if not own or own[0][0] > TOL_M:
            lost.append((line, m, kept))
            continue
        worst, farthest = max(worst, own[0][0]), max(farthest, own[0][1])
    rep.line("line scan", lost, f"{len(points) + len(more)} points, no own line lost; chainage at most {worst:.2f} m off, "
             f"own line at most {farthest:.2f} m away, {several} points with more than one line")
    return beside + more


def random_points(g, beside, rnd, count):
    """Points up to 9 m from the track, 5 decimals, every second one where lines run together."""
    out = []
    while len(out) < count:
        line = rnd.choice(g.lines)
        at = (line.id, rnd.uniform(0, line.length_m)) if len(out) % 2 or not beside else rnd.choice(beside)
        (lat, lon), r, angle = g.latlon(at), rnd.uniform(0, 9), rnd.uniform(0, 2 * math.pi)
        out.append((round(lat + r * math.sin(angle) / 110900, 5), round(lon + r * math.cos(angle) / 94500, 5)))
    return out


def check_random_points(db, rep, g, full, beside, rnd, count):
    points = random_points(full, beside, rnd, count)
    answers = db_candidates(db, rep.version, points)
    for name, model, m_tol, limit_tol in (("full track", full, SAME_M, SAME_M), ("phone bundle", g, None, 2 * SIMPLIFIED_M)):
        bad, close, worst, far = [], 0, collections.Counter(), 0
        for (lat, lon), got in zip(points, answers):
            want = {line: (m, model.by_id[line].distance(lat, lon)[0])
                    for line, m in kept_lines(model, lat, lon, LINE_TOL_M)}
            have = {line: (m, d) for line, m, d in got}
            nearest = min(d for _, d in want.values())
            for line in want.keys() ^ have.keys():
                over = abs(model.by_id[line].distance(lat, lon)[0] - nearest - LINE_TOL_M)
                worst["limit"] = max(worst["limit"], over)
                close += 1
                if over > limit_tol:
                    bad.append((lat, lon, line, got, want))
            for line in want.keys() & have.keys():
                dm, dd = (abs(x - y) for x, y in zip(want[line], have[line]))
                worst["d"] = max(worst["d"], dd)
                if m_tol is not None and dd <= m_tol < dm and _same_spot(model, line, (lat, lon), want[line][1], have[line][0]):
                    far += 1  # two places of the line at the same distance
                    continue
                worst["m"] = max(worst["m"], dm)
                if m_tol is not None and max(dm, dd) > m_tol:
                    bad.append((lat, lon, line, have[line], want[line]))
            order = [d for _, _, d in got]
            if not got or order != sorted(order):
                bad.append((lat, lon, got))
        several = sum(len(a) > 1 for a in answers)
        rep.line(f"random points, {name}", bad,
                 f"{len(points)} ({several} with more than one line), {close} lines kept on one side only, at most "
                 f"{worst['limit']:.3f} m from the limit; chainage at most {worst['m']:.3f} m apart, distance "
                 f"{worst['d']:.3f} m, {far} with two equally near places")


def _same_spot(g, line, point, d, m):
    """The line at chainage m is as near to the point as the nearest place the model found."""
    return abs(point_distance(point, g.latlon((line, m))) - d) <= SAME_M


def run_near(db, seed: int, count: int) -> int:
    here = sorted(p.parent.name for p in GEOMETRY.glob("*/phone_bundle.json"))
    there = [r[0] for r in db.conn.execute("select geom_version from app.geom_versions order by 1")]
    fails = here != there
    print(f"near: versions {', '.join(there)}{'' if not fails else f', FAIL: the repo has {here}'}; seed {seed}")
    for version in there:
        rep, g, full = Report(version), Bundle.load(bundle_path(version)), full_track(version)
        rnd = random.Random(f"{seed} {version}")
        check_relations(db, rep, g)
        check_path_scan(db, rep, g)
        check_random_pairs(db, rep, g, rnd, count)
        check_random_points(db, rep, g, full, check_line_scan(db, rep, g), rnd, count)
        fails += rep.fails
    return fails
