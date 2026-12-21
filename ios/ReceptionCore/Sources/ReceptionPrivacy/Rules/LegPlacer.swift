import Foundation
import ReceptionModel

/// A tick of a leg with its point on the centerline (F8).
struct PlacedTick: Sendable {
    let tick: Int
    let pos: TrackPos
    let source: LocSource
    /// The on fix of a `gps` tick, with its F2 distance.
    let fix: RunFix?
}

/// F8: positions for every tick of a leg; ticks that get none are dropped.
struct LegPlacer: Sendable {
    func place(_ leg: Leg, run: Run, ticks: [Tick], start: Extension?, end: Extension?) -> [PlacedTick] {
        var out: [PlacedTick] = []
        for e in start?.ticks ?? [] { out.append(PlacedTick(tick: e.tick, pos: e.pos, source: .extrapolated, fix: nil)) }
        for (n, k) in leg.onFixes.enumerated() {
            let f = run.fixes[k]
            out.append(PlacedTick(tick: f.tick, pos: f.pos, source: .gps, fix: f))
            guard n + 1 < leg.onFixes.count else { continue }
            let next = run.fixes[leg.onFixes[n + 1]]
            // Consecutive on fixes of a leg are consecutive in the run: the step is stored.
            let step = run.steps[leg.onFixes[n + 1]]
            let span = Double(next.tMs - f.tMs)
            for t in (f.tick + 1)..<next.tick {
                let frac = Double(ticks[t].tMs - f.tMs) / span
                out.append(PlacedTick(tick: t, pos: step.position(at: frac * step.length, start: f.pos),
                                      source: .interpolated, fix: nil))
            }
        }
        for e in end?.ticks ?? [] { out.append(PlacedTick(tick: e.tick, pos: e.pos, source: .extrapolated, fix: nil)) }
        return out.sorted { $0.tick < $1.tick }
    }
}

/// F6: keeps the ticks strictly between the first and the last station zone of a leg.
struct StationClipper: Sendable {
    let params: FilterParams
    let geometry: TrackGeometry

    struct Clip {
        let from: Int
        let to: Int
        /// Index range into the placed ticks.
        let kept: Range<Int>
    }

    func clip(_ placed: [PlacedTick], start: Extension?, end: Extension?) -> Clip? {
        guard !placed.isEmpty else { return nil }
        let st = placed.map { geometry.station(at: $0.pos) }
        let n = placed.count

        // Start: S1 and a (index of the last tick in S1; -1 is "before the first tick").
        var s1: Int
        var a: Int
        if let start, !st.contains(start.station),
           let firstExt = placed.firstIndex(where: { $0.tick == start.ticks[0].tick }) {
            s1 = start.station
            a = firstExt - 1
        } else {
            guard let j = st.firstIndex(where: { $0 != nil }), let s = st[j] else { return nil }
            s1 = s
            a = st.lastIndex(of: s)!
        }
        while true {
            guard a + 1 < n else { return nil }
            if geometry.distance(from: placed[a + 1].pos, toStation: s1) <= params.f6MaxOvershootM { break }
            guard let j = ((a + 1)..<n).first(where: { st[$0] != nil }), let s = st[j] else { return nil }
            s1 = s
            a = st.lastIndex(of: s)!
        }

        // End: Sn and b (index of the first tick in Sn after a; n is "after the last tick").
        var sn: Int
        var b: Int
        if let end, !st.contains(end.station),
           let lastExt = placed.lastIndex(where: { $0.tick == end.ticks[end.ticks.count - 1].tick }) {
            sn = end.station
            b = lastExt + 1
        } else {
            guard let j = ((a + 1)..<n).last(where: { st[$0] != nil }), let s = st[j] else { return nil }
            sn = s
            b = ((a + 1)..<n).first(where: { st[$0] == s })!
        }
        while true {
            guard b - 1 > a else { return nil }
            if geometry.distance(from: placed[b - 1].pos, toStation: sn) <= params.f6MaxOvershootM { break }
            guard let j = ((a + 1)..<b).last(where: { st[$0] != nil }), let s = st[j] else { return nil }
            sn = s
            b = ((a + 1)..<n).first(where: { st[$0] == s })!
        }
        guard s1 != sn, a + 1 < b else { return nil }
        return Clip(from: s1, to: sn, kept: (a + 1)..<b)
    }
}
