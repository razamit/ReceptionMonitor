"""The rides of time_finish.py, 3,600 samples each, one sample a second (every two seconds in the
rides at a zone edge, where a step of one second is never slow for certain): geometry 2026-12-20.3.

A row is (where, speed or None, source). `where` is (line, metres), or (line, metres, other line) for
the point halfway to the other line, which keeps both when the two tracks are close enough.

- honest: Nahariya to Netanya on coast at 30 m/s, a stand of 60 s in eight stations, four minutes
  of interpolated samples, a radio that changes cell and drops out now and then.
- line_change: the plan's hostile ride, another line (coast, sharon) at every sample, all gps. Every
  other speed is missing, so rule C has 1,800 short rows of steps without a speed.
- two_lines: every sample keeps two lines (a1, modiin), all gps, no speeds, a short extrapolated run
  at both ends. So rule B walks the whole ride from both ends, and C and G once more each.
- gap: one gap of interpolated samples at the junction of coast and sharon, both lines kept, each at
  its place for every pair of kept positions but the last sample. So rule F tries all four pairs to
  the end.
- run: one trailing run of extrapolated samples. F and every sample of it keep two lines that do not
  serve the last station, which has a track point on three lines. The start is near two stations.
- edge: at rest 1 m inside the edge of Caesarea's zone, all gps. So rule D has one part, each of whose
  steps is a stand step that is slow for certain by itself.
- edge_parts: the same edge, and after each fix at rest a moving group of three fixes. So there are
  about 860 parts, each has two such steps and is a track stop, and the finish processes the ride.

The hostile rides, but for `gap` and `run`, have the most dropouts that the summary cap lets through."""

from __future__ import annotations

from psycopg.types.json import Jsonb

GEOM = "2026-12-20.3"
SAMPLES = 3600
GPS, INTER, EXTRA = "gps", "interpolated", "extrapolated"

PLACE = """
select jsonb_agg(jsonb_build_array(round(extensions.st_y(w.p)::numeric, 5), round(extensions.st_x(w.p)::numeric, 5)) order by r.o)
from jsonb_array_elements(%s) with ordinality r(v, o)
cross join lateral (select extensions.st_force2d(app.track_point(%s, r.v->>0, (r.v->>1)::float8)) as p) a
cross join lateral (
  select case when r.v->>2 is null then a.p else (
    select extensions.st_lineinterpolatepoint(extensions.st_makeline(a.p, extensions.st_closestpoint(extensions.st_force2d(t.geom), a.p)), 0.5)
    from app.track t where t.geom_version = %s and t.line_id = r.v->>2) end as p) b
cross join lateral (select extensions.st_transform(extensions.st_setsrid(b.p, 2039), 4326) as p) w
"""


def honest():
    stands = [8960, 20369, 21416, 25815, 32747, 50138, 70688, 81678]
    moving = SAMPLES - 60 * len(stands)
    step = (95010 - 700) / (moving - 1)
    rows, m, left = [], 700.0, list(stands)
    for _ in range(moving):
        rows.append((("coast", m), 30.0, GPS))
        m += step
        if left and m >= left[0]:
            rows += [(("coast", m), 0.0, GPS)] * 60
            left.pop(0)
    for start in (900, 1500, 2300, 3000):  # moving at an even speed there
        for i in range(start, start + 60):
            assert rows[i][1] == 30.0, i
            rows[i] = (rows[i][0], None, INTER)
    return rows


def line_change():
    rows = [(("coast", 102300), 30, GPS), (("coast", 102340), 30, GPS)]
    for i in range(SAMPLES - 4):
        line, m = ("coast", 111400) if i % 2 else ("sharon", 886)
        rows.append(((line, m + 30 * (i // 2 % 2)), 30 if i % 4 < 2 else None, GPS))
    return rows + [(("coast", 113100), 30, GPS), (("coast", 113140), 30, GPS)]


def two_lines():
    run_in = [(("a1", 53500 - 40 * k), None, EXTRA) for k in range(3)] + [(("a1", 53380), None, GPS)]
    run_out = [(("a1", 11600), None, GPS)] + [(("a1", 11560 - 40 * k), None, EXTRA) for k in range(3)]
    middle = [(("a1", 24405 + 40 * (i % 2), "modiin"), None, GPS) for i in range(SAMPLES - 8)]
    return run_in + middle + run_out


def gap():
    before = [(("coast", 102300 + 40 * k), 30, GPS) for k in range(3)]
    after = [(("coast", 113060 + 40 * k), 30, GPS) for k in range(3)]
    here = ("coast", 112284, "sharon")
    middle = [(here, 30, GPS)] + [(here, None, INTER)] * (SAMPLES - 9) + [(("coast", 112100), None, INTER), (here, 30, GPS)]
    return before + middle + after


def run():
    before = [(("coast", 20900), 30, GPS)]
    there = [("east", 39050 + 40 * k, "sharon") for k in range(4)]
    chain = [(there[k], 30, GPS) for k in range(3)]
    extra = [(there[i % 4], None, EXTRA) for i in range(SAMPLES - 5)]
    return before + chain + extra + [(("coast", 119900), None, EXTRA)]


def around_edge(middle):
    """Binyamina to Hadera West at 30 m/s, `middle` at Caesarea."""
    before = [(("coast", 71300 + 60 * k), 30, GPS) for k in range(36)]
    after = [(("coast", 73600 + 60 * k), 30, GPS) for k in range(127)]
    room = SAMPLES - len(before) - len(after) - 1
    return before + [middle[k % len(middle)] for k in range(room)] + [(("coast", 73533), 30, GPS)] + after


def edge():
    return around_edge([(("coast", 73533), 0, GPS)])


def edge_parts():
    return around_edge([(("coast", m), v, GPS) for m, v in ((73533, 30), (73493, 30), (73533, 30), (73533, 0))])


RIDES = {f.__name__: f for f in (honest, line_change, two_lines, gap, run, edge, edge_parts)}
STEP_S = {"edge": 2, "edge_parts": 2}


def samples(conn, name):
    """The ride as a phone uploads it."""
    rows = RIDES[name]()
    assert len(rows) == SAMPLES, (name, len(rows))
    points = conn.execute(PLACE, (Jsonb([list(r[0]) + [None] * (3 - len(r[0])) for r in rows]), GEOM, GEOM)).fetchone()[0]
    out = []
    for t, ((_, speed, source), (lat, lon)) in enumerate(zip(rows, points)):
        s = {"t_offset_s": t * STEP_S.get(name, 1), "loc_source": source, "lat": lat, "lon": lon, "rat": "LTE", "data_state": "connected",
             "transport": "cellular", "in_service": t % 300 >= 10 if name == "honest" else t % 4 != 0,
             "cell_id": 1000 + t // 60, "rsrp": -90 - t % 20}
        if source == GPS:
            s["accuracy_m"] = 8
        if speed is not None:
            s["speed_mps"] = speed
        out.append(s)
    return out
