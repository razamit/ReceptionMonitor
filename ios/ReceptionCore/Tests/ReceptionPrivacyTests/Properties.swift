import Foundation
@testable import ReceptionPrivacy

/// The invariants of SPEC.md section 5 (7 to 9 are in `RideShape.swift`), checked on this filter's own output, and the
/// non-interference replacements NI-1 to NI-3. These are properties of the result, not
/// a second filter: they use the filter's classifier only to pick which ticks to change.
enum Properties {
    /// Invariants 1 to 5 and 7 to 9; returns the failures.
    static func invariants(_ rec: FilterRecording, _ result: FilterResult, filter: PrivacyFilter) -> [String] {
        guard result.status == .ok else { return result.rides.isEmpty && result.legs.isEmpty ? [] : ["error with output"] }
        let g = filter.geometry
        var bad: [String] = []
        var seen = Set<Int>()
        let kept = result.legs.filter { $0.outcome == .kept }
        if kept.count != result.rides.count { bad.append("rides \(result.rides.count) kept legs \(kept.count)") }
        for (ride, leg) in zip(result.rides, kept) {
            let ticks = ride.samples.map(\.tick)
            // 1: ticks of the recording, rising, never in two rides.
            if ticks != Array(Set(ticks)).sorted() || !ticks.allSatisfy({ $0 >= 0 && $0 < rec.ticks.count }) {
                bad.append("ticks not rising or outside the recording")
            }
            if !seen.isDisjoint(with: ticks) { bad.append("tick in two rides") }
            seen.formUnion(ticks)
            // 2: within 1 m of the centerline.
            for s in ride.samples {
                let d = g.nearest(lat: s.lat, lon: s.lon).d
                if d > 1 { bad.append("sample \(s.tick) \(d) m off track") }
            }
            // 3: the server's C3.
            if ride.fromStation == ride.toStation { bad.append("same station") }
            for (s, st) in [(ride.samples[0], ride.fromStation), (ride.samples[ride.samples.count - 1], ride.toStation)] {
                guard let line = g.lines.firstIndex(where: { $0.id == s.line }),
                      let station = g.stations.firstIndex(where: { $0.id == st })
                else { bad.append("unknown line or station"); continue }
                let dz = g.distance(from: TrackPos(line: line, m: s.m), toStation: station)
                if dz > filter.params.f6MaxOvershootM + 0.01 { bad.append("end \(s.tick) \(dz) m from \(st)") }
            }
            // 4: inside the leg's range, or an F7 extension on the matching side.
            for s in ride.samples {
                let inside = s.tick >= leg.firstTick && s.tick <= leg.lastTick
                switch s.locSource {
                case .gps, .interpolated:
                    if !inside { bad.append("sample \(s.tick) outside leg \(leg.firstTick)-\(leg.lastTick)") }
                case .extrapolated:
                    // A departure stretch can lie inside the core range too: a leg that starts
                    // after a reversal split in a tunnel begins with no-fix ticks.
                    let ok = (s.tick > leg.lastTick && leg.f7End != nil) || (s.tick < leg.firstTick && leg.f7Start != nil)
                        || (inside && (leg.f7Start != nil || leg.f7End != nil))
                    if !ok { bad.append("extension sample \(s.tick) without F7") }
                }
            }
        }
        // 7 to 9.
        for ride in result.rides { bad += rideShape(rec, ride, filter: filter) }
        // 5: no moving group, no ride.
        if !result.rides.isEmpty, case let .success(checked) = check(rec, filter) {
            let classes = TickClassifier(params: filter.params, geometry: g).classify(checked.ticks)
            let runs = try! RunBuilder(params: filter.params, geometry: g).runs(ticks: checked.ticks, classes: classes)
            let builder = LegBuilder(params: filter.params, geometry: g)
            if runs.allSatisfy({ builder.groups($0).isEmpty }) { bad.append("ride without a moving group") }
        }
        return bad
    }

    static func check(_ rec: FilterRecording, _ filter: PrivacyFilter) -> Result<CheckedRecording, FilterError> {
        TickClassifier.check(rec, geometry: filter.geometry, params: filter.params,
                             builtFilterVersion: PrivacyFilter.builtFilterVersion)
    }

    /// Per tick: whether F1 accepts its fix, and its F2 class.
    static func verdicts(_ rec: FilterRecording, _ filter: PrivacyFilter) -> (f1: [Bool], classes: [TickClass])? {
        guard case let .success(checked) = check(rec, filter) else { return nil }
        let classifier = TickClassifier(params: filter.params, geometry: filter.geometry)
        var last: Double?
        var f1: [Bool] = []
        for t in checked.ticks {
            if let fix = t.fix, classifier.usable(fix, tick: t, lastUsedFixT: last) {
                f1.append(true)
                last = fix.fixTMs
            } else {
                f1.append(false)
            }
        }
        return (f1, classifier.classify(checked.ticks))
    }

