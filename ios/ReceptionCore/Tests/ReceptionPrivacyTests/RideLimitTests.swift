import Foundation
import Testing
@testable import ReceptionPrivacy

/// F10 on a leg that breaks two limits at once, which no stored case has: with more than
/// 3,600 samples it is `too_long` also when its ends are less than 5 km apart. The expected
/// outcomes are those of the Python model on the same recordings.
@Suite struct RideLimitTests {
    /// From station A (m 1,000) to station D (m 7,000) of `synthetic.1`, with `count` ticks
    /// 0.1 s apart spread over `between`, all of it open track.
    static func outcomes(_ count: Int, between: ClosedRange<Double>) throws -> [LegOutcome] {
        let geometry = try PrivacyCases.GeometryCache(dir: PrivacyCases.fixtureDir).geometry("synthetic.1")
        let filter = PrivacyFilter(geometry: geometry, params: try PrivacyCases.params())
        let line = try #require(geometry.lines.firstIndex { $0.id == "s" })
        var rec = try PrivacyCases.load("e-f10-min_ticks_60-under", in: PrivacyCases.fixtureDir).recording
        rec.ticks = []
        var t = 0.0
        func add(_ m: Double, speed: Double, after ms: Double = 5000) {
            if !rec.ticks.isEmpty { t += ms }
            let p = geometry.point(TrackPos(line: line, m: m))
            rec.ticks.append(FilterTick(tMs: t, fix: FilterFix(lat: p.lat, lon: p.lon, accM: 8, fixTMs: t, speedMps: speed, mock: false)))
        }
        for _ in 0..<12 { add(1000, speed: 0) }
        for m in [1100.0, 1200, 1300] { add(m, speed: 16) }
        let step = (between.upperBound - between.lowerBound) / Double(count - 1)
        for k in 0..<count { add(between.lowerBound + step * Double(k), speed: 16, after: k == 0 ? 5000 : 100) }
        for m in [6700.0, 6800] { add(m, speed: 16) }
        for _ in 0..<12 { add(7000, speed: 0) }
        return filter.run(rec).legs.map(\.outcome)
    }

    @Test func tooManySamplesComeBeforeTooLittleTrack() throws {
        #expect(try Self.outcomes(3601, between: 1500...6499) == [.tooLong])
        #expect(try Self.outcomes(3600, between: 1500...6499) == [.tooShort])
        #expect(try Self.outcomes(3601, between: 1450...6550) == [.tooLong])
        #expect(try Self.outcomes(3600, between: 1450...6550) == [.kept])
    }
}
