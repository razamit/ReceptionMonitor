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
        /// The cut as ticks, as SPEC F6 names them: `a` is the last tick in S1 (or the
        /// tick before F7's first extension tick), `b` the first tick in Sn (or the tick
        /// after F7's last one). Only NI-4 uses them.
        let aTick: Int
        let bTick: Int
    }

    func clip(_ placed: [PlacedTick], start: Extension?, end: Extension?) -> Clip? {
        guard !placed.isEmpty else { return nil }
        let st = placed.map { geometry.station(at: $0.pos) }
        // Only a real fix or an F7 tick names S1 and Sn; an interpolated tick never does
        // (W04 second fix round). `a` and `b` are still found over every placed tick.
        let touch = placed.indices.map { placed[$0].source == .interpolated ? nil : st[$0] }
        let n = placed.count

        // Start: S1 and a (index of the last tick in S1; -1 is "before the first tick").
        // F7 sets S1 only when no extension tick lies in its station and the first
        // extension tick is at most f6_max_overshoot_m past that station's zone (W04 fix
        // round); otherwise this step runs as if F7 had not set the station.
        var s1: Int
        var a: Int
        var startByF7 = false
        if let start, let firstExt = extensionIndex(placed, st, start, outermost: .first) {
            s1 = start.station
            a = firstExt - 1
            startByF7 = true
        } else {
            guard let j = touch.firstIndex(where: { $0 != nil }), let s = touch[j] else { return nil }
            s1 = s
            a = st.lastIndex(of: s)!
            while true {
                guard a + 1 < n else { return nil }
                if geometry.distance(from: placed[a + 1].pos, toStation: s1) <= params.f6MaxOvershootM { break }
                guard let j = ((a + 1)..<n).first(where: { touch[$0] != nil }), let s = touch[j] else { return nil }
                s1 = s
                a = st.lastIndex(of: s)!
            }
        }

        // End: Sn and b (index of the first tick in Sn after a; n is "after the last tick").
        var sn: Int
        var b: Int
        var endByF7 = false
        if let end, let lastExt = extensionIndex(placed, st, end, outermost: .last) {
            sn = end.station
            b = lastExt + 1
            endByF7 = true
        } else {
            guard let j = ((a + 1)..<n).last(where: { touch[$0] != nil }), let s = touch[j] else { return nil }
            sn = s
            b = ((a + 1)..<n).first(where: { st[$0] == s })!
            while true {
                guard b - 1 > a else { return nil }
                if geometry.distance(from: placed[b - 1].pos, toStation: sn) <= params.f6MaxOvershootM { break }
                guard let j = ((a + 1)..<b).last(where: { touch[$0] != nil }), let s = touch[j] else { return nil }
                sn = s
                b = ((a + 1)..<n).first(where: { st[$0] == s })!
            }
        }
        guard s1 != sn, a + 1 < b else { return nil }
        let aTick = startByF7 ? placed[a + 1].tick - 1 : placed[a].tick
        let bTick = endByF7 ? placed[b - 1].tick + 1 : placed[b].tick
        return Clip(from: s1, to: sn, kept: (a + 1)..<b, aTick: aTick, bTick: bTick)
    }

    private enum Outermost { case first, last }

    /// The placed index of the extension's outermost tick when F7 may set the station:
    /// none of its extension ticks lies in the station, and that tick is at most
    /// f6_max_overshoot_m from the station's zone.
    private func extensionIndex(_ placed: [PlacedTick], _ st: [Int?], _ ext: Extension, outermost: Outermost) -> Int? {
        let extTicks = Set(ext.ticks.map(\.tick))
        let indices = placed.indices.filter { placed[$0].source == .extrapolated && extTicks.contains(placed[$0].tick) }
        guard !indices.contains(where: { st[$0] == ext.station }),
              let i = outermost == .first ? indices.first : indices.last,
              geometry.distance(from: placed[i].pos, toStation: ext.station) <= params.f6MaxOvershootM
        else { return nil }
        return i
    }
}
