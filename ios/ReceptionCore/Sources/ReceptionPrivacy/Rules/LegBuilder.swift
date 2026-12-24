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
    func legs(_ run: Run, index: Int, groups: [MovingGroup], classified: ClassifiedTicks) -> [Leg] {
        // F6 zone of every fix of the run: rule 2 and step 3 ask for it again and again.
        let stations = run.fixes.map { geometry.station(at: $0.pos) }
        let splits = zip(groups, groups.dropFirst()).compactMap { g, h in
            split(run, g, h, stations: stations, ticks: classified.ticks)
        }
        // At most one split per pair, from the end of the pair's first group to before the
        // last fix of its second, so the splits rise and lie before the run's last fix.
        var ranges: [ClosedRange<Int>] = []
        var start = run.firstTick
        for s in splits where s >= start && s < run.lastTick {
            ranges.append(start...s)
            start = s + 1
        }
        ranges.append(start...run.lastTick)
        let cutter = TrainStretchCutter(params: params, geometry: geometry, run: run, groups: groups,
                                        stations: stations, classified: classified)
        return ranges.flatMap { range -> [Leg] in
            let pieces = cutter.pieces(in: range)
            guard !pieces.isEmpty else {
                // No moving fix: one leg over the whole split range.
                return [makeLeg(run, index: index, groups: groups, range: range, split: range,
                                onFixes: run.fixes.indices.filter { range.contains(run.fixes[$0].tick) },
                                moving: [], outer: (true, true))]
            }
            return pieces.enumerated().map { i, moving in
                let first = moving[0], last = moving[moving.count - 1]
                return makeLeg(run, index: index, groups: groups, range: run.fixes[first].tick...run.fixes[last].tick,
                               split: range, onFixes: Array(first...last), moving: moving,
                               outer: (i == 0, i == pieces.count - 1))
            }
        }
    }

    /// The split tick between two consecutive moving groups, if any.
    private func split(_ run: Run, _ g: MovingGroup, _ h: MovingGroup, stations: [Int?], ticks: [Tick]) -> Int? {
        g.dir != h.dir ? reversal(run, g, h) : stationStop(run, g, h, stations: stations, ticks: ticks)
    }

    /// F5 rule 1: the on fix farthest along in G's direction, the earliest on a tie. When it
    /// is one of H's and not of G's, the turn had no fix (an underground terminus) and the
    /// fix belongs to the way back: the tick before it. Never before G's last fix: with a
    /// tie inside G that fix would start the way back, and step 3 could join it to H over a
    /// stay of any length.
    private func reversal(_ run: Run, _ g: MovingGroup, _ h: MovingGroup) -> Int {
        let gLast = g.fixes[g.fixes.count - 1]
        var best = g.fixes[0]
        for k in g.fixes[0]...h.fixes[h.fixes.count - 1] where run.fixes[k].p * g.dir > run.fixes[best].p * g.dir {
            best = k
        }
        let turnHadNoFix = h.fixes.contains(best) && !g.fixes.contains(best)
        return max(run.fixes[best].tick - (turnHadNoFix ? 1 : 0), run.fixes[gLast].tick)
    }

    /// F5 rule 2: among the on fixes from G's last to H's first, a station whose first and
    /// last fix lie more than `f5_station_stop_split_s` apart splits at the tick nearest to
    /// their middle. Where G's last and H's first lie and what lies between does not matter.
    /// The station met first wins. Whole milliseconds, nothing rounded.
    private func stationStop(_ run: Run, _ g: MovingGroup, _ h: MovingGroup, stations: [Int?], ticks: [Tick]) -> Int? {
        var spans: [(station: Int, first: Int, last: Int)] = []
        for k in g.fixes[g.fixes.count - 1]...h.fixes[0] {
            guard let s = stations[k] else { continue }
            if let i = spans.firstIndex(where: { $0.station == s }) {
                spans[i].last = k
            } else {
                spans.append((s, k, k))
            }
        }
        guard let stay = spans.first(where: {
            Double(run.fixes[$0.last].tMs - run.fixes[$0.first].tMs) > params.f5StationStopSplitS * 1000
        }) else { return nil }
        let s1 = run.fixes[stay.first], s2 = run.fixes[stay.last]
        // `min(by:)` keeps the earliest of equals.
        return (s1.tick...s2.tick).min { x, y in
            abs(2 * ticks[x].tMs - (s1.tMs + s2.tMs)) < abs(2 * ticks[y].tMs - (s1.tMs + s2.tMs))
        }
    }

    private func makeLeg(_ run: Run, index: Int, groups: [MovingGroup], range: ClosedRange<Int>, split: ClosedRange<Int>,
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
        return Leg(run: index, firstTick: range.lowerBound, lastTick: range.upperBound, onFixes: onFixes, moving: moving,
                   splitFirstTick: split.lowerBound, splitLastTick: split.upperBound, outerFirst: outer.first, outerLast: outer.last,
                   arrivalGroupDir: lastDir, departureGroupDir: firstDir, outcome: outcome)
    }
}
