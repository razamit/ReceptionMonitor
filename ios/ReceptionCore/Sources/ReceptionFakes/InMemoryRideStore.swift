import Foundation
import ReceptionModel
import ReceptionRecorder

/// A `RideStore` in memory, with switches to make calls fail and counters to check
/// how often each call ran.
public actor InMemoryRideStore: RideStore {
    public private(set) var metas: [RecordingID: RecordingMeta] = [:]
    public private(set) var stored: [RecordingID: [RawTick]] = [:]
    public private(set) var finishCalls = 0
    public private(set) var appendCalls = 0
    /// Ticks appended after the recording was finished (must stay 0).
    public private(set) var appendsAfterFinish = 0

    public var failCreate = false
    /// Fail every append from this tick count on (nil: never).
    public var failAppendAfter: Int?
    public var failFinish = false

    public struct Failure: Error {}

    public init() {}

    public func setFailures(create: Bool = false, appendAfter: Int? = nil, finish: Bool = false) {
        failCreate = create
        failAppendAfter = appendAfter
        failFinish = finish
    }

    public func create(_ meta: RecordingMeta) throws {
        if failCreate { throw Failure() }
        guard metas[meta.id] == nil else { throw RideStoreError.alreadyExists(meta.id) }
        metas[meta.id] = meta
        stored[meta.id] = []
    }

    public func append(_ tick: RawTick, to id: RecordingID) throws {
        appendCalls += 1
        guard let meta = metas[id] else { throw RideStoreError.unknownRecording(id) }
        if meta.state != .recording {
            appendsAfterFinish += 1
            throw RideStoreError.notRecording(id)
        }
        if let limit = failAppendAfter, stored[id, default: []].count >= limit { throw Failure() }
        stored[id, default: []].append(tick)
    }

    public func finish(_ id: RecordingID, end: RecordingEnd) throws {
        finishCalls += 1
        if failFinish { throw Failure() }
        guard var meta = metas[id] else { throw RideStoreError.unknownRecording(id) }
        guard meta.state == .recording else { throw RideStoreError.notRecording(id) }
        meta.state = .recorded
        meta.endReason = end.reason
        meta.endedMono = end.endedMono
        meta.endedWall = end.endedWall
        meta.tickCount = end.tickCount
        meta.missedTicks = end.missedTicks
        metas[id] = meta
    }

    public func discard(_ id: RecordingID, force: Bool) throws {
        if !force, metas[id]?.state == .recording { throw RideStoreError.stillRecording(id) }
        metas[id] = nil
        stored[id] = nil
    }

    public func meta(_ id: RecordingID) -> RecordingMeta? { metas[id] }

    public func list() -> [RecordingMeta] { metas.values.sorted { $0.startedWall > $1.startedWall } }

    public func ticks(_ id: RecordingID) throws -> [RawTick] {
        guard let ticks = stored[id] else { throw RideStoreError.unknownRecording(id) }
        return ticks
    }

    public func recoverInterrupted(now: Date) -> [RecordingID] {
        var ids: [RecordingID] = []
        for (id, var meta) in metas where meta.state == .recording {
            meta.state = .recorded
            meta.endReason = .interrupted
            meta.tickCount = stored[id]?.count ?? 0
            meta.endedWall = stored[id]?.last?.wallTime ?? now
            metas[id] = meta
            ids.append(id)
        }
        return ids
    }

    public func purge(olderThanDays days: Int, now: Date) -> [RecordingID] {
        let cutoff = now.addingTimeInterval(-Double(days) * 86_400)
        let old = metas.values.filter { $0.state != .recording && ($0.endedWall ?? $0.startedWall) < cutoff }.map(\.id)
        old.forEach { try? discard($0, force: false) }
        return old
    }
}
