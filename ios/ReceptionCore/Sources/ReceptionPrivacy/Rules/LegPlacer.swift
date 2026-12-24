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

    /// Nil when the leg touches fewer than two stations (`one_station`).
    func clip(_ placed: [PlacedTick], start: Extension?, end: Extension?) -> Clip? {
        let st = placed.map { geometry.station(at: $0.pos) }
        // Only a real fix or an F7 tick names S1 and Sn; an interpolated tick never does
        // (W04 second fix round). `a` and `b` are still found over every placed tick.
        let touch = placed.indices.map { placed[$0].source == .interpolated ? nil : st[$0] }
        let n = placed.count

        // Start: `a` is the index of the last tick in S1, -1 when none lies in it. F7 only
        // names the station, before every tick of the leg: a tick of the leg in that
        // station still sets the cut, or it would be published inside the end station.
        guard var s1 = touchedByF7(start, outermost: start?.ticks.first) ?? touch.lazy.compactMap({ $0 }).first
        else { return nil }
        var a = st.lastIndex(of: s1) ?? -1
        while true {
            guard a + 1 < n else { return nil }
            if geometry.distance(from: placed[a + 1].pos, toStation: s1) <= params.f6MaxOvershootM { break }
            guard let next = touch[(a + 1)...].lazy.compactMap({ $0 }).first else { return nil }
            s1 = next
            a = st.lastIndex(of: s1) ?? -1
        }

        // End: `b` is the index of the first tick after `a` in Sn, n when none lies in it.
        // F7 names Sn after every tick of the leg.
        let firstAfterA = { (s: Int) in st[(a + 1)...].firstIndex(of: s) ?? n }
        guard var sn = touchedByF7(end, outermost: end?.ticks.last)
            ?? touch[(a + 1)...].reversed().lazy.compactMap({ $0 }).first
        else { return nil }
        var b = firstAfterA(sn)
        while true {
            guard b - 1 > a else { return nil }
            if geometry.distance(from: placed[b - 1].pos, toStation: sn) <= params.f6MaxOvershootM { break }
            guard let next = touch[(a + 1)..<b].reversed().lazy.compactMap({ $0 }).first else { return nil }
            sn = next
            b = firstAfterA(sn)
        }
        guard s1 != sn else { return nil }
        return Clip(from: s1, to: sn, kept: (a + 1)..<b)
    }

    /// The station an applied F7 names: none of its extension ticks lies in the station (one
    /// that does touches it by itself), and the outermost of them is at most
    /// `f6_max_overshoot_m` from the station's zone. Otherwise nil, and F6 runs as if F7 had
    /// not set the station.
    private func touchedByF7(_ ext: Extension?, outermost: (tick: Int, pos: TrackPos)?) -> Int? {
        guard let ext, let outermost,
              !ext.ticks.contains(where: { geometry.station(at: $0.pos) == ext.station }),
              geometry.distance(from: outermost.pos, toStation: ext.station) <= params.f6MaxOvershootM
        else { return nil }
        return ext.station
    }
}
