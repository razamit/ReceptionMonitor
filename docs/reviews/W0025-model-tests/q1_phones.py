"""Q1, family 1: the stored recordings as other phones would have made them. The filter is a
pure function of the recording, so each changed recording is a new honest input.

usage: q1_phones.py <kind> <first case> <count>
kinds: late (ticks late by 0 to 9 s, some 16 to 70 s), bunched (pairs of ticks 1.0 to 1.9 s
apart), coarse (accuracy 20 to 50 m and that much position noise), nospeed (speeds missing:
all after a point, every other one, in rows), slowfield (speed field low by a factor), mix."""
import copy
import math
import random
import sys

from kit import Tally, judge, seed_cases


def retime(ticks, rng, kind):
    """New tick times; the fix keeps its age. Positions stay where the phone was, so only
    the timing of the phone changes, as a slow or sleepy tick loop would."""
    out, shift = [], 0
    for k, t in enumerate(ticks):
        t = copy.deepcopy(t)
        if kind == "late":
            r = rng.random()
            shift += int(rng.uniform(0, 4000)) if r < 0.3 else int(rng.uniform(11000, 65000)) if r < 0.32 else 0
            shift = max(0, shift - (int(rng.uniform(0, 3000)) if rng.random() < 0.3 else 0))
        new = t["t_ms"] + shift
        if kind == "bunched" and k % 2 and rng.random() < 0.6:
            new = out[-1]["t_ms"] + int(rng.uniform(1000, 1900))
        if out and new <= out[-1]["t_ms"]:
            new = out[-1]["t_ms"] + 1000
        if "fix" in t:
            t["fix"]["fix_t_ms"] += new - t["t_ms"]
        t["t_ms"] = new
        out.append(t)
    return out


def coarse(ticks, rng):
    for t in ticks:
        fx = t.get("fix")
        if fx and rng.random() < 0.7:
            acc = rng.uniform(20, 50)
            r, a = abs(rng.gauss(0, acc / 2)), rng.uniform(0, 2 * math.pi)
            fx["lat"] += r * math.sin(a) / 111320
            fx["lon"] += r * math.cos(a) / (111320 * math.cos(math.radians(fx["lat"])))
            fx["acc_m"] = round(acc, 1)


def nospeed(ticks, rng):
    mode = rng.choice(["tail", "head", "alternate", "rows", "minus"])
    cut = rng.randrange(len(ticks))
    row = 0
    for k, t in enumerate(ticks):
        fx = t.get("fix")
        if not fx:
            continue
        if row == 0 and mode == "rows" and rng.random() < 0.08:
            row = rng.randint(2, 12)
        drop = (mode == "tail" and k >= cut or mode == "head" and k < cut or mode == "alternate" and k % 2
                or mode == "rows" and row > 0 or mode == "minus" and rng.random() < 0.5)
        row = max(0, row - 1)
        if drop:
            if mode == "minus":
                fx["speed_mps"] = -1
            else:
                fx.pop("speed_mps", None)


def slowfield(ticks, rng):
    """A speed field that reads low (a phone that smooths it): the positions are the train's."""
    factor = rng.uniform(0.3, 0.95)
    for t in ticks:
        fx = t.get("fix")
        if fx and fx.get("speed_mps", -1) >= 0 and rng.random() < 0.7:
            fx["speed_mps"] = round(fx["speed_mps"] * factor, 2)


def change(rec, rng, kind):
    rec = copy.deepcopy(rec)
    kinds = [kind] if kind != "mix" else rng.sample(["late", "bunched", "coarse", "nospeed", "slowfield"], 3)
    for k in kinds:
        if k in ("late", "bunched"):
            rec["ticks"] = retime(rec["ticks"], rng, k)
        else:
            {"coarse": coarse, "nospeed": nospeed, "slowfield": slowfield}[k](rec["ticks"], rng)
    return rec


kind, first, count = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
tally = Tally(f"{kind} {first}+{count}")
for n, (name, case) in enumerate(seed_cases()):
    if n < first or not case["expected"]["rides"] and n % 4:
        continue
    if n >= first + count:
        break
    rng = random.Random(f"{kind}{name}")
    for ride, check, pair, names in judge(change(case["recording"], rng, kind)):
        tally.add(name, ride, check, pair, names)
tally.report()
