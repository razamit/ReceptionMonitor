import Foundation
import Testing
import ReceptionModel
@testable import ReceptionRecorder

@Suite struct EndPolicyTests {
    let policy = RecordingEndPolicy()
    let healthy = DeviceSnapshot(batteryPct: 50, charging: false)

    @Test(arguments: [
        // elapsed, last on-track, expected
        (0.0, nil as Double?, nil as EndReason?),
        (1799.9, nil, nil),
        (1800, nil, .noFixFromStart),
        (1800, 1000, nil),
        (909.9, 10, nil),
        (910, 10, .noTrackFix),
        (17999, 17990, nil),
        (18000, 17999, .maxDuration),
        (18000, nil, .maxDuration),
    ])
    func endRules(elapsed: Double, lastOnTrack: Double?, expected: EndReason?) {
        #expect(policy.endReason(elapsedS: elapsed, lastOnTrackS: lastOnTrack, device: healthy) == expected)
    }

    @Test func batteryRule() {
        #expect(policy.endReason(elapsedS: 5, lastOnTrackS: 5, device: .init(batteryPct: 9, charging: false)) == .lowBattery)
        #expect(policy.endReason(elapsedS: 5, lastOnTrackS: 5, device: .init(batteryPct: 9, charging: nil)) == .lowBattery)
        #expect(policy.endReason(elapsedS: 5, lastOnTrackS: 5, device: .init(batteryPct: 9, charging: true)) == nil)
        #expect(policy.endReason(elapsedS: 5, lastOnTrackS: 5, device: .init(batteryPct: 10, charging: false)) == nil)
        #expect(policy.endReason(elapsedS: 5, lastOnTrackS: 5, device: .init(batteryPct: nil, charging: nil)) == nil)
    }

    @Test func usableFixJudgeAppliesF1() {
        let judge = UsableFixJudge()
        let base = LocationReading(lat: 32, lon: 35, accuracyM: 50, speedMps: nil, timestamp: Date())
        #expect(judge.isOnTrack(LocationFix(reading: base, ageS: 5)))
        #expect(!judge.isOnTrack(LocationFix(reading: base, ageS: 5.01)))
        var coarse = base
        coarse.accuracyM = 50.1
        #expect(!judge.isOnTrack(LocationFix(reading: coarse, ageS: 0)))
        var mock = base
        mock.isSimulated = true
        #expect(!judge.isOnTrack(LocationFix(reading: mock, ageS: 0)))
    }
}
