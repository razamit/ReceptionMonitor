import Foundation
import ReceptionRecorder
import Testing
@testable import ReceptionUpload

/// The portable part of the background transport: answers that came after the queue
/// stopped waiting are kept per request key, survive an app start, expire, and are
/// dropped with a rider delete. Network errors are never kept.
@Suite struct LateResultJournalTests {
    @Test func keepsAnswersAcrossStartsAndExpires() throws {
        let url = TestSupport.tempDir().appendingPathComponent("late.json")
        let t0 = Date(timeIntervalSince1970: 1_800_000_000)
        let a = LateResultJournal(url: url, protection: NoStorageProtection(), maxAgeS: 3600)
        let ok = TransportOutcome.answered(status: 200, body: Data(#"{"status":"stored"}"#.utf8), retryAfterHeader: nil)
        a.record(key: "r1|chunk|0", outcome: ok, at: t0)
        a.record(key: "r1|finish|-", outcome: .noAnswer, at: t0)
        a.record(key: "r2|chunk|0", outcome: ok, at: t0)
        a.record(key: "r3|chunk|1", outcome: ok, at: t0)
        #expect(a.count == 3)
        let b = LateResultJournal(url: url, protection: NoStorageProtection(), maxAgeS: 3600)
        #expect(b.take(key: "r1|chunk|0", now: t0.addingTimeInterval(10)) == ok)
        #expect(b.take(key: "r1|chunk|0", now: t0.addingTimeInterval(10)) == nil)
        #expect(b.take(key: "r2|chunk|0", now: t0.addingTimeInterval(3601)) == nil)
        b.drop(rideId: "r3")
        #expect(b.count == 0)
        #expect(LateResultJournal(url: url, protection: NoStorageProtection()).count == 0)
    }

    @Test func requestKeysNameRideCallAndSeq() {
        let r = UploadRequest(call: .chunk, rideId: "abc", seq: 3, body: Data(), bodyFile: nil)
        #expect(r.key == "abc|chunk|3")
        #expect(UploadRequest(call: .finish, rideId: "abc", seq: nil, body: Data(), bodyFile: nil).key == "abc|finish|-")
    }

    @Test func endpointRequestsCarryNoIdentifiers() throws {
        let e = try #require(IngestEndpoint(baseURL: "https://example.test/functions/v1/ingest/"))
        let r = e.request(for: .chunk)
        #expect(r.url?.absoluteString == "https://example.test/functions/v1/ingest/v1/chunk")
        #expect(r.httpMethod == "POST")
        #expect(r.value(forHTTPHeaderField: "Content-Encoding") == "gzip")
        #expect(r.value(forHTTPHeaderField: "Content-Type") == "application/json")
        #expect(IngestEndpoint(baseURL: "ftp://x") == nil)
        #expect(IngestEndpoint(baseURL: "not a url") == nil)
    }
}
