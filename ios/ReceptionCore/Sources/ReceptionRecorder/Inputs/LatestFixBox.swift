import Foundation
import ReceptionModel

/// Holds the newest location reading for the tick loop. Location callbacks write from
/// the platform's thread, ticks read from the recorder, so the state sits behind a lock.
/// A reading that is older than the one held (late delivery) is ignored.
public final class LatestFixBox: Sendable {
    private struct Held: Sendable {
        var reading: LocationReading
        /// Monotonic time when the reading arrived.
        var receivedMono: Double
        /// How old the reading already was when it arrived (wall clock, never negative).
        var ageAtReceipt: Double
    }

    private let clock: RecorderClock
    private let held = LockedBox<Held?>(nil)
    private let counter = LockedBox<Int>(0)

    public init(clock: RecorderClock) { self.clock = clock }

    /// Called by a `LocationSource` for each reading, from any thread.
    public func receive(_ reading: LocationReading) {
        guard reading.lat.isFinite, reading.lon.isFinite, reading.accuracyM.isFinite, reading.accuracyM >= 0 else { return }
        let mono = clock.monotonicNow()
        let age = max(0, clock.wallNow().timeIntervalSince(reading.timestamp))
        let accepted = held.update { current -> Bool in
            if let current, current.reading.timestamp > reading.timestamp { return false }
            current = Held(reading: reading, receivedMono: mono, ageAtReceipt: age)
            return true
        }
        if accepted { counter.update { $0 += 1 } }
    }

    /// The newest reading as seen at monotonic time `mono`, with its age then.
    /// The age grows on the monotonic clock, so a wall clock change cannot hide a stale fix.
    public func fix(atMonotonic mono: Double) -> LocationFix? {
        guard let current = held.get() else { return nil }
        let age = current.ageAtReceipt + max(0, mono - current.receivedMono)
        return LocationFix(reading: current.reading, ageS: age)
    }

    /// Readings accepted so far.
    public var acceptedCount: Int { counter.get() }

    public func reset() { held.update { $0 = nil } }
}
