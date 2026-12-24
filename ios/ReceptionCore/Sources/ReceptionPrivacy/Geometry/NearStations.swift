import Foundation

/// The stations *near* an F7 target (SPEC.md F7 step 2, "Station before the target"),
/// computed once per geometry and reach limits.
final class NearStationCache: @unchecked Sendable {
    private let lock = NSLock()
    private var cache: [String: Set<Int>] = [:]

    func value(_ key: String, compute: () -> Set<Int>) -> Set<Int> {
        lock.lock()
        defer { lock.unlock() }
        if let known = cache[key] { return known }
        let made = compute()
        cache[key] = made
        return made
    }
}

extension TrackGeometry {
    /// Stations other than `target` with a zone end from which the shortest graph path
    /// to one of the target's `(line, m)` is at most `maxTrackM` long with at most
    /// `maxOpenM` open (length minus the tunnel ranges it covers). Every zone counts,
    /// carried ones too.
    func nearStations(to target: Int, maxTrackM: Double, maxOpenM: Double) -> Set<Int> {
        nearCache.value("\(target):\(maxTrackM):\(maxOpenM)") {
            let goals = stations[target].zones.map { TrackPos(line: $0.line, m: $0.m) }
            var out = Set<Int>()
            for (i, s) in stations.enumerated() where i != target {
                search: for z in s.zones {
                    for end in [z.from, z.to] {
                        for goal in goals {
                            guard let step = graph.path(from: TrackPos(line: z.line, m: end), to: goal, heading: nil)
                            else { continue }
                            if withinReach(step, maxTrackM: maxTrackM, maxOpenM: maxOpenM) {
                                out.insert(i)
                                break search
                            }
                        }
                    }
                }
            }
            return out
        }
    }

    /// F7 reach: at most `maxTrackM` long and at most `maxOpenM` of it open. The tunnel lengths
    /// go into one running sum, the stretches in travel order and each line's ranges in bundle
    /// order: a sum per stretch first can differ in the last bit.
    func withinReach(_ step: Step, maxTrackM: Double, maxOpenM: Double) -> Bool {
        let tunnel = step.stretches
            .flatMap { tunnelLengths(line: $0.line, from: $0.from, to: $0.to) }
            .reduce(0, +)
        return step.length <= maxTrackM && step.length - tunnel <= maxOpenM
    }
}
