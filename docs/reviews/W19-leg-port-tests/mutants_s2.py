"""Eight port mistakes of the review's S2, each behind a switch, in a COPY of the package.

    python3 mutants_s2.py /tmp/w19s2/src

The copy is made with `git archive HEAD ios/ReceptionCore schema | tar -x -C /tmp/w19s2/src`.
Never run it on the worktree. Every switch is off unless the environment has W19_MUT=1..8, so
one build serves all eight runs (see run_s2.sh). Each edit is one exact text replacement that
must match once.
"""
import pathlib, sys

P = "ios/ReceptionCore/Sources/ReceptionPrivacy/"
CLIP, EXT = P + "Rules/LegPlacer.swift", P + "Rules/UndergroundExtender.swift"
CUT, GRA = P + "Rules/TrainStretchCutter.swift", P + "Geometry/TrackGraph.swift"

EDITS = [
    # 1: F6 start. S1 named by F7 does not move inward when the tick after it is over 300 m
    #    from it: `one_station` instead.
    (CLIP,
     "            if geometry.distance(from: placed[a + 1].pos, toStation: s1) <= params.f6MaxOvershootM { break }\n",
     "            if geometry.distance(from: placed[a + 1].pos, toStation: s1) <= params.f6MaxOvershootM { break }\n"
     "            if Mut.n == 1, s1 == touchedByF7(start, outermost: start?.ticks.first) { return nil }\n"),
    # 2: F6 end. The same for Sn.
    # 3: F6 end. Once F7 named Sn the 300 m test is not asked: the cut is taken as it is.
    (CLIP,
     "            if geometry.distance(from: placed[b - 1].pos, toStation: sn) <= params.f6MaxOvershootM { break }\n",
     "            if geometry.distance(from: placed[b - 1].pos, toStation: sn) <= params.f6MaxOvershootM { break }\n"
     "            if Mut.n == 3, sn == touchedByF7(end, outermost: end?.ticks.last) { break }\n"
     "            if Mut.n == 2, sn == touchedByF7(end, outermost: end?.ticks.last) { return nil }\n"),
    # 4: F7 step 3. A departure stretch runs back over the previous leg's arrival extension.
    (EXT,
     "while i >= 0, !usable[i], floor.map({ i > $0 }) ?? true {",
     "while i >= 0, !usable[i], Mut.n == 4 || (floor.map({ i > $0 }) ?? true) {"),
    # 5: F7 step 1. The chain does not look for an off fix between two of its fixes.
    (EXT,
     "if lo + 1 < hi, classes[(lo + 1)..<hi].contains(.off) { return false }",
     "if Mut.n != 5, lo + 1 < hi, classes[(lo + 1)..<hi].contains(.off) { return false }"),
    # 6: F5 track stop without the limit on the gap between its on fixes (in sight).
    (CUT,
     "guard zip(fixes, fixes.dropFirst()).allSatisfy({ Double($1.tMs - $0.tMs) <= params.f4MaxFixGapS * 1000 })",
     "guard Mut.n == 6 || zip(fixes, fixes.dropFirst()).allSatisfy({ Double($1.tMs - $0.tMs) <= params.f4MaxFixGapS * 1000 })"),
    # 7: F5 track stop without the test that every on fix is on a's line.
    (CUT,
     "                  f.pos.line == line\n",
     "                  (Mut.n == 7 || f.pos.line == line)\n"),
    # 8: shortest path. A path of equal length replaces the one found first.
    (GRA,
     "                if alt < dist[e.to] {\n",
     "                if alt < dist[e.to] || (Mut.n == 8 && alt == dist[e.to]) {\n"),
]

SWITCH = """import Foundation

/// The review's switch (copy only): W19_MUT=1..8 turns one mistake on.
enum Mut {
    static let n = Int(ProcessInfo.processInfo.environment["W19_MUT"] ?? "") ?? 0
}
"""


def main(root):
    root = pathlib.Path(root)
    assert root.resolve().parts[1] == "tmp", "copies under /tmp only"
    for path, old, new in EDITS:
        f = root / path
        text = f.read_text()
        assert text.count(old) == 1, (path, old[:60], text.count(old))
        f.write_text(text.replace(old, new))
    (root / P / "Mut.swift").write_text(SWITCH)
    print(f"{len(EDITS)} edits, 8 switches")


if __name__ == "__main__":
    main(sys.argv[1])
