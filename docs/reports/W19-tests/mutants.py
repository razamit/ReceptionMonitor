"""Port mistakes against the stored cases and the small unit tests of the iOS filter.
Works in copies of this worktree (WORK/mut0..2); each mutant is one text replacement,
restored after its run. Swift runs in Docker, three copies side by side with one build job
and at most 1.3 processors each, so the whole run stays under four.

    flock /tmp/rm-heavy.lock python3 docs/reports/W19-tests/mutants.py WORK [name ...]

No name: all. One line per mutant goes to WORK/mutants.txt, each log to WORK/mut-<name>.log."""
import os, pathlib, re, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

W = pathlib.Path(__file__).resolve().parents[3]
UNIT = "TurnTieTests|GeometryRuleTests|RideLimitTests"
P = "ios/ReceptionCore/Sources/ReceptionPrivacy/"
CUT, LEG, PRO = P + "Rules/TrainStretchCutter.swift", P + "Rules/LegBuilder.swift", P + "Rules/ProgressCounter.swift"
EXT, GEO, GRA = P + "Rules/UndergroundExtender.swift", P + "Geometry/TrackGeometry.swift", P + "Geometry/TrackGraph.swift"
SAME, SIGN = P + "Geometry/SamePlace.swift", P + "Geometry/JunctionSigns.swift"
CLIP = P + "Rules/LegPlacer.swift"
M = {
    "i2-sum-not-reset-in-station": (CUT, "if stations[a...b].contains(where: { $0 != nil }) { stoppedMs = 0 }", ""),
    "i2-train-steps-add-to-sum": (CUT, "            if !together {\n", "            if together, Set(groupsOfA).isDisjoint(with: groupsOfB) { stoppedMs += run.fixes[b].tMs - run.fixes[a].tMs }\n            if !together {\n"),
    "i2-no-ceiling-40m": (CUT, "min(params.f5TrackStopDM + f.fix.accM, params.f5TrackStopMaxDM)", "params.f5TrackStopDM + f.fix.accM"),
    "i2-off-fixes-not-seen": (CUT, "!classified.usable[$0] || classified.classes[$0].isOn", "true || classified.usable[$0]"),
    "i3-no-tick-before": (LEG, "(turnHadNoFix ? 1 : 0)", "0"),
    "i3-no-floor-at-g-last": (LEG, "return max(run.fixes[best].tick - (turnHadNoFix ? 1 : 0), run.fixes[gLast].tick)", "_ = gLast; return run.fixes[best].tick - (turnHadNoFix ? 1 : 0)"),
    "i3-latest-wins": (LEG, "where run.fixes[k].p * g.dir > run.fixes[best].p * g.dir {", "where run.fixes[k].p * g.dir >= run.fixes[best].p * g.dir {"),
    "i4-old-rule-all-in-one-station": (LEG, "guard let stay = spans.first(where: {", "guard stations[g.fixes[g.fixes.count - 1]...h.fixes[0]].allSatisfy({ $0 != nil && $0 == stations[h.fixes[0]] }), let stay = spans.first(where: {"),
    "i4-180s-splits": (LEG, "> params.f5StationStopSplitS * 1000", ">= params.f5StationStopSplitS * 1000"),
    "i4-last-station-wins": (LEG, "spans.first(where: {\n            Double", "spans.last(where: {\n            Double"),
    "i5-no-turn-off": (PRO, "        return -sign\n", "        return sign\n"),
    "i5-step-without-0m-lines": (PRO, "for visit in step.visits {", "for visit in step.stretches {"),
    "i5-sign-always-plus": (SIGN, "? 1.0 : -1.0", "? 1.0 : 1.0"),
    "i5-heading-from-g": (EXT, "anchor.progress.orientation * groupDir", "run.fixes[g].progress.orientation * groupDir"),
    "i6-no-merge": (P + "PrivacyFilter.swift", "geometry.samePlace(params.f6SamePlace)", "geometry"),
    "i6-last-id": (SAME, "for id in present.dropFirst() { mergedID[id] = present[0] }", "for id in present.dropLast() { mergedID[id] = present[present.count - 1] }"),
    # Item 11 as a real mistake: a position past the end of its line is an error (fail closed).
    "i11-position-clamped": (GEO, "        lines[p.line].point(at: p.m)\n", "        p.m > lines[p.line].endM ? (.nan, .nan) : lines[p.line].point(at: p.m)\n"),
    # F10 in the order of the text: too_short (under 5 km) before too_long.
    "f10-short-first": (P + "Output/RideWriter.swift", "if kept.count > params.f10MaxTicks {", "if kept.count > params.f10MaxTicks, (geometry.graph.step(from: first.pos, to: last.pos)?.length ?? 0) >= params.f10MinLengthM {"),
    "i12-lesser-of-two": (EXT, "return left > speed / brake ? speed * tau : max(0, dist - (brake / 2) * (left * left))", "return max(0, min(speed * tau, dist - (brake / 2) * (left * left)))"),
    "i12-no-zero": (EXT, "max(0, dist - (brake / 2) * (left * left))", "abs(dist - (brake / 2) * (left * left))"),
    # F6 with F7: the cut beside the extension tick, as the filter had it before 2026-12-24.
    "f6-start-cut-at-extension": (CLIP, "var a = st.lastIndex(of: s1) ?? -1", "var a = touchedByF7(start, outermost: start?.ticks.first) != nil ? placed.firstIndex { $0.tick == start!.ticks[0].tick }! - 1 : st.lastIndex(of: s1) ?? -1"),
    "f6-end-cut-at-extension": (CLIP, "var b = firstAfterA(sn)", "var b = touchedByF7(end, outermost: end?.ticks.last) != nil ? placed.lastIndex { $0.tick == end!.ticks.last!.tick }! + 1 : firstAfterA(sn)"),
    # F7 names the station only when no tick of the leg touches one.
    "f6-f7-named-last": (CLIP, "guard var s1 = touchedByF7(start, outermost: start?.ticks.first) ?? touch.lazy.compactMap({ $0 }).first", "guard var s1 = touch.lazy.compactMap({ $0 }).first ?? touchedByF7(start, outermost: start?.ticks.first)"),
    "f7-tunnel-sum-per-stretch": (P + "Geometry/NearStations.swift", ".flatMap { tunnelLengths(line: $0.line, from: $0.from, to: $0.to) }", ".map { tunnelLengths(line: $0.line, from: $0.from, to: $0.to).reduce(0, +) }"),
    "step-length-of-stretches": (GRA, "        self.length = length\n", "        self.length = stretches.reduce(0) { $0 + $1.length }\n"),
}


