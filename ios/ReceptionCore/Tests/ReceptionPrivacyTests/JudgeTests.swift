import Foundation
import ReceptionModel
import ReceptionRecorder
import Testing
@testable import ReceptionPrivacy

/// Ticket 0006 item 5: the end rules use the corridor judge (F1 and F2 "on").
@Suite struct JudgeTests {
    let geometry: TrackGeometry
    let judge: CorridorFixJudge

    init() throws {
        geometry = try TrackGeometry(bundle: PhoneBundle.bundled())
        judge = try #require(CorridorFixJudge.bundled(params: FilterParams()))
    }

    func fix(_ line: String, _ m: Double, east: Double = 0, acc: Double = 10, age: Double = 1, mock: Bool = false) -> LocationFix {
        let l = geometry.lines.firstIndex { $0.id == line }!
        let p = geometry.point(TrackPos(line: l, m: m))
        let lon = p.lon + east / (111_320 * cos(p.lat * Double.pi / 180))
        return LocationFix(reading: LocationReading(lat: p.lat, lon: lon, accuracyM: acc, speedMps: 30,
                                                    timestamp: Date(), isSimulated: mock), ageS: age)
    }

    @Test func onTrackOnlyInsideTheCorridor() {
        // Coast line km 60, open track with no other line near.
        #expect(judge.isOnTrack(fix("coast", 60000)))
        #expect(judge.isOnTrack(fix("coast", 60000, east: 60)))
        #expect(!judge.isOnTrack(fix("coast", 60000, east: 400)))
        #expect(!judge.isOnTrack(fix("coast", 60000, east: 2000)))
    }

    @Test func f1StillApplies() {
        #expect(!judge.isOnTrack(fix("coast", 60000, acc: 51)))
        #expect(!judge.isOnTrack(fix("coast", 60000, age: 5.5)))
        #expect(!judge.isOnTrack(fix("coast", 60000, mock: true)))
        #expect(!judge.isOnTrack(fix("coast", 60000, age: -1)))
    }

    @Test func deepInATunnelIsNotOnTrack() {
        // a1 tunnel 38012 to 49577: the middle is deep inside.
        #expect(!judge.isOnTrack(fix("a1", 43000)))
    }

    @Test func plainUsableJudgeWouldKeepAWalkHomeAlive() {
        // The F1 judge the recorder used before: a fix 2 km from the track counted.
        #expect(UsableFixJudge().isOnTrack(fix("coast", 60000, east: 2000)))
    }
}
