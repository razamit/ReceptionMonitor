import Foundation

/// What a transport may still start. Both transports know a request only once its task
/// exists, so a delete that lands while a request is on its way in would find nothing to
/// cancel, and the request would leave after it. Every start therefore goes through
/// `start`, under the same lock as `stop`: a request is either running when the stop
/// comes (the transport then cancels its task) or it is refused.
///
/// Delete calls are never refused.
public final class UploadStopList: @unchecked Sendable {
    private let lock = NSLock()
    private var rides: Set<String> = []
    private var pauses = 0

    public init() {}

    /// Taken before the queue asks whether uploads may go out; a `stopUploads` after that
    /// refuses the request.
    public func ticket() -> Int { lock.withLock { pauses } }

    /// From now on no chunk or finish of this ride starts. For good: the queue never sends
    /// a deleted ride again.
    public func stop(rideId: String) { lock.withLock { _ = rides.insert(rideId) } }

    /// Refuses the chunks and finishes whose ticket is from before now. Later ones may start.
    public func stopUploads() { lock.withLock { pauses += 1 } }

    /// Runs `begin`, which creates and starts the task, unless the request was stopped.
    /// Returns false when it was; `begin` has then not run.
    public func start(_ request: UploadRequest, ticket: Int, _ begin: () -> Void) -> Bool {
        lock.withLock {
            if request.call != .delete, rides.contains(request.rideId) || ticket != pauses { return false }
            begin()
            return true
        }
    }
}
