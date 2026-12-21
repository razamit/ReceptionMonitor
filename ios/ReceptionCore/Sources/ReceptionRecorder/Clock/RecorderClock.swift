import Foundation
#if canImport(Darwin)
import Darwin
#elseif canImport(Glibc)
import Glibc
#endif

/// Time for the recorder. Monotonic seconds keep counting while the phone sleeps
/// (plan section 4: a continuous clock, not uptime), so tick offsets stay right across
/// sleep. Wall time is used only for `started_hour` and the purge of old recordings.
public protocol RecorderClock: Sendable {
    func monotonicNow() -> Double
    func wallNow() -> Date
    /// Returns at or after `deadline` on the monotonic scale. Throws when cancelled.
    func sleep(untilMonotonic deadline: Double) async throws
}

/// The real clock. Darwin's CLOCK_MONOTONIC and Linux's CLOCK_BOOTTIME both count time
/// spent asleep and start at boot, so values from before an app restart still compare.
public struct SystemRecorderClock: RecorderClock {
    public init() {}

    public func monotonicNow() -> Double {
        #if canImport(Darwin)
        return Double(clock_gettime_nsec_np(CLOCK_MONOTONIC)) / 1_000_000_000
        #else
        var spec = timespec()
        clock_gettime(CLOCK_BOOTTIME, &spec)
        return Double(spec.tv_sec) + Double(spec.tv_nsec) / 1_000_000_000
        #endif
    }

    public func wallNow() -> Date { Date() }

    public func sleep(untilMonotonic deadline: Double) async throws {
        let remaining = deadline - monotonicNow()
        if remaining > 0 {
            try await Task.sleep(nanoseconds: UInt64(remaining * 1_000_000_000))
        } else {
            try Task.checkCancellation()
        }
    }
}
