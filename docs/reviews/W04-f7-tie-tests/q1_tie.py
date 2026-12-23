"""Question 1, F5 rule 1: turns drawn at random on the coast line, the old rule against the new.

A vehicle drives out, turns, drives back to a place where it stays (label "stay"), and drives on
in the same direction. Drawn at random:
  - the turn: past the line's end at Nahariya with 1 to 3 fast fixes there (a tie from 2), the
    last fast fix delivered 1 to 3 times more (a tie), at the exact end of a station zone, or
    no tie at all;
  - what follows the turn: slow fixes at the place or a little farther, fixes without a speed,
    one off fix, fixes F1 rejects, ticks without a fix, a fast fix at the same place after a
    slow one;
  - a zigzag of one or two more turns before the way back, each with its own tie or none;
  - the way back: with a speed, without a speed, without a fix;
  - the stay: 300 to 1,800 s in the zone of a station (60 m from the track) or 900 to 1,800 s on
    open track (10 m from it), speed 0 or missing;
  - sometimes a second turn after the way on, which brings the vehicle back past the stay.

Counted per trace, for the old rule 1 (the earliest wins) and the new one: the seconds of the
stay that are published, and whether the new rule publishes a tick that the old one did not.

  ... q1_tie.py [first seed] [count]
"""
import random
import sys

import kit
from gen.edge_turn_tie import Drive

COAST = "coast"
B = kit.bundle()
ZONES = sorted((on["zone_m"][0], on["zone_m"][1], st.id) for st in B.stations for on in st.on
               if on["line"] == COAST and on["m"] < 40000)


def in_zone(m, margin=0.0):
    return next((sid for lo, hi, sid in ZONES if lo - margin <= m <= hi + margin), None)


def tie_fixes(tk, rng, kind, d, m_turn, v):
    """The last fast fixes of the way out. Returns a word for the table."""
    if kind == "line_end":
        n = rng.choice([1, 2, 2, 3])
        for i in range(n):
            tk.on(COAST, -rng.uniform(20.0, 95.0), rng.uniform(-20.0, 30.0), speed=v, label="turn")
        return f"past the end x{n}"
    if kind == "repeat":
        n = rng.choice([1, 1, 2, 3])
        tk.on(COAST, m_turn, 30.0, speed=v, label="turn")
        for _ in range(n):
            tk.same_again(rng.choice([v, v, 8.0, 30.0]))
            tk.labels[-1] = "turn"
        return f"repeated x{n}"
    if kind == "zone_end":
        tk.on(COAST, m_turn, 30.0, speed=v, label="turn")
        n = rng.choice([0, 1, 2])
        for _ in range(n):
            tk.same_again(v)
            tk.labels[-1] = "turn"
        return f"zone end x{n}"
    tk.on(COAST, m_turn, 30.0, speed=v, label="turn")
    return "no tie"


def junk(tk, rng, d, m_turn):
    words = []
    for _ in range(rng.choice([0, 0, 1, 2, 3, 4])):
        what = rng.choice(["slow", "slow_far", "nospeed", "off", "rejected", "none", "fast_same"])
        m = max(m_turn, -90.0)
        if what == "slow":
            tk.on(COAST, m, 30.0, speed=rng.choice([0.0, 3.0, 7.9]), label="turn")
        elif what == "slow_far":
            tk.on(COAST, m + d * rng.uniform(5.0, 60.0), 30.0, speed=3.0, label="turn")
        elif what == "nospeed":
            tk.on(COAST, m, 30.0, speed=-1, label="turn")
        elif what == "off":
            if "off" in words:
                continue
            tk.on(COAST, max(m, 50.0), 400.0, speed=5.0, label="turn")
        elif what == "rejected":
            tk.on(COAST, m, 30.0, speed=10.0, acc=80.0, label="turn")
        elif what == "none":
            tk.none(rng.choice([1, 2, 4]), label="turn")
        else:
            tk.on(COAST, m, 30.0, speed=12.0, label="turn")
        words.append(what)
    return words


