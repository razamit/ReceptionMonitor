import Foundation
@testable import ReceptionPrivacy

/// Invariants 7 to 9 of SPEC.md section 5: how a ride moves and where it ends, from its
/// samples alone.
extension Properties {
    /// `server_checks.c7_max_slow_stretch_s`. The filter does not use it, so it is not one of
    /// its parameters.
    static let maxSlowStretchS: Int = {
        let data = try! Data(contentsOf: PrivacyCases.repoRoot.appendingPathComponent("schema/params.json"))
        let params = try! PrivacyCases.parse(data) as! [String: Any]
        return (params["server_checks"] as! [String: Any])["c7_max_slow_stretch_s"] as! Int
    }()

    static func rideShape(_ rec: FilterRecording, _ ride: FilteredRide, filter: PrivacyFilter) -> [String] {
        let positions = ride.samples.map { s in
            TrackPos(line: filter.geometry.lines.firstIndex { $0.id == s.line }!, m: s.m)
        }
        var bad: [String] = []
        let slow = slowStretchS(ride.samples, positions, filter: filter)
        if slow > maxSlowStretchS { bad.append("slow stretch of \(slow) s without a fast fix outside the stations") }
        // Both runs from F outward: F is the gps sample next to the extrapolated ones.
        let kinds = ride.samples.map { $0.locSource == .extrapolated }
        if let f = kinds.firstIndex(of: false), let g = kinds.lastIndex(of: false) {
            bad += extensionSteps(rec, ride.samples, positions, run: (0...f).reversed(), filter: filter)
            bad += extensionSteps(rec, ride.samples, positions, run: Array(g..<ride.samples.count), filter: filter)
        }
        let inside = inOwnEndZone(ride, positions, filter: filter)
        if let first = inside.first {
            bad.append("\(inside.count) samples in the zone of the ride's own end station, first tick \(first)")
        }
        return bad
    }

    /// Invariant 9: the ticks of a ride placed in a zone of its own `from_station` or
    /// `to_station`. 0.01 m to spare at the zone ends, for the rounding of `m`.
    static func inOwnEndZone(_ ride: FilteredRide, _ positions: [TrackPos], filter: PrivacyFilter) -> [Int] {
        let zones = filter.geometry.stations
            .filter { $0.id == ride.fromStation || $0.id == ride.toStation }.flatMap(\.zones)
        return zip(ride.samples, positions).filter { _, p in
            zones.contains { $0.line == p.line && $0.from + 0.01 < p.m && p.m < $0.to - 0.01 }
        }.map(\.0.tick)
    }

    /// Invariant 7: the longest run of consecutive steps, in seconds, that advance slower
    /// than `f4_min_speed_mps` with both samples outside every station zone. A `gps` sample
    /// with that speed or more ends a run, and the next one can start at it.
    static func slowStretchS(_ samples: [FilteredSample], _ positions: [TrackPos], filter: PrivacyFilter) -> Int {
        let g = filter.geometry, minSpeed = filter.params.f4MinSpeedMps
        let outside = positions.map { g.station(at: $0) == nil }
        var longest = 0
        var start: Int?
        for i in samples.indices.dropFirst() {
            let seconds = samples[i].tOffsetS - samples[i - 1].tOffsetS
            let moved = g.graph.step(from: positions[i - 1], to: positions[i])!.length
            if moved < minSpeed * Double(seconds), outside[i - 1], outside[i] {
                let from = start ?? samples[i - 1].tOffsetS
                start = from
                longest = max(longest, samples[i].tOffsetS - from)
            } else {
                start = nil
            }
            if samples[i].locSource == .gps, samples[i].speedMps ?? 0 >= minSpeed { start = nil }
        }
        return longest
    }

    /// Invariant 8 for one F7 run, sample indices from F outward: no step is faster than
    /// `f7_max_fit_speed_mps`, or than the fastest fix of the recording when that is more,
    /// and the distance from F never shrinks (0.05 m to spare for the rounding of `m`).
    private static func extensionSteps(_ rec: FilterRecording, _ samples: [FilteredSample], _ positions: [TrackPos],
                                       run: [Int], filter: PrivacyFilter) -> [String] {
        guard run.count > 1 else { return [] }
        let graph = filter.geometry.graph
        let top = max(filter.params.f7MaxFitSpeedMps, rec.ticks.compactMap { $0.fix?.speedMps }.max() ?? 0)
        var bad: [String] = []
        var far = 0.0
        for (x, y) in zip(run, run.dropFirst()) {
            let seconds = abs(rec.ticks[samples[y].tick].tMs! - rec.ticks[samples[x].tick].tMs!) / 1000
            let moved = graph.step(from: positions[x], to: positions[y])!.length
            if moved > top * seconds + 0.05 { bad.append("F7 step to \(samples[y].tick) at \(moved / seconds) m/s") }
            let fromF = graph.step(from: positions[run[0]], to: positions[y])!.length
            if fromF < far - 0.05 { bad.append("F7 goes back \(far - fromF) m at \(samples[y].tick)") }
            far = max(far, fromF)
        }
        return bad
    }
}
