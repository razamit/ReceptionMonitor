"""What SPEC.md says of a ride of an older privacy filter, for older_filters.py. Written from the
text of F5 and F7, not from the SQL of the re-check and not from its model.

The fixes of the stored recording are classed and placed as in F1 to F4 (tools/privacy_ref); the
rules below are written here once more. They see the true times in milliseconds and the distance
of a fix from the track, which the server never gets. Every one of them looks only at what the
ride holds: a stretch that the ride leaves out condemns nothing.

| Name | Rule |
|---|---|
| slow F | F7 step 1: a run starts at a fix F, and an on fix from the last moving fix to F is slow, or comes more than 15 s after the one before, or after an off fix |
| past a station | F7 step 2: a run leaves F in a station zone, or goes through one on its way, or a fix of the ride lies in a zone of a station near the target |
| stay | F5 rule 2: more than 180 s between the first and the last fix in one station zone, no moving fix between |
| slow into a zone | F5 step 3: a stretch between two moving fixes, or beside the outermost one, that is neither all train steps nor a track stop, with a fix in a station zone |"""

from __future__ import annotations

import functools
import json

import rpcdb  # noqa: F401  first: puts tools/ingest_ref on sys.path

from ingest_ref.paths import SCHEMA  # noqa: E402  and this one tools/privacy_ref

from gen.codec import decode_case  # noqa: E402
from ingest_gen.slow_end import slow_end_s  # noqa: E402
from privacy_ref.classify import classify, make_runs  # noqa: E402
from privacy_ref.ends import near_stations  # noqa: E402
from privacy_ref.geo import Bundle  # noqa: E402
from privacy_ref.legs import moving_groups  # noqa: E402

CASES = SCHEMA / "fixtures" / "privacy" / "cases"
P = json.loads((SCHEMA / "params.json").read_text())["filter"]
TICK, OFFSET, LAT, LON, SOURCE, LINE, M, _, SPEED = range(9)


@functools.lru_cache(maxsize=None)
def bundle_of(version):
    return Bundle.load(SCHEMA / "geometry" / version / "phone_bundle.json").same_place(P["f6_same_place"])


@functools.lru_cache(maxsize=4)
def recording_of(case):
    """(today's expected rides, ticks as classed by F1 and F2, runs with their moving groups)."""
    text = (CASES / f"{case}.json").read_text()
    raw = json.loads(text)
    bundle = bundle_of(raw["case"]["geometry"])
    infos = classify(decode_case(text)["recording"], bundle, P, set())
    runs = make_runs(infos, bundle, P, set())
    return raw["expected"]["rides"], infos, [(run, moving_groups(run, infos, P, set())) for run in runs]


def zones_at(bundle, line, m):
    return {st.id for st in bundle.stations for on in st.on
            if on["line"] == line and on["zone_m"][0] <= m <= on["zone_m"][1]}


