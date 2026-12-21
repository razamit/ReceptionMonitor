import Foundation
import ReceptionRecorder

/// A manual clock. Time moves only through `advance(by:)`. Sleepers wake when time
/// reaches their deadline, or throw `CancellationError` when their task is cancelled.
/// `waitForSleepCalls(_:)` lets a test wait until the recorder has finished a tick and
/// gone back to sleep, which makes loop tests deterministic.
public final class FakeClock: RecorderClock, @unchecked Sendable {
    private struct Sleeper {
        let id: Int
        let deadline: Double
        let continuation: CheckedContinuation<Void, Error>
    }

    private let lock = NSLock()
    private var mono: Double
    private let wallAtZero: Date
    private var sleepers: [Sleeper] = []
    private var cancelledIDs: Set<Int> = []
    private var nextID = 0
    private var sleepCalls = 0
    private var callWaiters: [(count: Int, continuation: CheckedContinuation<Void, Never>)] = []

    /// - Parameters:
    ///   - mono: the starting monotonic time (since a pretend boot).
    ///   - wall: the wall clock at that moment.
    public init(mono: Double = 10_000, wall: Date = Date(timeIntervalSince1970: 1_815_577_800)) {
        self.mono = mono
        wallAtZero = wall.addingTimeInterval(-mono)
    }

    public func monotonicNow() -> Double { locked { mono } }

    public func wallNow() -> Date { locked { wallAtZero.addingTimeInterval(mono) } }

    /// Total calls to `sleep` so far.
    public var sleepCallCount: Int { locked { sleepCalls } }

    public func sleep(untilMonotonic deadline: Double) async throws {
        let id: Int = locked {
            nextID += 1
            return nextID
        }
        try await withTaskCancellationHandler {
            try await withCheckedThrowingContinuation { (continuation: CheckedContinuation<Void, Error>) in
                var resumeNow: Result<Void, Error>?
                var waiters: [CheckedContinuation<Void, Never>] = []
                lock.lock()
                sleepCalls += 1
                waiters = takeCallWaiters()
                if cancelledIDs.remove(id) != nil {
                    resumeNow = .failure(CancellationError())
                } else if deadline <= mono {
                    resumeNow = .success(())
                } else {
                    sleepers.append(Sleeper(id: id, deadline: deadline, continuation: continuation))
                }
                lock.unlock()
                waiters.forEach { $0.resume() }
                if let resumeNow { continuation.resume(with: resumeNow) }
            }
        } onCancel: {
            lock.lock()
            let index = sleepers.firstIndex { $0.id == id }
            let sleeper = index.map { sleepers.remove(at: $0) }
            if sleeper == nil { cancelledIDs.insert(id) }
            lock.unlock()
            sleeper?.continuation.resume(throwing: CancellationError())
        }
    }

    /// Moves time forward and wakes every sleeper that is due.
    public func advance(by seconds: Double) {
        lock.lock()
        mono += seconds
        let due = sleepers.filter { $0.deadline <= mono }
        sleepers.removeAll { $0.deadline <= mono }
        lock.unlock()
        due.forEach { $0.continuation.resume() }
    }

    /// Returns once `sleep` has been called at least `count` times in total.
    public func waitForSleepCalls(_ count: Int) async {
        await withCheckedContinuation { (continuation: CheckedContinuation<Void, Never>) in
            lock.lock()
            if sleepCalls >= count {
                lock.unlock()
                continuation.resume()
            } else {
                callWaiters.append((count, continuation))
                lock.unlock()
            }
        }
    }

    /// Advances one step and waits until the loop sleeps again: one tick done.
    public func step(by seconds: Double) async {
        let target = sleepCallCount + 1
        advance(by: seconds)
        await waitForSleepCalls(target)
    }

    // Caller holds the lock.
    private func takeCallWaiters() -> [CheckedContinuation<Void, Never>] {
        let ready = callWaiters.filter { $0.count <= sleepCalls }.map(\.continuation)
        callWaiters.removeAll { $0.count <= sleepCalls }
        return ready
    }

    private func locked<T>(_ body: () -> T) -> T {
        lock.lock()
        defer { lock.unlock() }
        return body()
    }
}
