"""W04 round 3 review, attack A1: what a track stop (decision 24) publishes from off the train.

A car on a road beside the coast line, from inside the Binyamina zone, through the Caesarea
zone, to the Hadera West zone (and further in the chain cases). Between two zones the person
stops, walks, cycles or crawls. Every published sample whose tick is not "train" is a leak.

Parts:
  grid      stop length x sideways distance x stated accuracy x speed during the stop
  slow      how far a "stop" can move along the track (anything under 8 m/s is slow)
  chain     several stops in one stretch, and one stop in every stretch of a long drive
  sparse    a stop with a fix only every 15 s
  rider     the same after a real train ride to Binyamina (the report's wording of the residual)

Run: tools/privacy_ref/.venv/bin/python docs/reviews/W04-round3-tests/a1_track_stop_leak.py [part ...]
"""
import sys

from rt import BUNDLE, PARAMS, Path, Trace, kinematics, off_train, pairs, run_filter, station
from privacy_ref.properties import check_invariants, slow_stretch_s

BIN, CAES, HAD, NET = 70688.0, 73967.0, 81678.0, 95438.0
ROAD = 20.0  # the road's distance from the centerline


def car(tr, m_from, m_to, cruise=20.0, lateral=ROAD, acc=8.0, v0=0.0, v_end=0.0, label="vehicle", limits=()):
    p = Path([("coast", m_from, m_to)])
    tr.run(p, kinematics(p.length, cruise, limits=limits, accel=2.0, brake=2.5, v0=v0, v_end=v_end), lateral, label, acc=acc)


