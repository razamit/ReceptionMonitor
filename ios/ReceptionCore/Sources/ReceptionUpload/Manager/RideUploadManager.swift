import Foundation
import ReceptionModel
import ReceptionPrivacy
import ReceptionRecorder

/// From an ended recording to queued rides: privacy filter, packaging, chunk building,
/// one atomic enqueue. This is the only path from stored ticks to the queue (plan
/// section 1 data flow); nothing of the recording but the filter's output is queued.
/// Which recordings may take it is for `UploadCycle` to say, so the calls are internal.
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
    /// `generation` is the queue's from before the consent check (`UploadQueue.generation`).
    func submit(meta: RecordingMeta, ticks: [RawTick], generation: Int? = nil) async throws -> Outcome {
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
        guard try await queue.enqueue(prepared, recording: meta.id.description, generation: generation) else {
            return .alreadySubmitted
        }
        return prepared.isEmpty ? .tooShort : .queued(prepared.map(\.rideId))
    }

    /// Submits every ended recording that started at or after `since` (when the upload
    /// switch went on) and was not submitted yet.
    func submitPending(store: RideStore, startedSince since: Date, generation: Int) async {
        guard let metas = try? await store.list() else { return }
        for meta in metas where Self.eligible(meta, startedSince: since) {
            guard await !queue.isSubmitted(recording: meta.id.description),
                  let ticks = try? await store.ticks(meta.id) else { continue }
            _ = try? await submit(meta: meta, ticks: ticks, generation: generation)
        }
    }

    static func eligible(_ meta: RecordingMeta, startedSince since: Date) -> Bool {
        meta.state == .recorded && meta.startedWall >= since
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