def build(seed):
    rng = random.Random(seed)
    kind = rng.choice(["line_end", "line_end", "repeat", "repeat", "zone_end", "none"])
    tk = Drive(B)
    if kind == "line_end":
        d, m_turn = -1, 0.0
    else:
        d = rng.choice([-1, 1])
        if kind == "zone_end":
            lo, hi, _ = rng.choice([z for z in ZONES if 8000 < z[0] < 30000])
            m_turn = rng.choice([lo, hi]) + rng.choice([0.0, 0.0, -0.5, 0.5])
        else:
            m_turn = rng.uniform(9000.0, 30000.0)
    m0 = m_turn - d * rng.uniform(2500.0, 6000.0)
    v1 = rng.uniform(9.0, 25.0)
    tk.stand(COAST, m0, 30, 30.0)
    tk.go(COAST, m0, m_turn - d * v1 * 5 * rng.uniform(0.3, 1.0), v1, 30.0)
    words = [tie_fixes(tk, rng, kind, d, m_turn, v1)] + junk(tk, rng, d, m_turn)
    here = max(m_turn, 0.0)
    for _ in range(rng.choice([0, 0, 0, 1, 2])):  # a zigzag: back a little, out again, a tie again
        vz = rng.uniform(9.0, 20.0)
        back_m = here - d * rng.uniform(150.0, 900.0)
        tk.go(COAST, here, back_m, vz, -30.0, rng.choice(["speed", "speed", "no_speed"]))
        tk.go(COAST, back_m, here - d * vz * 5, vz, 30.0)
        words.append("zigzag: " + tie_fixes(tk, rng, kind if kind != "zone_end" else "repeat", d, m_turn, vz))
        words += junk(tk, rng, d, m_turn)
    back = rng.choice(["speed", "no_speed", "no_speed", "dark", "dark"])
    v2 = rng.uniform(12.0, 24.0)
    # the stay: in a zone other than the turn's, or on open track
    turn_zone = in_zone(here)
    lo_m, hi_m = (here + 700.0, min(here + 9000.0, 26000.0)) if d < 0 else (max(here - 9000.0, 1500.0), here - 700.0)
    zone_stays = [z for z in ZONES if lo_m < (z[0] + z[1]) / 2 < hi_m and z[2] != turn_zone]
    if zone_stays and rng.random() < 0.7:
        lo, hi, _ = rng.choice(zone_stays)
        m_stay, lateral, seconds = rng.uniform(lo + 20.0, hi - 20.0), -60.0, rng.choice([300, 600, 1800])
        words.append(f"stay in a zone {seconds}s")
    else:
        m_stay = rng.uniform(lo_m, hi_m)
        for _ in range(200):
            if not in_zone(m_stay, 300.0):
                break
            m_stay = rng.uniform(lo_m, hi_m)
        lateral, seconds = -10.0, rng.choice([900, 1800])
        words.append(f"stay on open track {seconds}s")
    tk.go(COAST, here, m_stay + d * 40.0, v2, -30.0, back)
    if rng.random() < 0.3:
        tk.none(rng.choice([2, 4, 8]))
    stay_speed = rng.choice([0.0, 0.0, -1])
    tk.dwell(COAST, m_stay, seconds // 5, lateral, speed=stay_speed, label="stay")
    v3 = rng.uniform(15.0, 25.0)
    m_end = m_stay - d * rng.uniform(8000.0, 12000.0)
    m_end = min(max(m_end, 700.0), 38800.0)
    tk.go(COAST, m_stay, m_end, v3, -30.0)
    if rng.random() < 0.3:  # a second turn, back past the stay
        words.append("second turn: " + tie_fixes(tk, rng, "repeat" if rng.random() < 0.7 else "none", -d, m_end, v3))
        words += junk(tk, rng, -d, m_end)
        m_last = min(max(m_stay + d * rng.uniform(1500.0, 4000.0), 700.0), 38800.0)
        tk.go(COAST, m_end, m_last, v3, 30.0, rng.choice(["speed", "no_speed"]))
        m_end = m_last
    tk.stand(COAST, m_end, 60, -30.0)
    return tk, kind, back, words


def stay_s(res, labels):
    return 5 * sum(labels[s["tick"]] == "stay" for r in res["rides"] for s in r["samples"])


def main(first, count):
    leaks, more, differ, with_ride, after_stay = [], [], 0, 0, 0
    kinds = {}
    for seed in range(first, first + count):
        tk, kind, back, words = build(seed)
        rec = tk.recording(kit.GEOM)
        with kit.patched(split=kit.OLD_SPLIT):
            old = kit.run(rec)
        new = kit.run(rec)
        assert old["status"] == new["status"] == "ok", seed
        so, sn = stay_s(old, tk.labels), stay_s(new, tk.labels)
        po, pn = kit.published(old), kit.published(new)
        k = kinds.setdefault(kind, {"n": 0, "differ": 0, "old_stay": 0, "new_stay": 0, "old_s": 0, "new_s": 0, "new_more": 0})
        k["n"] += 1
        k["differ"] += old != new
        k["old_stay"] += so > 0
        k["new_stay"] += sn > 0
        k["old_s"] += so
        k["new_s"] += sn
        extra = sorted(set(pn) - set(po))
        k["new_more"] += bool(extra)
        differ += old != new
        with_ride += bool(new["rides"])
        after_stay += any(tk.labels[x["tick"]] == "vehicle" and x["tick"] > tk.labels.index("stay")
                          for r in new["rides"] for x in r["samples"])
        if sn:
            leaks.append((seed, kind, back, so, sn, words, kit.pairs(new)))
        if extra:
            labels = sorted({tk.labels[t] + ":" + pn[t][0] for t in extra})
            more.append((seed, kind, back, len(extra), labels, kit.pairs(old), kit.pairs(new), words))
    print(f"{count} traces from seed {first}: {differ} differ between the old and the new rule; "
          f"{with_ride} have a ride under the new rule, {after_stay} a ride with samples after the stay")
    print("turn      | traces | differ | stay published: old, new (traces) | seconds old, new | new rule publishes a tick more")
    for kind, k in sorted(kinds.items()):
        print(f"{kind:9} | {k['n']:6d} | {k['differ']:6d} | {k['old_stay']:4d} {k['new_stay']:4d} | "
              f"{k['old_s']:7d} {k['new_s']:7d} | {k['new_more']}")
    print(f"\ntraces with stay seconds under the new rule: {len(leaks)}")
    for row in leaks[:12]:
        print("  ", row)
    print(f"\ntraces where the new rule publishes ticks the old did not: {len(more)}")
    for row in more[:25]:
        print("  ", row)


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 1, int(sys.argv[2]) if len(sys.argv) > 2 else 300)