def copy(d):
    """A fresh copy of the sources; the build folder of an earlier run stays."""
    for sub in ("ios/ReceptionCore", "schema"):
        if (d / sub).exists():
            for part in (d / sub).iterdir():
                if part.name != ".build":
                    shutil.rmtree(part) if part.is_dir() else part.unlink()
        shutil.copytree(W / sub, d / sub, symlinks=True, dirs_exist_ok=(d / sub).exists(),
                        ignore=shutil.ignore_patterns(".build") if (d / sub / ".build").exists() else None)


def run(work, d, name):
    path, old, new = M[name]
    f = d / path
    text = f.read_text()
    assert text.count(old) == 1, (name, text.count(old))
    f.write_text(text.replace(old, new))
    out = subprocess.run(
        ["docker", "run", "--rm", "--cpus", "1.3", "-u", f"{os.getuid()}:{os.getgid()}", "-e", "HOME=/tmp",
         "-v", f"{d}:/src", "-w", "/src", "swift:6.4", "swift", "test", "--package-path", "ios/ReceptionCore",
         "--jobs", "1", "--filter", "everySharedFixtureMatches|" + UNIT
         + ("|invariantsAndDeterminismOnSharedFixtures" if name.startswith("f6-") else "")],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True).stdout
    f.write_text(text)
    (work / f"mut-{name}.log").write_text(out)
    ids = sorted(set(re.findall(r"\b(e-[A-Za-z0-9_.-]+|g\d{4}): ", out)))
    got = re.search(r"(\d+) of \d+ cases differ", out)
    units = sorted(set(re.findall(r"✘ Test (\w+)\(\) failed", out)) - {"everySharedFixtureMatches"})
    if got:
        verdict = f"stored cases: {got[1]} fail {ids[:4]}"
    elif "Test everySharedFixtureMatches() passed" in out:
        verdict = "stored cases: all pass"
    else:
        verdict = "DID NOT RUN, see the log"
    with open(work / "mutants.txt", "a") as t:
        print(f"{name}; {verdict}; unit tests: {units or 'all pass'}", file=t)


def main(work, names):
    names = list(names or M)

    def worker(i):
        d = work / f"mut{i}"
        copy(d)
        for name in names[i::3]:
            run(work, d, name)

    with ThreadPoolExecutor(3) as pool:
        list(pool.map(worker, range(3)))


if __name__ == "__main__":
    main(pathlib.Path(sys.argv[1]).resolve(), sys.argv[2:])
