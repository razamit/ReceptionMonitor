import Foundation

/// F5 step 3: cuts the split ranges of one run into train stretches, which hold only what
/// is plausibly the train.
struct TrainStretchCutter: Sendable {
    let params: FilterParams
    let geometry: TrackGeometry
    let run: Run
    let groups: [MovingGroup]
    /// The station zone of each fix of the run.
    let stations: [Int?]
    let classified: ClassifiedTicks

    /// The moving fixes of each stretch of a split range, in order; empty when the range has
    /// no moving fix. Two consecutive moving fixes stay together when they share a moving
    /// group, when every step between consecutive on fixes from one to the other is a train
    /// step, or when the part between them is a track stop.
    func pieces(in range: ClosedRange<Int>) -> [[Int]] {
        let moving = Set(groups.flatMap(\.fixes)).filter { range.contains(run.fixes[$0].tick) }.sorted()
        guard let first = moving.first else { return [] }
        var member: [Int: [Int]] = [:]
        for (i, g) in groups.enumerated() {
            for k in g.fixes { member[k, default: []].append(i) }
        }
        var pieces = [[first]]
        // Milliseconds of track stops in this leg since its last on fix in a station zone.
        var stoppedMs: Int64 = 0
        for (a, b) in zip(moving, moving.dropFirst()) {
            // On fixes of a run are consecutive indices, so the steps from a to b are a..<b.
            if stations[a...b].contains(where: { $0 != nil }) { stoppedMs = 0 }
            let groupsOfA = member[a, default: []], groupsOfB = member[b, default: []]
            let together = !Set(groupsOfA).isDisjoint(with: groupsOfB) || (a..<b).allSatisfy { trainStep($0, $0 + 1) }
            // Train steps come first: they add nothing to the sum, also when the part meets
            // every condition of a track stop.
            if !together {
                let pairMs = run.fixes[b].tMs - run.fixes[a].tMs
                if Double(stoppedMs + pairMs) <= params.f5TrackStopMaxS * 1000,
                   let ending = groupsOfA.max(), let starting = groupsOfB.min(),
                   groups[ending].dir == groups[starting].dir, trackStop(a, b) {
                    stoppedMs += pairMs
                } else {
                    pieces.append([])
                    stoppedMs = 0
                }
            }
            pieces[pieces.count - 1].append(b)
        }
        return pieces
    }

    /// A step between consecutive on fixes that a train makes: at `f4_min_speed_mps` or
    /// more on average, or standing in one station with at most `f4_max_fix_gap_s`
    /// between the two fixes.
    private func trainStep(_ x: Int, _ y: Int) -> Bool {
        let a = run.fixes[x], b = run.fixes[y]
        let seconds = Double(b.tMs - a.tMs) / 1000
        if abs(b.p - a.p) / seconds >= params.f4MinSpeedMps { return true }
        return seconds <= params.f4MaxFixGapS && stations[x] != nil && stations[x] == stations[y]
    }

    /// Track stop (decision 24), without the conditions on time and direction that the
    /// caller checks: the train stops or crawls on open track from moving fix `a` to moving
    /// fix `b`, and the rider stays in sight, on the track and away from every station.
    private func trackStop(_ a: Int, _ b: Int) -> Bool {
        let fixes = run.fixes[a...b]
        // In sight, each step, also a fast one.
        guard zip(fixes, fixes.dropFirst()).allSatisfy({ Double($1.tMs - $0.tMs) <= params.f4MaxFixGapS * 1000 })
        else { return false }
        // Every fix that F1 accepts is on, on a's line and close to a track. `nearest.d` is
        // the F2 distance, to the nearest track also when F8a keeps the fix on a's line.
        let line = run.fixes[a].pos.line
        guard (run.fixes[a].tick...run.fixes[b].tick).allSatisfy({ !classified.usable[$0] || classified.classes[$0].isOn }),
              fixes.allSatisfy({ f in
                  f.pos.line == line
                      && f.nearest.d <= min(params.f5TrackStopDM + f.fix.accM, params.f5TrackStopMaxDM)
              })
        else { return false }
        // No station zone on the part of the line that they cover, ends included.
        let lo = fixes.map(\.pos.m).min()!, hi = fixes.map(\.pos.m).max()!
        return !geometry.stations.contains { s in
            s.zones.contains { $0.line == line && $0.from <= hi && lo <= $0.to }
        }
    }
}
