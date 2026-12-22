import Foundation

/// Phone states of a queued ride (plan section 2; `tools/ingest_ref/ingest_ref/client.py`).
public enum UploadStatus: String, Codable, Sendable, Equatable, CaseIterable {
    /// No chunk acknowledged since the last start from seq 0.
    case queued
    case uploading
    case uploaded
    case rejected
    /// The recording had no kept leg; nothing is ever sent.
    case tooShort = "too_short"
    case deleted
    /// The server refused the delete call for good; the rider is pointed to the form.
    case deleteFailed = "delete_failed"

    public var isFinal: Bool {
        switch self {
        case .uploaded, .rejected, .tooShort, .deleted, .deleteFailed: return true
        case .queued, .uploading: return false
        }
    }
}

/// One ride in the queue as persisted. Times are queue clock seconds (`QueueClock`).
struct QueueEntry: Codable, Sendable, Equatable {
    var rideId: String
    var rideSecret: String?
    /// The recording the ride came from (a local ID, never sent), so deleting the
    /// recording finds its rides.
    var recordingId: String?
    var summary: RideSummary
    var chunkCount: Int
    var status: UploadStatus
    var acked: Set<Int> = []
    /// The finish answer: `accepted` or `quarantined`.
    var answer: String?
    /// Why a ride is rejected, deleted or delete_failed: an HTTP code, `expired`, `user`,
    /// `withdrawn` or `server`.
    var reason: String?
    var queuedAt: Double
    var nextAt: Double
    var fails = 0
    var other5xx = false
    var waitingUpdate = false
    /// A chunk was handed to the transport at least once, so the server may hold the ride.
    var attempted = false
    var deletePending = false
    var deleteNextAt: Double?
    var deleteFails = 0

    /// A delete call is owed, or the rider can still ask for one.
    var needsDeleteBody: Bool { deletePending || status == .uploaded || status == .rejected || !status.isFinal }

    static func tooShort(id: String, recording: String?, at now: Double) -> QueueEntry {
        QueueEntry(rideId: id, rideSecret: nil, recordingId: recording, summary: RideSummary(), chunkCount: 0,
                   status: .tooShort, queuedAt: now, nextAt: now)
    }
}

/// The whole queue file.
struct QueueState: Codable, Sendable, Equatable {
    static let currentVersion = 1
    var version = QueueState.currentVersion
    var entries: [QueueEntry] = []
    /// Ride IDs with a delete call owed, in the order they became owed.
    var deleteOrder: [String] = []
    /// Queue clock at the last save and the offset added to the monotonic clock; together
    /// they keep queue time from going back after a reboot (see `QueueClock`).
    var lastNow: Double = 0
    var clockOffset: Double = 0
    /// Recordings already turned into queue entries, so a recording is never filtered and
    /// queued twice (twice would send the same content under two ride IDs).
    var submittedRecordings: Set<String> = []

    /// The rider's delete or withdrawal: nothing more is sent of these rides, and a delete
    /// call is owed when a chunk was ever handed over.
    mutating func markDeleted(_ ids: [String], reason: String, now: Double) {
        for i in entries.indices where ids.contains(entries[i].rideId) {
            entries[i].status = .deleted
            entries[i].reason = reason
            entries[i].waitingUpdate = false
            if entries[i].attempted && !entries[i].deletePending { oweDelete(i, now: now) }
        }
    }

    /// Takes over the deletes that `reason` knows and that could not be saved when the
    /// rider asked (`UploadStore.noteDelete`). Returns their rides.
    mutating func takeNotedDeletes(now: Double, reason: (String) -> String?) -> [String] {
        var taken: [String] = []
        for e in entries where e.status != .deleted && e.status != .deleteFailed {
            guard let why = reason(e.rideId) else { continue }
            markDeleted([e.rideId], reason: why, now: now)
            taken.append(e.rideId)
        }
        return taken
    }

    mutating func oweDelete(_ i: Int, now: Double) {
        entries[i].deletePending = true
        entries[i].deleteNextAt = now
        entries[i].deleteFails = 0
        deleteOrder.append(entries[i].rideId)
    }
}

/// What My rides and the tests read about one ride.
public struct QueuedRide: Sendable, Equatable {
    public let rideId: String
    /// The deletion code, shown so the rider can delete through the privacy page form.
    /// Dropped once the server confirmed a rider's delete.
    public let rideSecret: String?
    public let summary: RideSummary
    public let status: UploadStatus
    public let answer: String?
    public let reason: String?
    public let deletePending: Bool
    public let waitingUpdate: Bool
    /// Queue clock time of the next try, for the "waiting" line in My rides.
    public let nextAttemptAt: Double?

    init(_ e: QueueEntry) {
        rideId = e.rideId
        rideSecret = e.rideSecret
        summary = e.summary
        status = e.status
        answer = e.answer
        reason = e.reason
        deletePending = e.deletePending
        waitingUpdate = e.waitingUpdate
        nextAttemptAt = e.status.isFinal ? e.deleteNextAt : e.nextAt
    }
}
