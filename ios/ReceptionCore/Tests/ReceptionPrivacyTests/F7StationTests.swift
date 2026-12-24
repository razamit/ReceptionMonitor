import Foundation
import Testing
@testable import ReceptionPrivacy

/// F6 step 2 with F7: a tick of the leg lies in F7's station, but no extension tick does (the
/// phone missed the ticks before the stop). F7 touches the station all the same, so it is S1 or
/// Sn, and the ride is cut at the leg's own tick in it. When the tick beside the cut is over
/// 300 m from that station, S1 or Sn moves inward, whoever named it.
///
/// Rides on line a1 between Tel Aviv HaHagana (its start) and Ben Gurion Airport (zone 10,554 to
/// 11,413 m), 25 m/s, a fix every 5 s. The expected rides are those of the Python model.
@Suite struct F7StationTests {
    static let airport = "ben-gurion-airport", hahagana = "tel-aviv-hahagana"

    @Test func aRideThatSawTheStationIsCutThere() throws {
        let got = try Self.filter(Self.backOut)
        #expect(got.rides.map(Summary.init) == [Summary(Self.hahagana, Self.airport, 4, 83)])
        #expect(got.legs.map { $0.f7End?.station } == [Self.airport])
    }

    @Test func theSameForADeparture() throws {
        let got = try Self.filter(Self.backwards(Self.backOut))
        #expect(got.rides.map(Summary.init) == [Summary(Self.airport, Self.hahagana, 5, 84)])
        #expect(got.legs.map { $0.f7Start?.station } == [Self.airport])
    }

    @Test func aLegFromAndToTheSameStationIsNotPublished() throws {
        let got = try Self.filter(Self.loop)
        #expect(got.legs.map(\.outcome) == [.oneStation])
        #expect(got.rides.isEmpty)
    }

    @Test func theSameLegBackwardsIsNotPublished() throws {
        let got = try Self.filter(Self.backwards(Self.loop))
        #expect(got.legs.map(\.outcome) == [.oneStation])
        #expect(got.rides.isEmpty)
    }

    @Test func theLastStationMovesInwardWhenTheTickBeforeItIsFar() throws {
        let got = try Self.filter(Self.farFromTheZone)
        #expect(got.rides.map(Summary.init) == [Summary("herzliya", Self.hahagana, 5, 99)])
        #expect(got.legs.map { $0.f7End?.station } == [Self.airport])
    }

    @Test func theFirstStationMovesInwardWhenTheTickAfterItIsFar() throws {
        let got = try Self.filter(Self.backwards(Self.farFromTheZone))
        #expect(got.rides.map(Summary.init) == [Summary(Self.hahagana, "herzliya", 90, 184)])
        #expect(got.legs.map { $0.f7Start?.station } == [Self.airport])
    }

    // MARK: the recordings

    /// A tick at `tMs` with a fix at `m` on `line`, or without one.
    struct At {
        let tMs: Double
        let m: Double?
        var line = "a1"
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

    /// From Herzliya to the airport, no tick for 15 s from 352 m before its zone, a last fix back
    /// out of it. Stored as `e-stationclip-far-before-the-zone-arrive` too.
    static var farFromTheZone: [At] {
        var r = ride(0, 113600, 120600, "coast")
        r += ride(end(r) + 5000, 113, 5738, "ayalon")
        r += ride(end(r) + 5000, 77, 10202)
        r += ride(end(r) + 15_000, 10577, 10702)
        r.append(At(tMs: end(r) + 5000, m: 10400))
        return missedStop(r)
    }

    static func ride(_ from: Double, _ m0: Double, _ m1: Double, _ line: String = "a1") -> [At] {
        let step = m1 > m0 ? 125.0 : -125.0
        return (0...Int((m1 - m0) / step)).map {
            At(tMs: from + Double($0) * 5000, m: m0 + Double($0) * step, line: line)
        }
    }

    static func end(_ ticks: [At]) -> Double { ticks[ticks.count - 1].tMs }

    static func missedStop(_ ticks: [At]) -> [At] {
        ticks + [At(tMs: end(ticks) + 5000, m: nil), At(tMs: end(ticks) + 125_000, m: nil)]
    }

    static func backwards(_ ticks: [At]) -> [At] {
        ticks.reversed().map { At(tMs: end(ticks) - $0.tMs, m: $0.m, line: $0.line) }
    }

    // MARK: running them

    /// The stations of a ride and the ticks of its first and last sample.
    struct Summary: Equatable {
        let from: String, to: String
        let first: Int?, last: Int?

        init(_ from: String, _ to: String, _ first: Int, _ last: Int) {
            (self.from, self.to, self.first, self.last) = (from, to, first, last)
        }

        init(_ ride: FilteredRide) {
            (from, to) = (ride.fromStation, ride.toStation)
            (first, last) = (ride.samples.first?.tick, ride.samples.last?.tick)
        }
    }

    static func filter(_ ticks: [At]) throws -> FilterResult {
        let geometry = try TrackGeometry(bundle: .bundled())
        let filter = PrivacyFilter(geometry: geometry, params: try PrivacyCases.params())
        let made = try ticks.map { t in
            guard let m = t.m else { return FilterTick(tMs: t.tMs) }
            let line = try #require(geometry.lines.firstIndex { $0.id == t.line })
            let p = geometry.point(TrackPos(line: line, m: m))
            return FilterTick(tMs: t.tMs, fix: FilterFix(lat: p.lat, lon: p.lon, accM: 8, fixTMs: t.tMs, speedMps: 25, mock: false))
        }
        return filter.run(FilterRecording(
            filterVersion: 1, geomVersion: geometry.geomVersion, wallMsAtT0: 1_797_919_200_000, ticks: made))
    }
}
