"""Question 4: a position between a line's end and the junction past it.

Four junction ends of the bundle lie past their line's end (coast 120612.0 on a line of
120611.9 m, ayalon 54222.0 / 54221.9, lod 9443.0 / 9442.8, rehovot 20312.0 / 20311.6). A
step over such a junction walks the line to the junction's m, so a tick that F8 places
along the step can get a position past the line's end. Up to 2026-12-20.2 the zones of
Tel Aviv University, Ashkelon and Lod ended at the junction's whole metre and held it; in
.3 they end at the line's length and it is in no station.

The trace: a train south on the coast line through Tel Aviv University without a stop.
Fix A in the zone, one tick without a fix 5 s later, then no tick for 35 s (the phone slept)
and fix B on ayalon. The tick without a fix is placed 1/8 of the step past A. With
`near` it lands 0.05 m past the end of the coast line; with `control` 3 m before it.

  <python> q4_gap.py
"""
from __future__ import annotations

import rc
from privacy_ref import ends
from privacy_ref.legs import station_at
from privacy_ref.synth import Ticks

END = 120611.9
SEEN = {}
_clip = ends.clip


def clip(leg, placed, bundle, p, hits):
    SEEN["placed"] = dict(placed)
    return _clip(leg, placed, bundle, p, hits)


import privacy_ref.model as model  # noqa: E402
model.clip = clip


def trace(raw, d1, m_b):
    """d1: metres from A to where the tick without a fix should land."""
    tk = Ticks(raw)
    m_a = END + 0.05 - d1 if d1 else None
    m = m_a - 20 * 125.0
    for _ in range(20):
        tk.on("coast", m, 3.0, speed=25.0)
        m += 125.0
    a = tk.on("coast", m_a, 3.0, speed=25.0)
    gap = tk.none()
    b = tk.on("ayalon", m_b, 3.0, speed=20.0, gap_ms=35000)
    tk.ride("ayalon", m_b + 125.0, 12000.0, 25.0, 3.0)
    return tk, a, gap, b


for geom in ("2026-12-20.2", "2026-12-20.3"):
    raw, _ = rc.load(geom)
    merged = raw.same_place(rc.P["f6_same_place"])
    for name, shift in (("near", 0.0), ("control", -3.05)):
        # 8 * d1 = (END + 0.1 - m_a) + m_b with m_a = END + 0.05 - d1 + shift  ->  d1 = (0.05 + m_b - shift) / 7
        m_b = 700.0
        d1 = (0.05 + m_b) / 7
        tk, a, gap, b = trace(raw, d1 - shift, m_b)
        rec = tk.recording(geom)
        res = rc.filter_recording(rec, raw, rc.PARAMS)
        pos = SEEN["placed"][gap]
        ride = res["rides"][0] if res["rides"] else None
        first = ride["samples"][0] if ride else None
        print(f"{geom} {name:8s}: the tick without a fix is placed at {pos[0][0]} {pos[0][1]:.3f} ({pos[1]}), "
              f"station {station_at(merged, pos[0])}; rides {rc.pairs(res)}, samples {ride and ride['sample_count']}, "
              f"first sample tick {first and first['tick']} ({'the tick without a fix' if first and first['tick'] == gap else 'fix B' if first and first['tick'] == b else 'other'}) "
              f"{first and first['loc_source']} at {first and (first['lat'], first['lon'])}")
        if first and first["tick"] == gap:
            d, line, m = raw.nearest(first["lat"], first["lon"])
            print(f"      its published point lies {d:.2f} m from the track at {line} {m:.2f}, station there "
                  f"{station_at(merged, (line, m))}; the platform of Tel Aviv University is at coast 120508")
