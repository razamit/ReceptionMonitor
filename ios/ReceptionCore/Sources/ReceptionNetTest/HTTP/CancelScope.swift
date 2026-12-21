import Foundation
import ReceptionModel

/// Cancels the connections of one test when its deadline passes or its task is cancelled.
/// A connection attached after the scope was cancelled is cancelled at once, so a timer
/// that fires between two steps cannot be missed.
final class CancelScope: @unchecked Sendable {
    private let lock = NSLock()
    private var connections: [ByteConnection] = []
    private var cancelled = false
    private var expired = false

    func attach(_ connection: ByteConnection) {
        lock.lock()
        let late = cancelled
        if !late { connections.append(connection) }
        lock.unlock()
        if late { connection.cancel() }
    }

    /// Takes `connection` out of the scope so a later cancel (a deadline timer that already
    /// woke) cannot reach it. Returns false when the scope was already cancelled; the
    /// connection is then cancelled or about to be, and must not be kept.
    func detach(_ connection: ByteConnection) -> Bool {
        lock.lock()
        defer { lock.unlock() }
        guard !cancelled else { return false }
        connections.removeAll { $0 === connection }
        return true
    }

    /// Cancels every attached connection. `byDeadline` marks the cancel as a timeout.
    func cancel(byDeadline: Bool) {
        lock.lock()
        cancelled = true
        if byDeadline { expired = true }
        let all = connections
        connections.removeAll()
        lock.unlock()
        all.forEach { $0.cancel() }
    }

    var didExpire: Bool {
        lock.lock()
        defer { lock.unlock() }
        return expired
    }

    var isCancelled: Bool {
        lock.lock()
        defer { lock.unlock() }
        return cancelled
    }

    /// Runs `body` with a deadline `seconds` from now. When it passes, the scope's
    /// connections are cancelled and `didExpire` becomes true. Cancelling the calling task
    /// cancels them too.
    /// `body` runs in the caller's isolation.
    func run<T: Sendable>(isolation: isolated (any Actor)? = #isolation, deadline seconds: Double,
                          _ body: () async -> T) async -> T {
        let timer = Task { [self] in
            do {
                try await Task.sleep(nanoseconds: UInt64(max(0, seconds) * 1_000_000_000))
            } catch {
                return
            }
            cancel(byDeadline: true)
        }
        defer { timer.cancel() }
        return await withTaskCancellationHandler {
            await body()
        } onCancel: {
            cancel(byDeadline: false)
        }
    }
}

/// Monotonic seconds for measuring durations.
struct Stopwatch: Sendable {
    private let start = ContinuousClock.now

    var elapsed: Double {
        let d = ContinuousClock.now - start
        return Double(d.components.seconds) + Double(d.components.attoseconds) / 1e18
    }
}

extension ConnectionFailure {
    var probeError: ProbeError {
        switch self {
        case .noNetwork: .noNetwork
        case .dns: .dns
        case .connect: .connect
        case .tls: .tls
        case .closed, .cancelled, .other: .other
        }
    }
}

extension ProbeError {
    /// The same failure as a throughput `test_err`.
    var testError: TestError { TestError(rawValue: rawValue) ?? .other }
}
