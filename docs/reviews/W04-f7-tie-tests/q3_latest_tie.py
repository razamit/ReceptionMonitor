"""Question 3, F5 rule 1: is "the latest fix wins every tie" the same function as the rule?

A port that changes its loop from `>` to `>=` takes the latest of all tied fixes, also one of
H's or a slow one after G's last fix, and not the earliest moved up to G's last fix. No stored
case fails on it (q3_port_mistakes.py latest_on_any_tie). Here: the random turns of q1_tie.py
and five built traces, the rule against that port.

  <python> q3_latest_tie.py [first seed] [count]
"""
import sys

import kit
import q1_tie
from gen.edge_turn_tie import AKKO, COAST, Drive, on_line

KEY = "key=lambda k: (run.P[k] * g.direction, -k))"
LATEST = kit.split_legs_variant(lambda src: src.replace(KEY, "key=lambda k: (run.P[k] * g.direction, k))"))
B = kit.bundle()


def legs_of(res):
    return [(l["first_tick"], l["last_tick"], l["outcome"]) for l in res["legs"]]


def both(tk):
    rec = tk.recording(kit.GEOM)
    right = kit.run(rec)
    with kit.patched(split=LATEST):
        port = kit.run(rec)
    return right, port


def past_the_end(slow, fast, second_visit, v_out=14.0, start=12000.0, home_s=1800):
    """North past the end of the coast line, two fast fixes there. Then `slow` slow fixes and
    `fast` fast ones, all past the end. second_visit: first home to Akko's zone without a fix,
    a stay, and back past the end without a fix. Then south to HaMifratz."""
    akko = float(on_line(B, AKKO, COAST)["m"])
    tk = Drive(B)
    tk.stand(COAST, start, 30, 30.0)
    tk.go(COAST, start, 28.0, v_out, 30.0)
    tk.on(COAST, -42.0, 30.0, speed=v_out)
    tk.on(COAST, -95.0, 10.0, speed=v_out)
    if second_visit:
        tk.go(COAST, 0.0, akko - 40.0, 20.0, -30.0, "dark")
        tk.stand(COAST, akko, home_s, -60.0, "stay")
        tk.go(COAST, akko, 0.0, 20.0, -30.0, "dark")
    for i in range(slow):
        tk.on(COAST, -60.0 - i, -20.0, speed=3.0, label="stay" if not second_visit else "vehicle")
    for i in range(fast):
        tk.on(COAST, -50.0 - 10 * i, 5.0, speed=12.0)
    tk.go(COAST, 0.0, 25500.0, 20.0, -30.0)
    tk.stand(COAST, 25815.0, 60, -30.0)
    return tk


def main(first, count):
    n = {"differ": 0, "legs": 0, "rides": 0, "stay_port": 0, "stay_right": 0, "port_more": 0}
    shown = []
    for seed in range(first, first + count):
        tk = q1_tie.build(seed)[0]
        right, port = both(tk)
        if right == port:
            continue
        n["differ"] += 1
        n["legs"] += legs_of(right) != legs_of(port)
        n["rides"] += right["rides"] != port["rides"]
        n["stay_port"] += q1_tie.stay_s(port, tk.labels) > 0
        n["stay_right"] += q1_tie.stay_s(right, tk.labels) > 0
        n["port_more"] += bool(set(kit.published(port)) - set(kit.published(right)))
        if len(shown) < 4:
            shown.append((seed, legs_of(right), legs_of(port), kit.pairs(right), kit.pairs(port)))
    print(f"{count} random turns from seed {first}:", n)
    for row in shown:
        print("  ", row)
    for name, args in (("2 slow, 1 fast past the end", (2, 1, False)), ("2 slow, 2 fast past the end", (2, 2, False)),
                       ("60 slow (300 s), 2 fast past the end", (60, 2, False)),
                       ("home in Akko for 1,800 s, back past the end, 2 fast there", (0, 2, True)),
                       ("the same, out at 30 m/s from km 20", (0, 2, True, 30.0, 20000.0))):
        tk = past_the_end(*args)
        right, port = both(tk)
        print(f"{name}: same result {right == port}; stay published: rule {q1_tie.stay_s(right, tk.labels)} s, "
              f"port {q1_tie.stay_s(port, tk.labels)} s")
        print("   rule:", legs_of(right), kit.pairs(right))
        print("   port:", legs_of(port), kit.pairs(port))
        print("   a platform would", "pass" if kit.port_equal(port, right) else "fail", "this trace as a stored case")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 1, int(sys.argv[2]) if len(sys.argv) > 2 else 600)
