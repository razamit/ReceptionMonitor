import Foundation

/// A value behind a lock, for state that platform callbacks write from their own
/// threads and the tick loop reads. NSLock because the app targets iOS 17, before
/// `Synchronization.Mutex`.
public final class LockedBox<Value: Sendable>: @unchecked Sendable {
    private let lock = NSLock()
    private var value: Value

    public init(_ value: Value) { self.value = value }

    public func get() -> Value {
        lock.lock()
        defer { lock.unlock() }
        return value
    }

    @discardableResult
    public func update<R>(_ change: (inout Value) -> R) -> R {
        lock.lock()
        defer { lock.unlock() }
        return change(&value)
    }
}
