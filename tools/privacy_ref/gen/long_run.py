"""Generator part for ticket 0036: a journey to or from Jerusalem Navon where the phone gets no
fix between a tunnel portal 15 to 19 km before the platform and the platform. The other parts give
a fix in every open gap between the tunnels, so their F7 runs are under 1.8 km."""

from __future__ import annotations

NAVON = "jerusalem-navon"
RUN_M = (15000.0, 19000.0)  # from the portal to the platform: F7 reaches 20 km
FIX_IN_TUNNEL_M = 145.0  # a phone keeps a fix a little into a tunnel; F2 takes 150 m
# Before the portal at km 36.5 the track is open for 170 m only. A faster train has too few fixes
# there for a moving group (F4), so it gets the portal at km 38.0.
FAST_MPS = 30.0


def long_run_ways(world):
    """(path, distance of Navon along it, distances of the portals), for lines to Navon."""
    out = []
    for path in world.lines:
        line = path.pieces[0][0]
        for d, sid in path.stops:
            portals = [lo for lo, _ in world.bundle.by_id[line].tunnels if RUN_M[0] <= d - lo <= RUN_M[1]]
            if sid == NAVON and portals:
                out.append((path, d, portals))
    return out


def long_run(w, tl, rng, parts):
    """Build the timeline; returns (faults, journey stations)."""
    from .scenarios import draw_faults, zone_stations

    path, d_navon, portals = rng.choice(w.long_runs)
    speed = rng.uniform(15, 44)  # what the fixes show, F7's v
    tunnel_speed = min(44.0, max(15.0, speed * rng.uniform(0.8, 1.5)))
    portal = rng.choice(portals if speed <= FAST_MPS else portals[-1:])
    leaving = rng.random() < 0.5
    at_once = rng.random() < 0.3  # Stop on arrival, or Start at departure: often a fit
    platform = 0 if at_once else rng.randint(5, 400)
    street = not at_once and rng.random() < 0.5
    parts += [f"long_run:{'leave' if leaving else 'arrive'}", f"platform:{platform}s"]
    sigma, bias, side = rng.uniform(3, 10), rng.uniform(-15, 15), rng.choice([-1, 1])

    ride = path.sub(rng.choice([d for d, _ in path.stops if d < portal - 8000]), d_navon)
    dark = portal + FIX_IN_TUNNEL_M - (d_navon - ride.length)  # on the way to Navon, no fix from here
    if leaving:
        ride = ride.reversed()
        dark = ride.length - dark

    def is_dark(s):
        return s <= dark if leaving else s >= dark

    def limit(s):
        return tunnel_speed if is_dark(s) else speed

    def below():
        tl.nothing(platform, label="platform")

    def above():
        if street:
            parts.append("street_at_navon")
            tl.dwell(*path.pos(d_navon), side * rng.uniform(200, 800), rng.randint(60, 400), wobble=10)

    far_end = ride.pos(ride.length if leaving else 0.0)
    if leaving:
        above()
        below()
    else:
        tl.dwell(*far_end, side * 8, rng.randint(30, 200), label="platform")
    stops = [(d, rng.randint(25, 90)) for d, _ in ride.stops if 50 < d < ride.length - 50]
    tl.train(ride, stops, limit, sigma, bias, fix_in_tunnel_m=FIX_IN_TUNNEL_M, dark=is_dark)
    if leaving:
        tl.dwell(*far_end, side * 8, rng.randint(30, 200), label="platform")
    else:
        below()
        above()
    return draw_faults(rng, parts), zone_stations(w.bundle, ride)
