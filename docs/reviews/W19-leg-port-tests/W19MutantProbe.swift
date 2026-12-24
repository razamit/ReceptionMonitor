import Foundation
import Testing
@testable import ReceptionPrivacy

/// The review's S2 probe (copy only, goes to Tests/ReceptionPrivacyTests). With W19_MUT set
/// it runs under one switch of `mutants_s2.py`. It writes what it finds to W19_OUT.
///
/// `stationCases` is `F7StationTest` of the Android port in Swift: F6 step 2 with F7, a tick
/// of the leg in F7's station and no extension tick in it. Rides on line a1 between Tel Aviv
/// HaHagana and Ben Gurion Airport (zone 10,554 to 11,413 m), 25 m/s, a fix every 5 s. The
/// expected values are those of the Android test, which the model gives too.
@Suite struct W19MutantProbe {
    static let env = ProcessInfo.processInfo.environment
    static let mutant = env["W19_MUT"] ?? "0"
    static let out = URL(fileURLWithPath: env["W19_OUT"] ?? "/tmp")

    static func write(_ name: String, _ lines: [String]) throws {
        try (lines.joined(separator: "\n") + "\n")
            .write(to: out.appendingPathComponent("mut-\(mutant)-\(name).txt"), atomically: true, encoding: .utf8)
    }

    // MARK: the stored cases and the review's own 360 recordings

    @Test func storedAndGeneratedCases() throws {
        var sets = [("stored", PrivacyCases.fixtureDir)]
        if let own = Self.env["W19_SET"] { sets.append(("set1", URL(fileURLWithPath: own))) }
        let params = try PrivacyCases.params()
        var lines: [String] = []
        var slowest = (id: "", ms: 0.0, ticks: 0)
        for (name, dir) in sets {
            let ids = try PrivacyCases.caseIDs(in: dir)
            let cache = PrivacyCases.GeometryCache(dir: dir)
            var differ = 0, broken = 0
            for id in ids {
                let c = try PrivacyCases.load(id, in: dir)
                let filter = PrivacyFilter(geometry: try cache.geometry(c.geometry), params: params)
                let t0 = Date()
                let result = filter.run(c.recording)
                let ms = Date().timeIntervalSince(t0) * 1000
                if ms > slowest.ms { slowest = (id, ms, c.recording.ticks.count) }
                if let why = PrivacyCases.mismatch(result, c.expected) {
                    differ += 1
                    lines.append("\(name) DIFFERS \(id): \(why.prefix(200))")
                }
                let bad = Properties.invariants(c.recording, result, filter: filter)
                if !bad.isEmpty {
                    broken += 1
                    lines.append("\(name) INVARIANT \(id): \(bad.prefix(2))")
                }
            }
            lines.insert("\(name): \(ids.count) cases, \(differ) differ, \(broken) break an invariant", at: 0)
        }
        lines.append("slowest run: \(slowest.id), \(slowest.ticks) ticks, \(Int(slowest.ms)) ms (debug build, Linux)")
        try Self.write("cases", lines)
    }

    // MARK: F7StationTest in Swift

    struct At {
        let tMs: Double
        let m: Double?
        var line = "a1"
    }

    static func ride(_ from: Double, _ m0: Double, _ m1: Double, _ line: String = "a1") -> [At] {
        let step = m1 > m0 ? 125.0 : -125.0
        return (0...Int((m1 - m0) / step)).map { At(tMs: from + Double($0) * 5000, m: m0 + Double($0) * step, line: line) }
    }

    static func end(_ t: [At]) -> Double { t[t.count - 1].tMs }

    static func missedStop(_ t: [At]) -> [At] {
        t + [At(tMs: end(t) + 5000, m: nil), At(tMs: end(t) + 125_000, m: nil)]
    }

    static func backwards(_ t: [At]) -> [At] {
        t.reversed().map { At(tMs: end(t) - $0.tMs, m: $0.m, line: $0.line) }
    }

    /// Into the airport zone, one last fix back before it, one tick and then a long gap.
    static var backOut: [At] {
        let r = ride(0, 100, 10725)
        return missedStop(r + [At(tMs: end(r) + 5000, m: 10400)])
    }

    /// Through the airport to Tel Aviv, no tick for 10 minutes, then towards the airport again.
    static var loop: [At] {
        let r = ride(0, 16000, 100)
        return missedStop(r + ride(end(r) + 600_000, 13500, 11600))
    }