    /// NI-1's protected window: every run that yields a kept leg, with the no-fix ticks
    /// right before and after it.
    static func protectedWindow(_ rec: FilterRecording, _ result: FilterResult, _ filter: PrivacyFilter,
                                classes: [TickClass]) -> Set<Int> {
        guard case let .success(checked) = check(rec, filter) else { return [] }
        let runs = try! RunBuilder(params: filter.params, geometry: filter.geometry).runs(ticks: checked.ticks, classes: classes)
        let kept = result.legs.filter { $0.outcome == .kept }
        var window = Set<Int>()
        for run in runs {
            var lo = run.firstTick, hi = run.lastTick
            guard kept.contains(where: { lo <= $0.firstTick && $0.lastTick <= hi }) else { continue }
            while lo > 0, classes[lo - 1] == .noFix { lo -= 1 }
            while hi + 1 < classes.count, classes[hi + 1] == .noFix { hi += 1 }
            window.formUnion(lo...hi)
        }
        return window
    }

    /// A point near (lat, lon) that F2 classes off for this accuracy.
    static func offPoint(_ filter: PrivacyFilter, lat: Double, lon: Double, acc: Double) -> (Double, Double)? {
        let classifier = TickClassifier(params: filter.params, geometry: filter.geometry)
        let kx = 111_320 * cos(lat * Double.pi / 180)
        for km in [3.0, -3, 6, -6, 12, -12, 25, -25, 40, -40] {
            let lon2 = lon + km * 1000 / kx
            let probe = Fix(lat: lat, lon: lon2, accM: acc, fixTMs: 0, speed: nil, mock: false)
            if classifier.corridor(probe) == .off { return (lat, lon2) }
        }
        return nil
    }

    /// NI-1: outside the window, every fix F1 accepts goes to an off position, and the
    /// fixes F1 rejects change place. `t_ms`, `fix_t_ms`, `mock` and the F1 verdict stay.
    static func ni1<R: RandomNumberGenerator>(_ rec: FilterRecording, _ result: FilterResult, _ filter: PrivacyFilter,
                                              rng: inout R) -> FilterRecording? {
        guard let v = verdicts(rec, filter) else { return nil }
        let window = protectedWindow(rec, result, filter, classes: v.classes)
        var out = rec
        for i in out.ticks.indices where !window.contains(i) {
            guard var fx = out.ticks[i].fix, let lat = fx.lat, let lon = fx.lon else { continue }
            if v.f1[i] {
                let acc = Double.random(in: 3...40, using: &rng)
                guard let p = offPoint(filter, lat: lat + Double.random(in: -0.01...0.01, using: &rng), lon: lon, acc: acc)
                else { return nil }
                fx.lat = p.0
                fx.lon = p.1
                fx.accM = acc
                fx.speedMps = Double.random(in: 0...30, using: &rng)
            } else {
                fx.lat = lat + Double.random(in: -0.01...0.01, using: &rng)
                fx.speedMps = Double.random(in: 0...40, using: &rng)
            }
            out.ticks[i].fix = fx
        }
        return out
    }

    /// NI-2: every off fix moves to another off position (accuracy at most 50 m).
    static func ni2<R: RandomNumberGenerator>(_ rec: FilterRecording, _ filter: PrivacyFilter, rng: inout R) -> FilterRecording? {
        guard let v = verdicts(rec, filter) else { return nil }
        var out = rec
        for i in out.ticks.indices where v.classes[i] == .off {
            guard var fx = out.ticks[i].fix, let lat = fx.lat, let lon = fx.lon else { continue }
            let acc = Double.random(in: 1...50, using: &rng)
            guard let p = offPoint(filter, lat: lat + Double.random(in: -0.005...0.005, using: &rng), lon: lon, acc: acc)
            else { return nil }
            fx.lat = p.0
            fx.lon = p.1
            fx.accM = acc
            out.ticks[i].fix = fx
        }
        return out
    }

    /// NI-3: every fix F1 rejects is removed or replaced by other rejected content.
    static func ni3<R: RandomNumberGenerator>(_ rec: FilterRecording, _ filter: PrivacyFilter, rng: inout R) -> FilterRecording? {
        guard let v = verdicts(rec, filter) else { return nil }
        var out = rec
        for i in out.ticks.indices where !v.f1[i] {
            guard var fx = out.ticks[i].fix, let lat = fx.lat else { continue }
            if Bool.random(using: &rng) {
                out.ticks[i].fix = nil
            } else {
                fx.lat = lat + Double.random(in: -0.02...0.02, using: &rng)
                fx.mock = true
                out.ticks[i].fix = fx
            }
        }
        return out
    }
}

/// A seeded generator for the replacements (SplitMix64).
struct SeededGenerator: RandomNumberGenerator {
    var state: UInt64

    mutating func next() -> UInt64 {
        state &+= 0x9E37_79B9_7F4A_7C15
        var z = state
        z = (z ^ (z >> 30)) &* 0xBF58_476D_1CE4_E5B9
        z = (z ^ (z >> 27)) &* 0x94D0_49BB_1331_11EB
        return z ^ (z >> 31)
    }
}
