import Foundation

/// A moving group (F4): indices into its run's fixes, and its direction (+1 or -1).
struct MovingGroup: Sendable, Equatable {
    let fixes: [Int]
    let dir: Double
}

/// The outcome of a leg (SPEC.md section 4).
public enum LegOutcome: String, Sendable, Equatable, Codable {
    case kept
    case noProgress = "no_progress"
    case noPeak = "no_peak"
    case oneStation = "one_station"
    case tooShort = "too_short"
    case tooLong = "too_long"
}

/// A leg (F5): a train stretch of one run (F5 step 3).
struct Leg: Sendable {
    let run: Int
    /// The range, ticks included: the first to the last moving fix, or the whole split
    /// range when it has no moving fix. F7 widens it to F at an outer end.
    var firstTick: Int
    var lastTick: Int
    /// Indices into the run's fixes of the on fixes inside the range (F7 adds its chain).
    var onFixes: [Int]
    /// Indices into the run's fixes of the moving fixes inside the range, in order.
    let moving: [Int]
    /// The F5 split range the leg was cut from; F7's outward chain stays inside it.
    let splitFirstTick: Int
    let splitLastTick: Int
    /// First (last) train stretch of its split range: only then F7 is checked at the
    /// departure (arrival).
    let outerFirst: Bool
    let outerLast: Bool
    /// F7 step 1: the direction of the moving group that holds the leg's last moving fix
    /// G and in which G is not the first fix (arrival), and of the group that holds the
    /// first moving fix and in which it is not the last (departure). At a reversal's
    /// turning fix, which two groups share, this picks the group before the turn for the
    /// arrival and the one after it for the departure. Nil when no group qualifies.
    let arrivalGroupDir: Double?
    let departureGroupDir: Double?
    var outcome: LegOutcome
}

/// F4 moving groups and F5 legs.
struct LegBuilder: Sendable {
    let params: FilterParams
    let geometry: TrackGeometry

    func groups(_ run: Run) -> [MovingGroup] {
        var out: [MovingGroup] = []
        var cand: [Int] = []
        var dir = 0.0
        func close() {
            if cand.count >= params.f4MinFixes,
               abs(run.fixes[cand[cand.count - 1]].p - run.fixes[cand[0]].p) >= params.f4MinAdvanceM {
                out.append(MovingGroup(fixes: cand, dir: dir))
            }
            cand = []
            dir = 0
        }
        for k in run.fixes.indices {
            let f = run.fixes[k]
            if f.fix.speedOrZero < params.f4MinSpeedMps {
                close()
                continue
            }
            guard let last = cand.last else {
                cand = [k]
                continue
            }
            let prev = run.fixes[last]
            if f.offBefore || Double(f.tMs - prev.tMs) > params.f4MaxFixGapS * 1000 {
                close()
                cand = [k]
                continue
            }
            let dp = f.p - prev.p
            if dp != 0 && dir != 0 && (dp > 0 ? 1.0 : -1.0) != dir {
                close()
                cand = [last, k]
                dir = dp > 0 ? 1 : -1
                continue
            }
            cand.append(k)
            if dir == 0 && dp != 0 { dir = dp > 0 ? 1 : -1 }
        }
        close()
        return out
    }

    /// F5: split the run into split ranges, cut each into train stretches (step 3), and
    /// judge progress and peak speed per leg.
    func legs(_ run: Run, index: Int, groups: [MovingGroup], ticks: [Tick]) -> [Leg] {
        var splits: [Int] = []
        for g in 0..<max(0, groups.count - 1) {
            if let s = split(run, groups[g], groups[g + 1], ticks: ticks) { splits.append(s) }
        }
        splits = Array(Set(splits)).sorted()
        var ranges: [(Int, Int)] = []
        var start = run.firstTick
        for s in splits where s >= start && s < run.lastTick {
            ranges.append((start, s))
            start = s + 1
        }
        ranges.append((start, run.lastTick))
        return ranges.flatMap { r in trainStretches(run, index: index, groups: groups, range: r) }
    }

