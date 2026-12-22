import Foundation

/// When and how the system may wake the app for owed deletes and due retries. The app side
/// only hands the values to `BGTaskScheduler`.
public enum UploadWake {
    /// The earliest start to ask the system for, given what `UploadCycle.runOnce`
    /// returned: not before `leastS`, since the system does not run refresh tasks more
    /// often and an open app has its own timer. Nil when nothing waits.
    public static func earliestBegin(after due: Double?, now: Date, leastS: Double = 900) -> Date? {
        due.map { now.addingTimeInterval(max(leastS, min($0, 86_400))) }
    }

    /// Waits for `run`, or until the caller is cancelled. A send on a background session
    /// does not react to cancellation, but a refresh task must end when its time is up;
    /// `run` then goes on by itself, and the system still finishes the request.
    public static func waitUnlessCancelled(for run: Task<Void, Never>) async {
        let (ended, end) = AsyncStream<Void>.makeStream()
        Task {
            await run.value
            end.finish()
        }
        for await _ in ended {}
    }
}
