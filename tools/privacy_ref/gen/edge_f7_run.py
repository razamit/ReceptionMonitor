"""Long and short F7 runs on the real phone bundle (ticket 0036), and two rides past a zone
that geometry 2026-12-20.2 ended 0.3 m short.

Before ticket 0036 the F7 profile stood at F and then covered the run at up to 130 m/s; no
stored ride on the real bundle had a run long enough to show it. Here the phone has no fix from
a tunnel portal to Jerusalem Navon (16 to 17 km; 1.5 to 1.8 km of it are open, between the
tunnels), at 16, 19, 25 and 40 m/s, arriving and leaving; Stop on arrival and Start at
departure (the fit); and runs shorter than the braking distance."""

from __future__ import annotations

from .edge_recheck import Trace, expect
from .edge_real import AIRPORT, NAVON
from .edge_station_stay import Mover
from .edge_track_stop import A1, A1_AIRPORT, A1_NAVON, path_s
from .motion import Path

# F2 takes no fix more than 150 m inside a tunnel. The last fix is by the first portal of the
# tunnel at km 36.5 (17.4 km before Navon), or by the one of Tunnel 3 at km 38.0. A train at
# 40 m/s has only one fix in the short gap before km 36.5, so no moving group (F4) there.
KM_36, KM_38 = 36513.6 + 150.0, 38012.3 + 150.0
KIRYAT_ARYE, HERZLIYA = "petah-tikva-kiryat-arye", "herzliya"
SHARON = [("coast", 113577.0, 112278.0), ("sharon", 0.0, 13935.0), ("east", 39171.0, 42466.0),
          ("petah-tikva", 68.0, 7857.0)]
CASES = []


def add(rule, name, build):
    CASES.append({"id": name, "rule": rule, "build": build})


def navon(speed, leaving, tunnel_speed=None, platform=180, last=KM_36, phase=0):
    """Airport to Navon (or back) at one speed; `tunnel_speed` in the tunnels when the train
    is faster there. platform: seconds without a fix at Navon; last: where the fixes end."""
    def build(bundle, geom):
        way = Path(bundle, [(A1, A1_AIRPORT, A1_NAVON)])
        portal = last - A1_AIRPORT
        outside, inside = way.sub(0.0, portal), way.sub(portal, way.length)
        fast = tunnel_speed or speed
        tr = Trace(bundle)
        if leaving:
            tr.add(None, "platform", platform + phase)
            Mover(tr, inside.reversed(), cruise=fast, dark=((0.0, inside.length),)).run(v_end=speed)
            Mover(tr, outside.reversed(), cruise=speed).run(v0=speed)
            tr.at(A1, A1_AIRPORT, 6, "platform", 60)
        else:
            tr.at(A1, A1_AIRPORT, 6, "platform", 60 + phase)
            Mover(tr, outside, cruise=speed).run(v_end=speed)
            Mover(tr, inside, cruise=fast, dark=((0.0, inside.length),)).run(v0=speed)
            tr.add(None, "platform", platform)
        rec, labels = tr.recording(geom)
        return rec, labels, expect(labels, [(NAVON, AIRPORT) if leaving else (AIRPORT, NAVON)])
    return build


for _v in (16.0, 19.0, 25.0):
    add("F7", f"f7run-navon-arrive-{_v:.0f}mps", navon(_v, False))
    add("F7", f"f7run-navon-leave-{_v:.0f}mps", navon(_v, True))
add("F7", "f7run-navon-arrive-40mps", navon(40.0, False, last=KM_38))
add("F7", "f7run-navon-leave-40mps", navon(40.0, True, last=KM_38))
add("F7", "f7run-navon-arrive-stop-at-once", navon(25.0, False, 36.0, 0))
add("F7", "f7run-navon-leave-start-at-once", navon(25.0, True, 36.0, 0))


def airport_short(leaving, phase=0):
    """Herzliya to the airport (or back) at 40 m/s; no fix within 390 m of the platform, just
    outside the zone. The mean speed of the 12 fixes needs more than the run to brake, so the
    train stands at F for the first seconds of the profile."""
    def build(bundle, geom):
        way = Path(bundle, [("coast", 113577.0, 120612.0), ("ayalon", 13.0, 5760.0), (A1, 0.0, A1_AIRPORT)])
        end = way.length
        stop = path_s(way, "ayalon", 5760.0)
        tr = Trace(bundle)
        if leaving:
            tr.add(None, "platform", 180 + phase)
            Mover(tr, way.reversed(), cruise=40.0, accel=1.0, dark=((0.0, 390.0),)).run([("stop", end - stop, 40, 0.0)])
            tr.at(*way.pos(0.0), 6, "platform", 60)
        else:
            tr.at(*way.pos(0.0), 6, "platform", 60 + phase)
            Mover(tr, way, cruise=40.0, brake=1.0, dark=((end - 390.0, end),)).run([("stop", stop, 40, 0.0)])
            tr.add(None, "platform", 180)
        rec, labels = tr.recording(geom)
        return rec, labels, expect(labels, [(AIRPORT, HERZLIYA) if leaving else (HERZLIYA, AIRPORT)])
    return build


add("F7", "f7run-shorter-than-braking-arrive", airport_short(False))
add("F7", "f7run-shorter-than-braking-leave", airport_short(True, phase=1))


# ---- zone ends at a line end (geometry 2026-12-20.3, docs/reports/W02.md) ----------------------
def herzliya_kiryat_arye(cruise, phase):
    """Over Rosh HaAyin North, whose zone ends at the end of the east line, 42466.3 m. In 2026-12-20.2
    it ended at 42466.0: a fix clamped to the line's end lay outside, and the ride was cut in
    two there. The mistake: `zone_m`, `m` or `length_m` rounded to a whole metre. The way back
    is no such case, it comes out the same on both versions."""
    def build(bundle, geom):
        way = Path(bundle, SHARON)
        stops = [("stop", d, 40, 0.0) for d, _ in way.stops if 50 < d < way.length - 50]
        tr = Trace(bundle)
        tr.at(*way.pos(0.0), 6, "platform", 60 + phase)
        Mover(tr, way, cruise=cruise).run(stops)
        tr.at(*way.pos(way.length), 6, "platform", 60)
        rec, labels = tr.recording(geom)
        return rec, labels, expect(labels, [(HERZLIYA, KIRYAT_ARYE)])
    return build


add("F6", "zone-end-herzliya-kiryat-arye-28mps", herzliya_kiryat_arye(28.0, 1))
add("F6", "zone-end-herzliya-kiryat-arye-33mps", herzliya_kiryat_arye(33.0, 3))
