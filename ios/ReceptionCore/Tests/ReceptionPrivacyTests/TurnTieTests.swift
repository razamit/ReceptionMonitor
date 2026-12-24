import Foundation
import Testing
@testable import ReceptionPrivacy

/// F5 rule 1 with a tie on both sides of G's last fix: the earliest of the farthest fixes
/// wins, and only then G's last fix is the floor. "The latest wins" would give the first fixes
/// of the way back to the way in. The two stored cases with a tie in H hold the same
/// (`e-turntie-nahariya-way-back-starts-past-the-end` and `-second-visit-past-the-end`).
@Suite struct TurnTieTests {
    /// `e-turntie-nahariya` up to its first slow fix past the end of the coast line, where
    /// every fix is placed at the line's end. Then one more slow fix and two fast ones there
    /// too, and the way back to HaMifratz at 20 m/s.
    @Test func theEarliestOfTheFarthestFixesWins() throws {
        let c = try PrivacyCases.load("e-turntie-nahariya", in: PrivacyCases.fixtureDir)
        let filter = PrivacyFilter(geometry: try TrackGeometry(bundle: .bundled()), params: try PrivacyCases.params())
        let coast = try #require(filter.geometry.lines.firstIndex { $0.id == "coast" })
        var rec = c.recording
        rec.ticks = Array(rec.ticks[...179])
        func add(_ lat: Double?, _ lon: Double?, speed: Double) {
            let t = Double(rec.ticks.count * 5000)
            rec.ticks.append(FilterTick(tMs: t, fix: FilterFix(lat: lat, lon: lon, accM: 8, fixTMs: t, speedMps: speed, mock: false)))
        }
        let pastEnd = [177, 178, 179].map { rec.ticks[$0].fix! }
        add(pastEnd[2].lat, pastEnd[2].lon, speed: 3)
        for fix in pastEnd.prefix(2) { add(fix.lat, fix.lon, speed: 14) }
        for k in 1...255 {
            let p = filter.geometry.point(TrackPos(line: coast, m: Double(k) * 100))
            add(p.lat, p.lon, speed: 20)
        }
        for _ in 0..<12 {
            let p = filter.geometry.point(TrackPos(line: coast, m: 25815))
            add(p.lat, p.lon, speed: 0)
        }

        let legs = filter.run(rec).legs
        #expect(legs.map(\.firstTick) == [6, 181])
        #expect(legs.map(\.lastTick) == [178, 437])
    }
}