def stop_trace(seconds, lateral, acc, speed, m_stop=77500.0, phase=2, gap_every=0, start_at=BIN, lead=None):
    """Car from the Binyamina platform road to m_stop, a stop (or slow movement on along the
    track at `speed`), then the car on into the Hadera West zone."""
    tr = Trace(phase=phase)
    if lead:
        lead(tr)
    car(tr, start_at, m_stop)
    m = m_stop
    for k in range(int(seconds)):
        m += speed
        if gap_every and (k // 5) % gap_every:
            tr.dark(1, "stop")
        else:
            tr.stay("coast", m, lateral, 1, "stop", speed=speed, acc=acc)
    car(tr, m, HAD)
    tr.stay("coast", HAD, ROAD, 60, "parked")
    return tr.recording()


def leak(rec, labels):
    r = run_filter(rec)
    bad = check_invariants(rec, BUNDLE, PARAMS, r)
    off = off_train(r, labels)
    slow = max([slow_stretch_s(x["samples"], BUNDLE, PARAMS["filter"]) for x in r["rides"]] or [0])
    return r, off, slow, bad


def part_grid():
    print("== grid: car, stop, car between the Caesarea and Hadera West zones. Cell = published 'stop' samples (5 s each)")
    print("   rows: seconds of the stop; columns: sideways distance in m. One table per stated accuracy and speed.")
    for speed in (0.0, 1.4):
        for acc in (4.0, 8.0, 15.0, 20.0, 50.0):
            lats = (0, 10, 20, 24, 25, 28, 29, 30, 35, 40, 41, 45, 60)
            print(f"-- speed during the stop {speed} m/s, accuracy {acc} m   (limit min(20+acc,40) = {min(20 + acc, 40):.0f} m)")
            print("   sec  " + " ".join(f"{l:>4}" for l in lats))
            for seconds in (60, 240, 420, 455, 460, 465, 470, 475, 480, 600):
                row = []
                for lat in lats:
                    rec, labels = stop_trace(seconds, lat, acc, speed)
                    r, off, slow, bad = leak(rec, labels)
                    assert not bad, bad
                    row.append(off.get("stop", 0))
                print(f"   {seconds:>4} " + " ".join(f"{x:>4}" for x in row))


def part_slow():
    print("== slow: the 'stop' moves on along the track at a steady speed under 8 m/s, 10 m from the track, accuracy 8")
    print("   speed m/s | seconds | metres of track covered while slow | published 'stop' samples | rides | server C7 slow stretch s")
    for speed in (1.4, 3.0, 5.0, 7.0, 7.9):
        for seconds in (300, 440, 455, 460, 470):
            rec, labels = stop_trace(seconds, 10, 8.0, speed, m_stop=76800.0)  # past the east line junction at 76368
            r, off, slow, bad = leak(rec, labels)
            assert not bad, bad
            print(f"   {speed:>4} | {seconds:>4} | {speed * seconds:>6.0f} | {off.get('stop', 0):>3} | {pairs(r)} | {slow}")


def part_chain():
    print("== chain: several stops between the same two zones (Caesarea and Hadera West), 10 m, accuracy 8")
    for stops in ((200, 200), (230, 230), (240, 240), (150, 150, 150), (200, 200, 200)):
        tr = Trace()
        m = BIN
        for i, sec in enumerate(stops):
            nxt = 75500.0 + 1500.0 * i
            car(tr, m, nxt)
            tr.stay("coast", nxt, 10, sec, "stop")
            m = nxt
        car(tr, m, HAD)
        tr.stay("coast", HAD, ROAD, 60, "parked")
        rec, labels = tr.recording()
        r, off, slow, bad = leak(rec, labels)
        assert not bad, bad
        print(f"   stops {stops} (sum {sum(stops)} s): published stop samples {off.get('stop', 0)}, rides {pairs(r)}")
    print("== chain over zones: one 450 s stop in every stretch between two zones, Hof HaCarmel to Netanya by car")
    marks = [38821.0, 45000.0, 60000.0, 72300.0, 77500.0, 88000.0, NET]
    tr = Trace()
    for a, b in zip(marks, marks[1:]):
        car(tr, a, b)
        if b != NET:
            tr.stay("coast", b, 10, 450, "stop")
    tr.stay("coast", NET, ROAD, 60, "parked")
    rec, labels = tr.recording()
    r, off, slow, bad = leak(rec, labels)
    print(f"   5 stops of 450 s: published stop samples {off.get('stop', 0)} ({5 * off.get('stop', 0)} s), "
          f"vehicle samples {off.get('vehicle', 0)}, rides {pairs(r)}, C7 slow stretch {slow} s, invariants {bad or 'ok'}")


def part_sparse():
    print("== sparse: a 440 s stop at 10 m with a real fix only every 3rd tick (15 s apart), and every 4th (20 s)")
    for gap in (3, 4):
        rec, labels = stop_trace(440, 10, 8.0, 0.0, gap_every=gap)
        r, off, slow, bad = leak(rec, labels)
        gps = sum(1 for x in r["rides"] for s in x["samples"] if labels[s["tick"]] == "stop" and s["loc_source"] == "gps")
        print(f"   fix every {gap * 5} s: published stop samples {off.get('stop', 0)} (gps {gps}), rides {pairs(r)}")


def part_rider():
    print("== rider: train Hof HaCarmel to Binyamina, 60 s on the platform, then a car from the station with a stop")
    def lead(tr):
        p = Path([("coast", 38821.0, BIN)])
        tr.stay("coast", 38821.0, 6, 60, "platform")
        tr.run(p, kinematics(p.length, 36.0, stops=[(p.s_of("coast", 50138.0), 45)]), 4, "train")
        tr.stay("coast", BIN, 6, 60, "platform")
    for seconds, lat in ((300, 10), (455, 27), (465, 10), (480, 10), (300, 30)):
        rec, labels = stop_trace(seconds, lat, 8.0, 0.0, lead=lead)
        r, off, slow, bad = leak(rec, labels)
        assert not bad, bad
        print(f"   stop {seconds} s at {lat} m: rides {pairs(r)}, off-train samples {off}")


PARTS = {"grid": part_grid, "slow": part_slow, "chain": part_chain, "sparse": part_sparse, "rider": part_rider}

if __name__ == "__main__":
    for name in sys.argv[1:] or PARTS:
        PARTS[name]()
