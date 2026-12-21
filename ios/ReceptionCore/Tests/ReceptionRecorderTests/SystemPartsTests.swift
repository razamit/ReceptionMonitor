import Foundation
import Testing
@testable import ReceptionModel
@testable import ReceptionRecorder

@Suite struct SystemPartsTests {
    @Test func monotonicClockMovesForwardAndSleeps() async throws {
        let clock = SystemRecorderClock()
        let a = clock.monotonicNow()
        try await clock.sleep(untilMonotonic: a + 0.05)
        let b = clock.monotonicNow()
        #expect(b >= a + 0.05 && b < a + 5)
        try await clock.sleep(untilMonotonic: a)  // a past deadline returns at once
    }

    @Test func cancelledSleepThrows() async {
        let clock = SystemRecorderClock()
        let task = Task { try await clock.sleep(untilMonotonic: clock.monotonicNow() + 30) }
        task.cancel()
        await #expect(throws: CancellationError.self) { try await task.value }
    }

    @Test func deviceInfoPassesTheSchemaRules() {
        let info = SystemDeviceInfoReader().read()
        #expect(TextPatterns.deviceText(info.maker) && TextPatterns.deviceText(info.model))
        #expect(TextPatterns.osVersion(info.osMajor))
    }
}
