"""Killing traces for the mutants that pass every stored fixture (W04 round 3 review, part 2,
docs/reviews/W04-round3-mutants.md, "M2b").

  python kill_traces.py list
  python kill_traces.py build OUT.json         # recordings and the unchanged model's results
  python kill_traces.py replay ROOT OUT.json   # run the model of tree ROOT, compare as a port is compared
  python kill_traces.py prove [ID ...]         # build, then each mutant in a throwaway clone

Run from the repo root with the model's venv python. Each case is a recording on the real
phone bundle, built with the reviewer's trace kit (rt.py). `kills` names the mutants of
mutant_list.py whose result must differ from the unchanged model's by the platform rules
(schema/fixtures/privacy/README.md, "Passing a case"); `equal` names mutants whose result
must not differ on this trace (the spot checks of the survivors called equal in effect).
`prove` applies every named mutant in a clone under R3B_WORK (default /tmp/r3b, delete it
when done) and exits 1 when a mutant is not killed or an equal one differs.

For the fix round: `build` writes each case as {"recording", "expected"} in the model's own
dict form; a case becomes a fixture by adding its builder to the generator (gen/edge_*.py).
The expected results are those of the model at 1089d3f. K-R04 is the trace of part 1's
blocker, so its expected result changes with that fix.
"""
from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
CASES = []


def case(cid, kills=(), equal=(), what=""):
    def deco(fn):
        CASES.append({"id": cid, "kills": list(kills), "equal": list(equal), "what": what, "build": fn})
        return fn
    return deco


# ---- F5 rule 2 (station stop) --------------------------------------------------------------
HOF, BIN, CAES, HAD, NET, SAPIR, BEIT_Y, HERZ = 38821.0, 70688.0, 73967.0, 81678.0, 95438.0, 99935.0, 101892.0, 113577.0
AIR, NAVON = 10942.0, 53899.0


@case("K-R02-two-stations", kills=["R02"], equal=["R04", "R05", "R06"],
      what="Binyamina to Herzliya; no fix for 190 s from inside the Netanya zone to inside the "
           "Netanya Sapir zone. One ride. R02 splits it in two and loses Netanya to Sapir.")
def k_r02():
    from rt import Path, Trace, kinematics
    tr = Trace()
    p = Path([("coast", BIN, HERZ)])
    tr.stay("coast", BIN, 6, 60, "platform0")
    stops = [(p.s_of("coast", m), 40) for m in (CAES, HAD, NET, BEIT_Y)]
    slow = [(p.s_of("coast", NET), p.s_of("coast", SAPIR) + 400, 18.0)]
    tr.run(p, kinematics(p.length, 36.0, stops=stops, limits=slow), 4, "train",
           dark=((p.s_of("coast", 95850.0), p.s_of("coast", 99400.0)),))
    tr.stay("coast", HERZ, 6, 60, "platform9")
    return tr.recording()[0]


@case("K-R04-last-fix-outside-zone", kills=["R04"], equal=["R02", "R05", "R06"],
      what="Part 1's blocker: train to Binyamina, 240 s on the platform, the next train on with no "
           "fix until 100 m past the zone. The model gives one ride with the stay in it; R04 "
           "splits (the safer result). The expected result changes with the blocker's fix.")
def k_r04():
    import a2_station_stay
    return a2_station_stay.journey(240, depart="dark", arg=100.0)[0]


def _airport_stop(dark1, fix_s, dark2):
    """HaHagana to the airport (underground, a through station), the train stands there
    without a fix except `fix_s` seconds of a slow fix, then on to Paatei Modiin."""
    from rt import Path, Trace, kinematics
    tr = Trace()
    p1 = Path([("a1", 10.0, AIR)])
    tr.stay("a1", 10.0, 5, 60, "platform0")
    tr.run(p1, kinematics(p1.length, 33.0), 3, "train", dark=((p1.length - 80.0, p1.length),))
    tr.dark(dark1, "train")
    if fix_s:
        tr.stay("a1", AIR, 3, fix_s, "train")
    tr.dark(dark2, "train")
    p2 = Path([("a1", AIR, 24391.0), ("modiin", 0.0, 2098.0)])
    tr.run(p2, kinematics(p2.length, 33.0), 3, "train", dark=((0.0, 70.0),))
    tr.stay("modiin", 2098.0, 5, 60, "platform9")
    return tr.recording()[0]


@case("K-R04-airport-no-fix", kills=["R04"], equal=["R05", "R06"],
      what="A stop of 200 s at the airport with no fix at all. Two rides either way; the model "
           "splits by rule 2, so F7 notes both legs. R04 does not split and has no F7 note. "
           "Only `legs` differs, no ride and no sample.")