    private func split(_ run: Run, _ g: MovingGroup, _ h: MovingGroup, ticks: [Tick]) -> Int? {
        let gFirst = g.fixes[0], gLast = g.fixes[g.fixes.count - 1]
        let hFirst = h.fixes[0], hLast = h.fixes[h.fixes.count - 1]
        if g.dir != h.dir {
            var best = gFirst
            for k in gFirst...hLast where run.fixes[k].p * g.dir > run.fixes[best].p * g.dir { best = k }
            return run.fixes[best].tick
        }
        let tG = run.fixes[gLast].tMs, tH = run.fixes[hFirst].tMs
        guard Double(tH - tG) > params.f5StationStopSplitS * 1000 else { return nil }
        let first = geometry.station(at: run.fixes[gLast].pos)
        guard let first else { return nil }
        for k in gLast...hFirst where geometry.station(at: run.fixes[k].pos) != first { return nil }
        let mean = (Double(tG) + Double(tH)) / 2
        var best = run.fixes[gLast].tick
        for t in run.fixes[gLast].tick...run.fixes[hFirst].tick
        where abs(Double(ticks[t].tMs) - mean) < abs(Double(ticks[best].tMs) - mean) {
            best = t
        }
        return best
    }

    /// F5 step 3: two consecutive moving fixes of the split range that share no moving
    /// group stay in one leg only when every step between consecutive on fixes from one
    /// to the other is a train step. A split range without moving fixes is one leg.
    private func trainStretches(_ run: Run, index: Int, groups: [MovingGroup], range: (Int, Int)) -> [Leg] {
        let inRange = { (k: Int) in run.fixes[k].tick >= range.0 && run.fixes[k].tick <= range.1 }
        let moving = Array(Set(groups.flatMap(\.fixes).filter(inRange))).sorted()
        guard let firstMoving = moving.first else {
            return [makeLeg(run, index: index, groups: groups, range: range, split: range,
                            onFixes: run.fixes.indices.filter(inRange), moving: [], outer: (true, true))]
        }
        var member: [Int: Set<Int>] = [:]
        for (gi, g) in groups.enumerated() {
            for k in g.fixes { member[k, default: []].insert(gi) }
        }
        var pieces: [[Int]] = []
        var cur = [firstMoving]
        for (a, b) in zip(moving, moving.dropFirst()) {
            // On fixes of a run are consecutive indices, so the steps from a to b are a..<b.
            if member[a, default: []].isDisjoint(with: member[b, default: []]),
               !(a..<b).allSatisfy({ trainStep(run, $0, $0 + 1) }) {
                pieces.append(cur)
                cur = []
            }
            cur.append(b)
        }
        pieces.append(cur)
        return pieces.enumerated().map { i, mv in
            makeLeg(run, index: index, groups: groups, range: (run.fixes[mv[0]].tick, run.fixes[mv[mv.count - 1]].tick),
                    split: range, onFixes: Array(mv[0]...mv[mv.count - 1]), moving: mv,
                    outer: (i == 0, i == pieces.count - 1))
        }
    }

    /// A step between consecutive on fixes that a train makes: at `f4_min_speed_mps` or
    /// more on average, or standing in one station with at most `f4_max_fix_gap_s`
    /// between the two fixes.
    private func trainStep(_ run: Run, _ x: Int, _ y: Int) -> Bool {
        let a = run.fixes[x], b = run.fixes[y]
        let seconds = Double(b.tMs - a.tMs) / 1000
        if abs(b.p - a.p) / seconds >= params.f4MinSpeedMps { return true }
        if seconds > params.f4MaxFixGapS { return false }
        guard let st = geometry.station(at: a.pos) else { return false }
        return st == geometry.station(at: b.pos)
    }

    private func makeLeg(_ run: Run, index: Int, groups: [MovingGroup], range: (Int, Int), split: (Int, Int),
                         onFixes: [Int], moving: [Int], outer: (first: Bool, last: Bool)) -> Leg {
        var outcome = LegOutcome.kept
        var firstDir: Double?, lastDir: Double?
        if let a = moving.first, let b = moving.last {
            firstDir = groups.first(where: { $0.fixes.contains(a) && $0.fixes[$0.fixes.count - 1] != a })?.dir
            lastDir = groups.last(where: { $0.fixes.contains(b) && $0.fixes[0] != b })?.dir
            let peak = moving.map { run.fixes[$0].fix.speedOrZero }.max() ?? 0
            if abs(run.fixes[b].p - run.fixes[a].p) < params.f5MinProgressM {
                outcome = .noProgress
            } else if peak < params.f5MinPeakSpeedMps {
                outcome = .noPeak
            }
        } else {
            outcome = .noProgress
        }
        return Leg(run: index, firstTick: range.0, lastTick: range.1, onFixes: onFixes, moving: moving,
                   splitFirstTick: split.0, splitLastTick: split.1, outerFirst: outer.first, outerLast: outer.last,
                   arrivalGroupDir: lastDir, departureGroupDir: firstDir, outcome: outcome)
    }
}