    /// From Herzliya to the airport, no tick for 15 s from 352 m before its zone, a last fix
    /// back out of it.
    static var farFromTheZone: [At] {
        var r = ride(0, 113600, 120600, "coast")
        r += ride(end(r) + 5000, 113, 5738, "ayalon")
        r += ride(end(r) + 5000, 77, 10202)
        r += ride(end(r) + 15_000, 10577, 10702)
        r.append(At(tMs: end(r) + 5000, m: 10400))
        return missedStop(r)
    }

    static func recording(_ ticks: [At], _ g: TrackGeometry) -> FilterRecording {
        FilterRecording(filterVersion: 1, geomVersion: g.geomVersion, wallMsAtT0: 1_797_919_200_000, ticks: ticks.map { t in
            guard let m = t.m else { return FilterTick(tMs: t.tMs) }
            let p = g.point(TrackPos(line: g.lines.firstIndex { $0.id == t.line }!, m: m))
            return FilterTick(tMs: t.tMs, fix: FilterFix(lat: p.lat, lon: p.lon, accM: 8, fixTMs: t.tMs, speedMps: 25, mock: false))
        })
    }

    static func describe(_ r: FilterResult) -> String {
        let legs = r.legs.map { "\($0.firstTick)-\($0.lastTick) \($0.outcome.rawValue)"
            + ($0.f7Start.map { " f7_start \($0.station)" } ?? "") + ($0.f7End.map { " f7_end \($0.station)" } ?? "") }
        let rides = r.rides.map { "\($0.fromStation) > \($0.toStation) ticks \($0.samples[0].tick)-\($0.samples[$0.samples.count - 1].tick)" }
        return "legs [\(legs.joined(separator: "; "))] rides [\(rides.joined(separator: "; "))]"
    }

    @Test func stationCases() throws {
        let filter = PrivacyFilter(geometry: try TrackGeometry(bundle: .bundled()), params: try PrivacyCases.params())
        let g = filter.geometry
        let air = "ben-gurion-airport", tlv = "tel-aviv-hahagana"
        let cases: [(String, [At], String)] = [
            ("aRideThatSawTheStationIsCutThere", Self.backOut,
             "f7_end \(air), ride \(tlv) > \(air) ticks 4-83"),
            ("theSameForADeparture", Self.backwards(Self.backOut),
             "f7_start \(air), ride \(air) > \(tlv) ticks 5-84"),
            ("aLegFromAndToTheSameStation", Self.loop, "one_station, no ride"),
            ("aLegFromAndToTheSameStationBackwards", Self.backwards(Self.loop), "one_station, no ride"),
            ("theLastStationMovesInwardWhenTheTickBeforeItIsFar", Self.farFromTheZone,
             "f7_end \(air), ride herzliya > \(tlv) ticks 5-99"),
            ("theFirstStationMovesInwardWhenTheTickAfterItIsFar", Self.backwards(Self.farFromTheZone),
             "f7_start \(air), ride \(tlv) > herzliya ticks 90-184"),
        ]
        var lines: [String] = []
        for (name, ticks, want) in cases {
            let r = filter.run(Self.recording(ticks, g))
            let ride = r.rides.first.map { [$0.fromStation, $0.toStation, "\($0.samples[0].tick)", "\($0.samples[$0.samples.count - 1].tick)"] }
            let ok: Bool
            switch name {
            case "aRideThatSawTheStationIsCutThere":
                ok = r.rides.count == 1 && ride == [tlv, air, "4", "83"] && r.legs.count == 1 && r.legs[0].f7End?.station == air
            case "theSameForADeparture":
                ok = r.rides.count == 1 && ride == [air, tlv, "5", "84"] && r.legs.count == 1 && r.legs[0].f7Start?.station == air
            case "theLastStationMovesInwardWhenTheTickBeforeItIsFar":
                ok = r.rides.count == 1 && ride == ["herzliya", tlv, "5", "99"] && r.legs.count == 1 && r.legs[0].f7End?.station == air
            case "theFirstStationMovesInwardWhenTheTickAfterItIsFar":
                ok = r.rides.count == 1 && ride == [tlv, "herzliya", "90", "184"] && r.legs.count == 1 && r.legs[0].f7Start?.station == air
            default:
                ok = r.rides.isEmpty && r.legs.map(\.outcome) == [.oneStation]
            }
            lines.append("\(ok ? "ok  " : "FAIL") \(name) (\(ticks.count) ticks): \(Self.describe(r)) | wanted: \(want)")
        }
        try Self.write("station", lines)
    }
}
