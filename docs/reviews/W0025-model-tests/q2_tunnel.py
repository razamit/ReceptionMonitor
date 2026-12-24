"""Q2: gps samples deep inside a tunnel. A phone gets no fix there, and the right filter takes a
fix more than f2_tunnel_portal_m inside a tunnel as no fix (F2), so no honest ride has such a
gps sample. Here the phone has a fix all the way to Jerusalem Navon, as a vehicle on the road
above the tunnels would, or a phone that reckons on without a signal. The filter without the
tunnel rule (mutant 3) publishes them. Does the finish refuse the ride?

usage: q2_tunnel.py [seeds]
       q2_tunnel.py honest"""
import random
import sys

from kit import G, GEOM, PARAMS, finish, wire  # first: sets the path

import q2_faulty as q  # noqa: E402
from gen.scenarios import World  # noqa: E402
from gen.timeline import Timeline  # noqa: E402
from privacy_ref import model  # noqa: E402

DEEP_M = PARAMS["filter"]["f2_tunnel_portal_m"]


def deep(ride):
    """(gps samples more than f2_tunnel_portal_m inside a tunnel, the longest time of them in a row)."""
    n, best, start = 0, 0, None
    for s in ride["samples"]:
        if s["loc_source"] == "gps" and G.by_id[s["line"]].tunnel_interior(s["m"], DEEP_M):
            n, start = n + 1, s["t_offset_s"] if start is None else start
            best = max(best, s["t_offset_s"] - start)
        else:
            start = None
    return n, best


def main(seeds):
    world = World(G, GEOM)
    name, changed, code = q.MUTANTS[3]
    assert name == "F2 no tunnel rule" and not changed
    made = passed = soft = 0
    for seed in range(seeds):
        rng = random.Random(790000000 + seed)
        path, d_navon, portals = rng.choice(world.long_runs)
        ride = path.sub(rng.choice([d for d, _ in path.stops if d < min(portals) - 8000]), d_navon)
        tl = Timeline(G, rng)
        tl.dwell(*ride.pos(0.0), 8, 60, label="platform")
        stops = [(d, rng.randint(25, 60)) for d, _ in ride.stops if 50 < d < ride.length - 50]
        tl.train(ride, stops, rng.uniform(20, 40), rng.uniform(3, 8), 0.0, fix_in_tunnel_m=1e9)
        tl.nothing(120)
        ticks = tl.ticks({})
        for t in ticks:
            t.pop("label")
        rec = {"filter_version": 1, "geom_version": GEOM, "wall_ms_at_t0": 1767218400000, "ticks": ticks}
        right = model.filter_recording(rec, G, PARAMS)["rides"]
        for r in q.filtered(rec, PARAMS, code):
            n, seconds = deep(r)
            if not n:
                continue
            made += 1
            check, pair, rules = finish(wire(r["samples"]))
            held = not check and q.c4(wire(r["samples"]))
            passed, soft = passed + (not check and not held), soft + held
            if made <= 3:
                print(f"  seed {seed}: {r['from_station']} to {r['to_station']}, {r['sample_count']} samples, {n} gps samples "
                      f"deep in a tunnel, {seconds} s of them in a row; finish {check} {rules} {'C4' if held else ''}; "
                      f"the right filter's rides have {sum(deep(x)[0] for x in right)} such samples")
    print(f"{seeds} recordings: {made} rides with gps samples more than {DEEP_M} m inside a tunnel, {passed} pass the "
          f"finish and C4, {soft} held back by C4")


def honest():
    """The right filter's rides of the stored fixtures and of the families of q2_faulty.py: how many
    gps samples lie more than f2_tunnel_portal_m inside a tunnel on the line the filter put them on."""
    from q2_edge import cases
    world, rides, found = World(G, GEOM), 0, 0
    recs = [rec for _, rec in cases("")]
    recs += [q.trace(world, family, seed)[0] for family, _, base in q.FAMILIES for seed in range(base, base + 60)]
    for rec in recs:
        for r in model.filter_recording(rec, G, PARAMS)["rides"]:
            rides, found = rides + 1, found + deep(r)[0]
    print(f"{len(recs)} recordings, {rides} rides of the right filter, {found} gps samples more than {DEEP_M} m inside a tunnel")


if __name__ == "__main__":
    honest() if sys.argv[1:] == ["honest"] else main(int(sys.argv[1]) if len(sys.argv) > 1 else 20)