def k_r04_airport():
    return _airport_stop(200, 0, 0)


@case("K-R05-airport-tie", kills=["R05", "R06"], equal=["R04"],
      what="The same stop with one slow fix on the later of the two ticks nearest the mean. The "
           "model splits before that fix. R05 and R06 split at it: the F7 note moves from the "
           "arrival to the departure. Only `legs` differs.")
def k_r05_airport():
    return _airport_stop(90, 5, 90)


@case("K-R06-airport-late-fix", kills=["R06"], equal=["R04", "R05"],
      what="The same stop with one slow fix 20 s before the train leaves. R06 splits at the fix, "
           "not at the tick nearest the mean. Only `legs` differs.")
def k_r06_airport():
    return _airport_stop(185, 5, 20)


# ---- F5 rule 1 (reversal without a fix at the turn) -------------------------------------------
@case("K-R08-navon-no-speed", kills=["R08"], equal=["R09", "R07"],
      what="Airport to Navon and back; on the way in the last fixes before the tunnel carry no "
           "speed (iOS). The model publishes both rides. R08 (split at G's last fix) puts those "
           "fixes into the way back, F7 fails at both ends and both rides are lost.")
def k_r08():
    from rt import Path, Trace, kinematics
    tr = Trace(phase=0)
    p1 = Path([("a1", AIR, NAVON)])
    tr.stay("a1", AIR, 4, 60, "platform0")
    tr.run(p1, kinematics(p1.length, 40.0), 3, "train", no_speed=((p1.s_of("a1", 51700.0), p1.length),))
    tr.dark(300, "navon")
    p2 = p1.reversed()
    tr.run(p2, kinematics(p2.length, 40.0), 3, "train")
    tr.stay("a1", AIR, 4, 60, "platform9")
    return tr.recording()[0]


# ---- F5 step 3 (track stop) -----------------------------------------------------------------
def _coast(stops, no_speed):
    """Hof HaCarmel to Caesarea on the coast line; stops (m, dwell s), no_speed (from m, to m)."""
    from rt import Path, Trace, kinematics
    tr = Trace()
    p = Path([("coast", HOF, CAES)])
    tr.stay("coast", HOF, 6, 60, "platform0")
    tr.run(p, kinematics(p.length, 36.0, stops=[(p.s_of("coast", m), d) for m, d in stops]), 3, "train",
           no_speed=((p.s_of("coast", no_speed[0]), p.s_of("coast", no_speed[1])),))
    tr.stay("coast", CAES, 6, 60, "platform9")
    return tr.recording()[0]


@case("K-S05-slow-fix-in-zone", kills=["S05"], equal=["S04", "S08"],
      what="Two stops of 220 s on open track, before and after Atlit. The train passes Atlit "
           "without stopping and its fixes inside the zone carry no speed, so the two moving "
           "fixes around them lie outside the zone. The model starts the sum again: one ride. "
           "S05 adds the two stops, cuts, and keeps only Hof HaCarmel to Atlit.")
def k_s05():
    return _coast([(44000.0, 220), (60000.0, 220), (BIN, 40)], (49670.0, 50552.0))


@case("K-S07-train-step-pair", kills=["S07"],
      what="One or two fixes without speed on open track at km 55 (a pair of two groups, all "
           "train steps, 10 to 15 s), then a stop of 440 s at km 62. The model adds nothing for "
           "the pair: one ride. S07 adds it, passes 480 s, cuts, and no ride is left.")
def k_s07():
    return _coast([(50138.0, 40), (62000.0, 440), (BIN, 40)], (55000.0, 55200.0))


@case("K-L11-stop-beside-second-line", kills=["L11"],
      what="Netivot to Beer Sheva North. The train stands 120 s at negev-west km 60.66, where "
           "the south line runs 50 m beside it; the fixes of the stop are 30 m from negev-west "
           "and 20 m from south, accuracy 8 m (limit 28 m). F8a holds them on negev-west. The "
           "model measures 20 m: one ride. L11 measures 30 m, cuts, and only Netivot to Ofakim "
           "is left.")
def k_l11():
    from rt import Path, Trace, kinematics
    m0 = 60660.0
    tr = Trace()
    p1 = Path([("negev-west", 32161.0, m0)])
    p2 = Path([("negev-west", m0, 60948.0), ("south", 74605.0, 81148.0)])
    tr.stay("negev-west", 32161.0, 5, 60, "platform0")
    tr.run(p1, kinematics(p1.length, 33.0, stops=[(p1.s_of("negev-west", 44194.0), 40)]), 3, "train")
    tr.stay("negev-west", m0, 30.0, 120, "train")
    tr.run(p2, kinematics(p2.length, 33.0), 3, "train")
    tr.stay("south", 81148.0, 5, 60, "platform9")
    return tr.recording()[0]


