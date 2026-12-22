import Foundation
import ReceptionModel
import ReceptionPrivacy
import ReceptionRecorder
import Testing
@testable import ReceptionUpload

/// S3: a real recording through the filter, the builder, the queue and the portable
/// URLSession transport to the ingest function of a local Supabase stack, then a rider
/// delete. Runs only when `RM_INGEST_URL` is set (scripts/e2e-stack.sh test).
@Suite(.serialized) struct EndToEndTests {
    static let endpoint = ProcessInfo.processInfo.environment["RM_INGEST_URL"].flatMap(IngestEndpoint.init(baseURL:))

    /// A fixture recording moved in time so that it ended two hours ago (C2 refuses a
    /// `started_hour` older than 30 days or in the future).
    static func recentTicks(_ c: TestSupport.PrivacyCase) -> [RawTick] {
        let lastMs = c.recording.ticks.last?.tMs ?? 0
        let target = (Date().timeIntervalSince1970 - 2 * 3600) * 1000
        return TestSupport.rawTicks(c.recording, shiftWallMs: target - ((c.recording.wallMsAtT0 ?? 0) + lastMs))
    }

    @Test func uploadFinishAndDeleteAgainstTheLocalStack() async throws {
        guard let endpoint = Self.endpoint else { return }
        let c = try TestSupport.privacyCase("g0053")
        let filter = try TestSupport.filter(geometry: c.geometry)
        let transport = HTTPUploadTransport(endpoint: endpoint)
        let dir = TestSupport.tempDir("e2e")
        let clock = ManualClock()
        let queue = try UploadQueue(directory: dir, protection: NoStorageProtection(), transport: transport, clock: clock)
        let manager = RideUploadManager(queue: queue, filter: filter)
        guard case let .queued(ids) = try await manager.submit(meta: OnlyFilterOutputTests.meta(),
                                                               ticks: Self.recentTicks(c)) else {
            Issue.record("nothing queued")
            return
        }
        #expect(ids.count == 1)
        let chunkCount = try #require(await queue.rides().first?.summary.sampleCount).quotient(500)
        #expect(chunkCount >= 2, "g0053 gives a ride of more than one chunk")

        // Kept for the repeat below: the queue drops the bodies of an uploaded ride.
        let store = try FileUploadStore(root: dir, protection: NoStorageProtection())
        let chunk0 = try store.body(rideId: ids[0], call: .chunk, seq: 0)
        #expect(await queue.run() == .done)
        let uploaded = try #require(await queue.rides().first)
        print("e2e upload: status \(uploaded.status.rawValue), answer \(uploaded.answer ?? "-"), "
            + "reason \(uploaded.reason ?? "-")")
        #expect(uploaded.status == .uploaded)
        #expect(uploaded.answer == "accepted" || uploaded.answer == "quarantined")

        // A repeated chunk after finish is answered 200 (idempotent), not stored again.
        let again = try await transport.send(UploadRequest(call: .chunk, rideId: ids[0], seq: 0, body: chunk0,
                                                           bodyFile: nil))
        guard case let .answered(code, body, _) = again else {
            Issue.record("no answer to the repeated chunk")
            return
        }
        #expect(code == 200, "\(String(decoding: body, as: UTF8.self))")

        // The rider deletes it: the delete call goes out in the next run and is confirmed.
        try await queue.userDelete(rideId: ids[0])
        #expect(await queue.run() == .done)
        let deleted = try #require(await queue.rides().first)
        #expect(deleted.status == .deleted && !deleted.deletePending)

        // The ride ID is refused forever (tombstone): 410 on a finish.
        let finish = try ContractCoding.encode(FinishRequest(rideId: ids[0], rideSecret: uploaded.rideSecret!,
                                                             chunkCount: chunkCount, sampleCount: 1))
        let gone = try await transport.send(UploadRequest(call: .finish, rideId: ids[0], seq: nil,
                                                          body: try Gzip.compress(finish), bodyFile: nil))
        guard case let .answered(goneCode, _, _) = gone else {
            Issue.record("no answer to the finish after delete")
            return
        }
        #expect(goneCode == 410)
        print("e2e ride \(ids[0]) uploaded and deleted")
    }

    /// A request the function cannot read is refused and the queue gives the ride up
    /// instead of retrying (4xx other than 404, 410, 426 and 429 is final).
    @Test func refusedBodyIsFinal() async throws {
        guard let endpoint = Self.endpoint else { return }
        let transport = HTTPUploadTransport(endpoint: endpoint)
        let outcome = try await transport.send(UploadRequest(call: .chunk, rideId: "x", seq: 0,
                                                             body: try Gzip.compress(Data("{\"a\":1}".utf8)),
                                                             bodyFile: nil))
        guard case let .answered(code, _, _) = outcome else {
            Issue.record("no answer")
            return
        }
        #expect(code == 422)
    }
}

private extension Int {
    /// Chunks needed for this many samples at `per` a chunk.
    func quotient(_ per: Int) -> Int { (self + per - 1) / per }
}
