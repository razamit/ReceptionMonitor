"""F6 together with F7 on the real phone bundle: the station F7 names is one the leg has fixes in, and
no extension tick lies in it (the phone missed the ticks before the stop or after the start).

Found by the review of the Android port (docs/reviews/W11-leg-port-review.md, finding S1-1). Until then the
model put the cut beside the outermost extension tick, so the leg's own ticks inside the zone of the
ride's end station were published: 39 samples in `stand-at-the-stop`, 32 of them the rider on the platform.
In `far-before-the-zone` Sn moves inward after F7 named it: a filter that never does that passed every
stored case before it (ticket 0046).

Line a1, from HaHagana (its km 0) to the airport (zone 10,554 to 11,413 m), at 25 m/s with a fix
every 5 s. A mirror is the same recording backwards in time. Two cases are seeds of
gen/airport_passes.py: rides that the old rule dropped. In 600061 F7 names the airport at both ends and S1 moves
inward, in 600206 it names S1 and the leg's last tick there is from a later pass."""

from __future__ import annotations

from privacy_ref.synth import Ticks

from . import airport_passes

A1, SPEED = "a1", 25.0
HAHAGANA, AIRPORT, PAATEI_MODIIN = "tel-aviv-hahagana", "ben-gurion-airport", "paatei-modiin"
HERZLIYA = "herzliya"
STAND_M = 10942.0  # the platform


class Way(Ticks):
    """Ticks at 25 m/s, with ticks missed before the stop."""

    def go(self, m_from, m_to, gap_ms=None, line=A1):
        d = SPEED * 5 if m_to > m_from else -SPEED * 5
        for k in range(int((m_to - m_from) / d) + 1):
            self.on(line, m_from + k * d, speed=SPEED, gap_ms=gap_ms if k == 0 else None)

    def missed_stop(self):
        self.none()
        self.none(gap_ms=125_000)

    def backwards(self):
        end = self.ticks[-1]["t_ms"]
        out = []
        for t in reversed(self.ticks):
            back = {"t_ms": end - t["t_ms"]}
            if "fix" in t:
                back["fix"] = dict(t["fix"], fix_t_ms=end - t["t_ms"])
            out.append(back)
        self.ticks = out


def fix_back_out(tk):
    """Two fixes in the airport zone, the last fix back at 10,400 m, then one tick and a gap."""
    tk.go(100.0, 10725.0)
    tk.on(A1, 10400.0, speed=SPEED)
    tk.missed_stop()


def stand_at_the_stop(tk):
    """160 s on the platform with a fix every 5 s; a later train's fixes join the leg over 600 s without
    a tick, and end 154 m before the zone."""
    tk.go(100.0, 10850.0)
    tk.dwell(A1, STAND_M, 32)
    tk.go(11000.0, 14000.0)
    tk.go(3000.0, 10400.0, gap_ms=605_000)
    tk.missed_stop()


def through_and_back(tk):
    """Through the airport to Tel Aviv, 10 min without a tick, towards the airport again: F7 names the
    station the leg came from, so there is no ride. Without F7 there would be one."""
    tk.go(16000.0, 100.0)
    tk.go(13500.0, 11600.0, gap_ms=600_000)
    tk.missed_stop()


def far_before_the_zone(tk):
    """From Herzliya, no tick for 15 s from 352 m before the airport zone, two fixes in it and the last one
    back out. The tick before the zone is over 300 m from it, so Sn moves inward to HaHagana."""
    tk.go(113600.0, 120600.0, line="coast")
    tk.go(113.0, 5738.0, line="ayalon")
    tk.go(77.0, 10202.0)
    tk.go(10577.0, 10702.0, gap_ms=15_000)
    tk.on(A1, 10400.0, speed=SPEED)
    tk.missed_stop()


def _case(name, ride, mirror, build_ticks):
    def build(bundle, geom):
        tk = Way(bundle)
        build_ticks(tk)
        if mirror:
            tk.backwards()
        return tk.recording(geom), None, lambda res: outline(res) == ride
    return {"id": f"stationclip-{name}", "rule": "F6", "build": build}


def outline(res):
    """(from, to, first tick, last tick) of every ride and the outcome of every leg."""
    return ([(r["from_station"], r["to_station"], r["samples"][0]["tick"], r["samples"][-1]["tick"])
             for r in res["rides"]], [leg["outcome"] for leg in res["legs"]])


def _seed(name, seed, ride):
    def build(bundle, geom):
        made, _ = airport_passes.build(bundle, seed, "family")
        return airport_passes.recording(made, geom), [t["label"] for t in made.truth], lambda res: outline(res) == ride
    return {"id": f"stationclip-{name}", "rule": "F6", "build": build}


NONE = ([], ["one_station"])
CASES = [
    _case("fix-back-out-arrive", ([(HAHAGANA, AIRPORT, 4, 83)], ["kept"]), False, fix_back_out),
    _case("fix-back-out-leave", ([(AIRPORT, HAHAGANA, 5, 84)], ["kept"]), True, fix_back_out),
    _case("stand-at-the-stop-arrive", ([(HAHAGANA, AIRPORT, 4, 83)], ["kept"]), False, stand_at_the_stop),
    _case("stand-at-the-stop-leave", ([(AIRPORT, HAHAGANA, 122, 201)], ["kept"]), True, stand_at_the_stop),
    _case("through-and-back-arrive", NONE, False, through_and_back),
    _case("through-and-back-leave", NONE, True, through_and_back),
    _seed("seed-600061-f7-at-both-ends", 600061, ([(HAHAGANA, AIRPORT, 255, 465)], ["kept"])),
    _seed("seed-600206-f7-at-the-start", 600206, ([(AIRPORT, PAATEI_MODIIN, 102, 216)], ["kept"])),
    _case("far-before-the-zone-arrive", ([(HERZLIYA, HAHAGANA, 5, 99)], ["kept"]), False, far_before_the_zone),
]