# ---- track graph ------------------------------------------------------------------------------
@case("K-G10-path-tie", kills=["G10"],
      what="Shomron Tayibe to Bnei Brak over Rosh HaAyin North at 12 m/s with no fix from east km "
           "42.34 to petah-tikva km 0.13. One tick without a fix falls in the 68 m where the two "
           "lines are joined twice. The model places it on petah-tikva (first junction met), G10 "
           "on east: 0.00022 degrees apart, the tolerance is 0.00001.")
def k_g10():
    from rt import Path, Trace, kinematics
    tr = Trace()
    p = Path([("east", 23627.0, 42398.0), ("petah-tikva", 0.0, 10966.0)])
    a, b = p.s_of("east", 42340.0), p.s_of("petah-tikva", 130.0)
    stops = [(p.s_of("east", 29124.0), 40), (p.s_of("petah-tikva", 4157.0), 40), (p.s_of("petah-tikva", 7857.0), 40)]
    tr.stay("east", 23627.0, 6, 60, "platform0")
    tr.run(p, kinematics(p.length, 30.0, stops=stops, limits=[(a - 300, b + 300, 12.0)]), 3, "train", dark=((a, b),))
    tr.stay("petah-tikva", 10966.0, 6, 60, "platform9")
    return tr.recording()[0]


# ---- junction sign ----------------------------------------------------------------------------
@case("K-harishonim-sign", kills=["G04"], equal=["G03", "G02"],
      what="Kfar Chabad over Lod and Beer Yaakov to Rishon HaRishonim, over the harishonim / "
           "rehovot junction (sign -1) the way trains go. G03 and G02 change no sign of the 23 "
           "on this bundle and give the same ride. G04 (caught by stored fixtures already) "
           "loses Beer Yaakov to Rishon.")
def k_harishonim():
    from rt import Path, Trace, kinematics
    tr = Trace()
    p = Path([("lod", 2801.0, 9443.0), ("south", 0.0, 755.0), ("rehovot", 0.0, 5201.0), ("harishonim", 2769.0, 28.0)])
    tr.stay("lod", 2801.0, 6, 60, "platform0")
    tr.run(p, kinematics(p.length, 28.0, stops=[(p.s_of("lod", 9414.0), 40), (p.s_of("rehovot", 4332.0), 40)]), 3, "train")
    tr.stay("harishonim", 28.0, 6, 60, "platform9")
    return tr.recording()[0]


# ---- turn-off without a track -------------------------------------------------------------------
@case("K-E01-turn-off-before-airport", kills=["E01", "E03"],
      what="Ramla over Lod, then from the lod line (km 0.98) over a curve the bundle lacks onto a1 "
           "(km 8.07) toward the airport: 10 s without a fix, one stretch of fixes without speed "
           "(iOS), then no fix. The turn-off flips the orientation between G (on lod) and F (on "
           "a1). The model's F7 heads for the airport: Ramla to the airport. E01 heads the other "
           "way, F7 fails, and the ride ends at Kfar Chabad.")
def k_e01():
    from rt import Path, Trace, kinematics
    tr = Trace()
    p1 = Path([("south", 2619.0, 0.0), ("lod", 9443.0, 975.0)])
    tr.stay("south", 2619.0, 6, 60, "platform0")
    tr.run(p1, kinematics(p1.length, 30.0, stops=[(p1.s_of("lod", 9414.0), 40)], v_end=30.0), 3, "train")
    tr.dark(10, "train")
    p2 = Path([("a1", 8070.0, AIR)])
    tr.run(p2, kinematics(p2.length, 30.0, v0=30.0), 3, "train", no_speed=((0.0, 150.0),), dark=((150.0, p2.length),))
    tr.dark(240, "airport")
    return tr.recording()[0]


@case("K-C06-turn-off-over-three-lines", kills=["C06"], equal=["C07", "C08"],
      what="Mazkeret Batya over Ramla, then no fix from south km 1.81 to harishonim km 2.62 (a curve "
           "the bundle lacks from the south line to the rehovot line, 5.6 km by the graph over two "
           "junctions), on to Rishon HaRishonim. The model tests the turn-off at the first junction "
           "with the place where the step leaves the rehovot line: one ride. C06 has no turn-off "
           "on a step over three lines and sees a turn-around.")
