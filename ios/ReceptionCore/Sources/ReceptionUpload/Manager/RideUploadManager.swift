import Foundation
import ReceptionModel
import ReceptionPrivacy
import ReceptionRecorder

/// From an ended recording to queued rides: privacy filter, packaging, chunk building,
/// one atomic enqueue. This is the only path from stored ticks to the queue (plan
/// section 1 data flow); nothing of the recording but the filter's output is queued.
public actor RideUploadManager {
    public enum Failure: Error, Equatable {
        /// No readable geometry bundle: nothing is filtered, so nothing is sent.
        case noFilter
        /// The rider has not picked an operator yet (iOS reads none). Submit again later.
        case noOperator
        case stillRecording
    }

    /// What one submit did.
    public enum Outcome: Sendable, Equatable {
        case queued([String])
        /// No leg was kept; My rides shows the recording as too short.
        case tooShort
        case alreadySubmitted
    }

    private let queue: UploadQueue
    private let filter: PrivacyFilter?
    private let params: UploadParams
    private let identity: @Sendable () -> RideIdentity

    public init(queue: UploadQueue, filter: PrivacyFilter?, params: UploadParams = UploadParams(),
                identity: @escaping @Sendable () -> RideIdentity = { RideIdentity.make() }) {
        self.queue = queue
        self.filter = filter
        self.params = params
        self.identity = identity
    }

    /// Filters one ended recording and queues every kept leg as its own ride, each with a
    /// fresh ID and secret. A recording is submitted once; a repeat changes nothing.
    public func submit(meta: RecordingMeta, ticks: [RawTick]) async throws -> Outcome {
        guard meta.state == .recorded else { throw Failure.stillRecording }
        if await queue.isSubmitted(recording: meta.id.description) { return .alreadySubmitted }
        guard let filter else { throw Failure.noFilter }
        guard let template = Self.template(meta, filterVersion: filter.params.filterVersion) else {
            throw Failure.noOperator
        }
        let (_, packaged) = RidePackager.filterAndPackage(ticks, filter: filter)
        var prepared: [PreparedRide] = []
        for ride in packaged {
            do {
                prepared.append(try ChunkBuilder.build(ride, template: template, identity: identity(), params: params))
            } catch {
                // A leg the contract refuses is dropped, never sent in another form.
                continue
            }
        }
        try await queue.enqueue(prepared, recording: meta.id.description)
        return prepared.isEmpty ? .tooShort : .queued(prepared.map(\.rideId))
    }

    /// Submits every ended recording not submitted yet. Returns how many were queued.
    public func submitPending(store: RideStore) async -> Int {
        guard let metas = try? await store.list() else { return 0 }
        var count = 0
        for meta in metas where meta.state == .recorded {
            guard await !queue.isSubmitted(recording: meta.id.description),
                  let ticks = try? await store.ticks(meta.id),
                  let outcome = try? await submit(meta: meta, ticks: ticks)
            else { continue }
            if case .queued = outcome { count += 1 }
        }
        return count
    }

    /// The header fields that come from the recording; the filter sets the rest.
    static func template(_ meta: RecordingMeta, filterVersion: Int) -> RideHeader? {
        guard let mccmnc = meta.operatorMccmnc else { return nil }
        return RideHeader(geomVersion: "", platform: .ios, appVersion: meta.appVersion,
                          osVersion: meta.device.osMajor, filterVersion: filterVersion,
                          budgetProfile: meta.budgetProfile, consentVersion: meta.consentVersion,
                          deviceMaker: meta.device.maker, deviceModel: meta.device.model,
                          operatorMccmnc: mccmnc, operatorSource: .user, startedHour: "", durationS: 0,
                          sampleCount: 0, testBytesDown: 0, testBytesUp: 0)
    }
}