class Seen:
    """One ride beside its recording."""

    def __init__(self, ride):
        self.today, self.infos, runs = recording_of(ride["case"])
        self.bundle = bundle_of(ride["geom"])
        self.samples = ride["samples"]
        self.gps = [s[TICK] for s in self.samples if s[SOURCE] == "gps"]
        self.held = set(self.gps)
        self.parts = []  # (run, its on fixes, its groups) for each run the ride has fixes of
        for run, groups in runs:
            if set(run.fixes) & set(self.gps):
                self.parts.append((run, groups))
        self.on = {k for run, _ in self.parts for k in run.fixes}

    # ---- the words of F4 and F5 -----------------------------------------------------------
    def seconds(self, x, y):
        return abs(self.infos[y].t_ms - self.infos[x].t_ms) / 1000

    def zones(self, k):
        return zones_at(self.bundle, *self.infos[k].pos)

    def off_between(self, x, y):
        return any(self.infos[k].cls == "off" for k in range(min(x, y) + 1, max(x, y)))

    def train_step(self, run, x, y):
        s = self.seconds(x, y)
        return (abs(run.P[y] - run.P[x]) / s >= P["f4_min_speed_mps"]
                or s <= P["f4_max_fix_gap_s"] and bool(self.zones(x) & self.zones(y)))

    def why_no_track_stop(self, fixes, a_group, b_group):
        """The first condition of a track stop that the stretch fails, or None. The time of the
        earlier stops of the leg is not added."""
        a, b = fixes[0], fixes[-1]
        if any(self.zones(k) for k in fixes) or self._meets_zone(fixes):
            return "zone"
        if self.seconds(a, b) > P["f5_track_stop_max_s"]:
            return "too long"
        if a_group is None or b_group is None:
            return "no moving fix after it"
        if a_group.direction != b_group.direction:
            return "turns back"
        if any(self.seconds(x, y) > P["f4_max_fix_gap_s"] for x, y in zip(fixes, fixes[1:])):
            return "out of sight"
        for info in self.infos[a:b + 1]:
            if info.f1_ok and (info.cls != "on" or info.pos[0] != self.infos[a].pos[0] or info.d > min(
                    P["f5_track_stop_d_m"] + info.fix["acc_m"], P["f5_track_stop_max_d_m"])):
                return "beside the track"
        return None

    def _meets_zone(self, fixes):
        line, ms = self.infos[fixes[0]].pos[0], [self.infos[k].pos[1] for k in fixes]
        return any(on["line"] == line and on["zone_m"][0] <= max(ms) and min(ms) <= on["zone_m"][1]
                   for st in self.bundle.stations for on in st.on)

    def stretches(self):
        """(run, on fixes, group before, group after) between two moving fixes next to each other
        that are not in one group, and those before the first and after the last one of the run."""
        for run, groups in self.parts:
            if not groups:
                yield run, run.fixes, None, None
                continue
            first, last = groups[0].fixes[0], groups[-1].fixes[-1]
            yield run, [k for k in run.fixes if k <= first], None, groups[0]
            for g, h in zip(groups, groups[1:]):
                a, b = g.fixes[-1], h.fixes[0]
                if a < b:
                    yield run, [k for k in run.fixes if a <= k <= b], g, h
            yield run, [k for k in run.fixes if k >= last], groups[-1], None

    # ---- the predicates ---------------------------------------------------------------------
    def stay(self):
        """F5 rule 2, on the fixes the ride holds."""
        found = {}
        for _, fixes, _, _ in self.stretches():
            held = [k for k in fixes if k in self.held]
            for st in set().union(*(self.zones(k) for k in held)):
                there = [k for k in held if st in self.zones(k)]
                s = self.seconds(there[0], there[-1])
                if s > P["f5_station_stop_split_s"]:
                    found[st] = round(max(s, found.get(st, 0)), 3)
        return found

    def cuts(self):
        """F5 step 3: the stretches the filter cuts out, of which the ride holds a step or a tick
        inside: [(seconds, reason, slowest step in m/s, (first tick, last tick))]."""
        out, held = [], {s[TICK] for s in self.samples if s[SOURCE] != "extrapolated"}
        chain = self.chain_ticks()
        for run, fixes, g, h in self.stretches():
            if len(fixes) < 2 or not held & set(range(fixes[0] + 1, fixes[-1])) and not {fixes[0], fixes[-1]} <= held:
                continue
            if g is None or h is None:  # outside the leg, but for the chain of F7 step 1
                fixes = [k for k in fixes if k in held]
                if len(fixes) < 2 or set(fixes) <= chain:
                    continue
            slow = [(x, y) for x, y in zip(fixes, fixes[1:]) if not self.train_step(run, x, y)]
            if not slow:
                continue
            why = self.why_no_track_stop(fixes, g, h)
            if why:
                worst = min(abs(run.P[y] - run.P[x]) / self.seconds(x, y) for x, y in slow)
                out.append((round(self.seconds(fixes[0], fixes[-1]), 1), why, round(worst, 2), (fixes[0], fixes[-1])))
        return out

    def runs_of_f7(self):
        """(F, the fixes from the last moving fix to F, the run of samples) at each end."""
        for samples in (self.samples, self.samples[::-1]):
            n = next((i for i, s in enumerate(samples) if s[SOURCE] != "extrapolated"), len(samples))
            if not n or n == len(samples):
                continue
            F, outer_is_last = samples[n][TICK], samples is not self.samples
            for run, groups in self.parts:
                if F not in run.P:
                    continue
                moving = [k for g in groups for k in g.fixes if (k <= F if outer_is_last else k >= F)]
                if not moving:
                    yield F, None, samples[:n], run
                    continue
                G = max(moving) if outer_is_last else min(moving)
                chain = [k for k in run.fixes if min(F, G) <= k <= max(F, G)]
                yield F, chain if outer_is_last else chain[::-1], samples[:n], run

    def chain_ticks(self):
        return {k for _, chain, _, run in self.runs_of_f7() for k in chain or () if self._fast(chain, run)}

    def _fast(self, chain, run):
        return self.slow_fix(chain, run) is None

    def slow_fix(self, chain, run):
        """The first fix after the last moving one that F7 step 1 does not take, with the reason."""
        for a, k in zip(chain, chain[1:]):
            s, speed = self.seconds(a, k), self.infos[k].fix.get("speed_mps")
            if s > P["f4_max_fix_gap_s"]:
                return f"{s:.0f} s after the one before"
            if self.off_between(a, k):
                return "after an off fix"
            if speed is None or speed < 0:
                speed = abs(run.P[k] - run.P[a]) / s
            if speed < P["f4_min_speed_mps"]:
                return f"{speed:.1f} m/s"
        return None

    def slow_f(self):
        out = []
        for F, chain, _, run in self.runs_of_f7():
            why = "no moving fix" if chain is None else self.slow_fix(chain, run)
            if why:
                out.append(why)
        return out

    def past_a_station(self):
        out = []
        for F, _, run_samples, _ in self.runs_of_f7():
            outer = run_samples[0]  # the outermost sample
            target = self._target(outer)
            places = [self.infos[F].pos] + [(s[LINE], s[M]) for s in reversed(run_samples)]
            others = set().union(*(zones_at(self.bundle, *p) for p in places))
            for p, q in zip(places, places[1:]):
                for line, m1, m2 in self.bundle.step(p, q)[1]:
                    others |= {st.id for st in self.bundle.stations for on in st.on if on["line"] == line
                               and on["zone_m"][0] <= max(m1, m2) and min(m1, m2) <= on["zone_m"][1]}
            others -= {target.id} if target else set()
            if others:
                out.append(f"through {sorted(others)}")
            elif target:
                near = near_stations(self.bundle, target, P)
                seen = set().union(*(self.zones(k) for k in self.gps if k in self.on)) & near
                if seen:
                    out.append(f"{sorted(seen)} before {target.id}")
        return out

    def _target(self, outer):
        """The underground station the run goes to: the nearest one to its outermost sample."""
        best = None
        for st in self.bundle.stations:
            for on in st.on if st.underground else ():
                step = self.bundle.step((outer[LINE], outer[M]), (on["line"], float(on["m"])))
                if step and (best is None or step[0] < best[0]):
                    best = (step[0], st)
        return best[1] if best else None

    def slow_end(self, condemned):
        """The seconds of the end that ingest_gen/slow_end.py describes, when this end is all that
        condemns the ride, else None."""
        if list(condemned) != ["slow into a zone"] or len(condemned["slow into a zone"]) != 1:
            return None
        first, last = condemned["slow into a zone"][0][3]
        uploaded = [{"t_offset_s": s[OFFSET], "loc_source": s[SOURCE], "speed_mps": s[SPEED]} for s in self.samples]
        return slow_end_s(uploaded, [i for i, s in enumerate(self.samples) if first <= s[TICK] <= last])

    # ---- the kinds of the rest ----------------------------------------------------------------
    def kind(self, cuts):
        """What today's filter does with the same ticks."""
        if set(self.gps) - self.on:
            return "holds a fix that is not on the track today"
        mine = {s[TICK]: s for s in self.samples}
        same = [r for r in self.today if {s[TICK] for s in r["samples"]} & mine.keys()]
        if cuts:
            return "cut today on open track (" + ", ".join(sorted({c[1] for c in cuts})) + ")"
        if not same:
            return "no ride today"
        if len(same) > 1:
            return "two rides or more today"
        theirs = {s[TICK]: s for s in same[0]["samples"]}
        moved = {mine[k][SOURCE] for k in mine.keys() & theirs.keys() if mine[k][LAT:SOURCE + 1] != theirs[k][LAT:SOURCE + 1]}
        where = f", {' and '.join(sorted(moved))} samples elsewhere" if moved else ""
        if mine.keys() == theirs.keys():
            return f"the same ticks today{where}"
        size = ("shorter" if theirs.keys() < mine.keys() else "longer" if mine.keys() < theirs.keys() else "shifted")
        return f"{size} today{where}"


def look(ride) -> dict:
    seen = Seen(ride)
    cuts = seen.cuts()
    found = {"slow F": seen.slow_f(), "past a station": seen.past_a_station(), "stay": seen.stay(),
             "slow into a zone": [c for c in cuts if c[1] == "zone"]}
    condemned = {k: v for k, v in found.items() if v}
    return {"condemned": condemned, "cuts": cuts, "slow_end_s": seen.slow_end(condemned),
            "kind": seen.kind([c for c in cuts if c[1] != "zone"])}
