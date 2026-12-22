import Foundation
import ReceptionRecorder

/// Answers that arrived for background requests after the queue stopped waiting (the app
/// was suspended or ended while the system finished the upload). Kept by request key, so
/// the queue's next send of the same request takes the answer instead of sending again.
/// Only answers are kept; a missing answer is never stored. Entries older than `maxAgeS`
/// are ignored: the queue then sends again, which the server answers idempotently.
public final class LateResultJournal: @unchecked Sendable {
    struct Entry: Codable, Equatable {
        var status: Int
        var body: Data
        var retryAfterHeader: String?
        var receivedAt: Date
    }

    private let url: URL
    private let protection: StorageProtection
    private let maxAgeS: TimeInterval
    private let lock = NSLock()
    private var entries: [String: Entry]

    public init(url: URL, protection: StorageProtection, maxAgeS: TimeInterval = 6 * 3600) {
        self.url = url
        self.protection = protection
        self.maxAgeS = maxAgeS
        entries = (try? JSONDecoder().decode([String: Entry].self, from: Data(contentsOf: url))) ?? [:]
    }

    public func record(key: String, outcome: TransportOutcome, at now: Date = Date()) {
        guard case let .answered(status, body, header) = outcome else { return }
        lock.withLock {
            entries[key] = Entry(status: status, body: body, retryAfterHeader: header, receivedAt: now)
            persist()
        }
    }

    /// The stored answer for this request, removed as it is taken.
    public func take(key: String, now: Date = Date()) -> TransportOutcome? {
        lock.withLock {
            guard let e = entries.removeValue(forKey: key) else { return nil }
            persist()
            let age = now.timeIntervalSince(e.receivedAt)
            guard age >= 0, age <= maxAgeS else { return nil }
            return .answered(status: e.status, body: e.body, retryAfterHeader: e.retryAfterHeader)
        }
    }

    /// Forgets every answer of a ride (after a rider delete).
    public func drop(rideId: String) {
        lock.withLock {
            entries = entries.filter { !$0.key.hasPrefix(rideId + "|") }
            persist()
        }
    }

    public var count: Int { lock.withLock { entries.count } }

    private func persist() {
        guard let data = try? JSONEncoder().encode(entries) else { return }
        try? data.write(to: url, options: protection.writeOptions.union(.atomic))
        try? protection.protect(file: url)
    }
}