def k_c06():
    from rt import Path, Trace, kinematics
    tr = Trace()
    p1 = Path([("south", 13160.0, 1810.0)])
    tr.stay("south", 13160.0, 6, 60, "platform0")
    tr.run(p1, kinematics(p1.length, 30.0, stops=[(p1.s_of("south", 2619.0), 40)], v_end=25.0), 3, "train")
    tr.dark(225, "train")
    p2 = Path([("harishonim", 2619.0, 28.0)])
    tr.run(p2, kinematics(p2.length, 25.0, v0=25.0), 3, "train")
    tr.stay("harishonim", 28.0, 6, 60, "platform9")
    return tr.recording()[0]


# MORE CASES ABOVE THIS LINE


# ---- harness ---------------------------------------------------------------------------------
def brief(res):
    legs = [(l["first_tick"], l["last_tick"], l["outcome"], l.get("f7_start", {}).get("mode"),
             l.get("f7_end", {}).get("mode")) for l in res["legs"]]
    rides = [(r["from_station"], r["to_station"], r["sample_count"]) for r in res["rides"]]
    return f"rides {rides} legs {legs}" + (f" error {res['error']}" if res.get("error") else "")


def build(only=None):
    sys.path.insert(0, str(HERE))
    import rt
    out = {}
    for c in CASES:
        if only and c["id"] not in only:
            continue
        rec = c["build"]()
        out[c["id"]] = {"kills": c["kills"], "equal": c["equal"], "what": c["what"], "geometry": rt.GEOM,
                        "recording": rec, "expected": rt.run_filter(rec)}
    return out


def replay(root, path):
    """{case id: [passes as a port, brief result]} for the model of tree `root`."""
    root = pathlib.Path(root).resolve()
    sys.path.insert(0, str(root / "tools" / "privacy_ref"))
    sys.path.insert(0, str(HERE))
    import privacy_ref
    from privacy_ref.geo import Bundle
    from privacy_ref.model import filter_recording
    from replay_fixtures import port_equal

    assert pathlib.Path(privacy_ref.__file__).resolve().is_relative_to(root), privacy_ref.__file__
    params = json.loads((root / "schema" / "params.json").read_text())
    cases = json.loads(pathlib.Path(path).read_text())
    bundles, out = {}, {}
    for cid, c in cases.items():
        g = c["geometry"]
        if g not in bundles:
            bundles[g] = Bundle.load(root / "schema" / "geometry" / g / "phone_bundle.json")
        got = filter_recording(c["recording"], bundles[g], params)
        out[cid] = [port_equal(got, c["expected"]), brief(got)]
    return out


def prove(only):
    sys.path.insert(0, str(HERE))
    import mutants
    from mutant_list import MUTANTS
    by_id = {m["id"]: m for m in MUTANTS}
    cases = build(only)
    mutants.WORK.mkdir(parents=True, exist_ok=True)
    path = mutants.WORK / "kills.json"
    path.write_text(json.dumps(cases))
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    env.pop("PYTHONPATH", None)

    def run(root):
        r = subprocess.run([sys.executable, str(HERE / "kill_traces.py"), "replay", str(root), str(path)],
                           capture_output=True, text=True, env=env)
        if r.returncode != 0:
            raise SystemExit(r.stderr)
        return json.loads(r.stdout)

    d = mutants.slot_dir(0)
    base = run(d)
    bad = [cid for cid, (ok, _) in base.items() if not ok]
    for cid, c in cases.items():
        print(f"{cid}: unchanged clone {'passes' if base[cid][0] else 'FAILS'}: {base[cid][1]}")
    wanted = sorted({m for c in cases.values() for m in c["kills"] + c["equal"]})
    for mid in wanted:
        mutants.apply(d, by_id[mid])
        got = run(d)
        mutants.git("checkout", "-q", "--", ".", cwd=d)
        for cid, c in cases.items():
            ok, text = got[cid]
            if mid in c["kills"]:
                print(f"{mid:5} {cid}: {'KILLED: ' + text if not ok else 'NOT KILLED'}")
                bad += [] if not ok else [f"{mid} {cid}"]
            elif mid in c["equal"]:
                print(f"{mid:5} {cid}: {'equal' if ok else 'DIFFERS: ' + text}")
                bad += [] if ok else [f"{mid} {cid}"]
    print("all as stated" if not bad else f"NOT as stated: {bad}")
    return 1 if bad else 0


def main(argv):
    if argv[:1] == ["list"]:
        for c in CASES:
            print(f"{c['id']:32} kills {','.join(c['kills']) or '-':12} equal {','.join(c['equal']) or '-'}")
    elif argv[:1] == ["build"]:
        pathlib.Path(argv[1]).write_text(json.dumps(build(argv[2:] or None)))
    elif argv[:1] == ["replay"]:
        print(json.dumps(replay(argv[1], argv[2])))
    elif argv[:1] == ["prove"]:
        raise SystemExit(prove(argv[1:] or None))
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
