import Foundation
import Testing
import ReceptionModel
@testable import ReceptionNetTest

/// Review W20 findings 1, 4, 5 and 6: confirmed upload bytes, the kept connection and the
/// deadline timer, status before body, and the download size.
@Suite struct TransferEdgeTests {
    let endpoint = NetTestEndpoint(scheme: .https, host: "rm-test.example")

    @Test func uploadSwallowedByTheSendBufferIsNotCountedAsSent() async {
        // The failure case from the review: every send returns at once (the body fits in
        // the socket buffer), the answer never comes, the cut fires.
        let conn = ScriptedConnection(replies: [])
        let client = HTTP1NetTestClient(endpoint: endpoint, factory: ScriptedFactory([conn]))
        let result = await client.upload(bytes: 262_144, cutS: 0.3)
        #expect(result.error == .cut)
        #expect(result.bytes == 0 && result.kbps == nil && !result.bytesConfirmed)
        #expect(result.direction == ThroughputRecord.Direction(bytes: 0, ms: result.ms, kbps: nil))
        #expect(result.wireBytes > 262_144)
        #expect(conn.wasCancelled)
    }

    @Test func uploadCutByThePeerIsNotCountedAsSent() async {
        let conn = ScriptedConnection(replies: [.close])
        let client = HTTP1NetTestClient(endpoint: endpoint, factory: ScriptedFactory([conn]))
        let result = await client.upload(bytes: 262_144, cutS: 2)
        #expect(result.error == .other)
        #expect(result.bytes == 0 && result.kbps == nil)
    }

    @Test func uploadEndpointTroubleHasNoBytes() async {
        let conn = ScriptedConnection(replies: [.bytes(Responses.status(503))])
        let client = HTTP1NetTestClient(endpoint: endpoint, factory: ScriptedFactory([conn]))
        let result = await client.upload(bytes: 262_144, cutS: 2)
        #expect(result.error == .endpoint && result.bytes == 0 && result.kbps == nil)
    }

    @Test func uploadAnswerWithoutCountConfirmsTheWholeBody() async {
        let conn = ScriptedConnection(replies: [.bytes(Data("HTTP/1.1 204 No Content\r\n\r\n".utf8))])
        let client = HTTP1NetTestClient(endpoint: endpoint, factory: ScriptedFactory([conn]))
        let result = await client.upload(bytes: 262_144, cutS: 2)
        #expect(result.error == nil && result.bytes == 262_144 && result.bytesConfirmed)
    }

    @Test(arguments: [429, 503])
    func probeStatusIsJudgedBeforeTheBody(status: Int) async {
        // A body that never ends, and one over the 64 KiB probe limit.
        let hanging = Data("HTTP/1.1 \(status) X\r\nContent-Length: 1000000\r\n\r\n<html>".utf8)
        let large = Data("HTTP/1.1 \(status) X\r\nContent-Length: 200000\r\n\r\n".utf8) + Data(repeating: 0x41, count: 200_000)
        for reply in [ScriptedConnection.Reply.bytesThenHang(hanging), .bytes(large)] {
            let client = HTTP1NetTestClient(endpoint: endpoint, factory: ScriptedFactory([ScriptedConnection(replies: [reply])]))
            let watch = Stopwatch()
            let result = await client.probe(timeoutS: 3)
            #expect(result.record.outcome == .failed(.endpoint))
            #expect(watch.elapsed < 1)
        }
    }

    @Test func downloadOfTheWrongLengthIsHTTPWithoutReadingIt() async {
        let conn = ScriptedConnection(replies: [.bytesThenHang(Responses.download(2000))])
        let client = HTTP1NetTestClient(endpoint: endpoint, factory: ScriptedFactory([conn]))
        let result = await client.download(bytes: 1_048_576, cutS: 3)
        #expect(result.error == .http && result.bytes == 0)
    }

    @Test(arguments: [false, true])
    func downloadLongerThanAskedStopsAtTheSize(chunked: Bool) async {
        let reply: Data
        if chunked {
            reply = Responses.download(1_500_000, chunked: true)
        } else {
            reply = Data("HTTP/1.1 200 OK\r\nConnection: close\r\n\r\n".utf8) + Data(repeating: 1, count: 1_500_000)
        }
        let conn = ScriptedConnection(replies: [.bytesThenHang(reply)])
        let client = HTTP1NetTestClient(endpoint: endpoint, factory: ScriptedFactory([conn]))
        let watch = Stopwatch()
        let result = await client.download(bytes: 1_048_576, cutS: 3)
        #expect(result.error == .http)
        #expect(result.bytes <= 1_048_576)
        #expect(result.wireBytes < 1_048_576 + 2 * HTTP1Stream.readSize)
        #expect(watch.elapsed < 2)
    }

    @Test func downloadShorterThanAskedIsHTTP() async {
        let reply = Data("HTTP/1.1 200 OK\r\nConnection: close\r\n\r\n".utf8) + Data(repeating: 1, count: 5000)
        let conn = ScriptedConnection(replies: [.bytesThenClose(reply)])
        let client = HTTP1NetTestClient(endpoint: endpoint, factory: ScriptedFactory([conn]))
        let result = await client.download(bytes: 1_048_576, cutS: 3)
        #expect(result.error == .http && result.bytes == 5000)
    }
}

@Suite struct CancelScopeTests {
    @Test func aDetachedConnectionSurvivesALateDeadline() {
        let scope = CancelScope()
        let conn = ScriptedConnection(replies: [])
        scope.attach(conn)
        #expect(scope.detach(conn))
        scope.cancel(byDeadline: true)  // the timer that already woke
        #expect(!conn.wasCancelled && scope.didExpire)
    }

    @Test func detachAfterTheDeadlineRefusesTheConnection() {
        let scope = CancelScope()
        let conn = ScriptedConnection(replies: [])
        scope.attach(conn)
        scope.cancel(byDeadline: true)
        #expect(!scope.detach(conn) && conn.wasCancelled)
    }

    @Test func offCellularLogCountsByInterface() {
        let log = OffCellularLog()
        log.record(.wifi)
        log.record(.wifi)
        log.record(.other)
        #expect(log.counts == [.wifi: 2, .other: 1])
    }
}
