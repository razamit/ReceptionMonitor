import Foundation
import Testing
import ReceptionModel
@testable import ReceptionNetTest

@Suite struct HTTP1ProbeTests {
    let endpoint = NetTestEndpoint(scheme: .https, host: "rm-test.example")

    @Test func firstProbeConnectsThenReuses() async throws {
        let conn = ScriptedConnection(replies: [.bytes(Responses.ping()), .bytes(Responses.ping(colo: "FRA", asn: "partner"))])
        let factory = ScriptedFactory([conn])
        let client = HTTP1NetTestClient(endpoint: endpoint, factory: factory)

        let first = await client.probe(timeoutS: 3)
        guard case .passed(let latency, let reused) = first.record.outcome else {
            Issue.record("first probe failed: \(first.record)")
            return
        }
        #expect(!reused && latency >= 0)
        #expect(first.record.connectMs != nil)
        #expect(first.record.colo == "TLV" && first.record.asnGroup == "cellcom")
        #expect(first.wireBytes > 100)

        let second = await client.probe(timeoutS: 3)
        guard case .passed(_, let reused2) = second.record.outcome else {
            Issue.record("second probe failed")
            return
        }
        #expect(reused2 && second.record.connectMs == nil)
        // Each probe counts its own bytes, not the connection's running total.
        #expect(abs(second.wireBytes - first.wireBytes) < 20)
        #expect(second.record.colo == "FRA" && second.record.asnGroup == "partner")
        #expect(factory.connections.count == 1)
        let kept = await client.hasKeptConnection
        #expect(kept)

        let text = conn.sentText
        #expect(text.hasPrefix("GET /ping?r="))
        #expect(text.contains("\r\nHost: rm-test.example\r\n"))
        #expect(text.contains("User-Agent: ReceptionMonitor/1\r\n"))
        #expect(text.components(separatedBy: "GET /ping").count == 3)
    }

    @Test func unknownColoIsLeftOut() async {
        let client = HTTP1NetTestClient(endpoint: endpoint, factory: ScriptedFactory([
            ScriptedConnection(replies: [.bytes(Responses.ping(colo: "unknown", asn: "other"))]),
        ]))
        let result = await client.probe(timeoutS: 3)
        #expect(result.record.colo == nil && result.record.asnGroup == "other")
    }

    @Test func staleKeptConnectionIsReplacedOnce() async {
        let first = ScriptedConnection(replies: [.bytes(Responses.ping()), .close])
        let second = ScriptedConnection(replies: [.bytes(Responses.ping())])
        let factory = ScriptedFactory([first, second])
        let client = HTTP1NetTestClient(endpoint: endpoint, factory: factory)
        _ = await client.probe(timeoutS: 3)
        let result = await client.probe(timeoutS: 3)
        guard case .passed(_, let reused) = result.record.outcome else {
            Issue.record("expected a pass on the new connection, got \(result.record)")
            return
        }
        #expect(!reused && result.record.connectMs != nil)
        #expect(factory.connections.count == 2 && first.wasCancelled)
    }

    @Test func freshConnectionClosedIsAFailure() async {
        let client = HTTP1NetTestClient(endpoint: endpoint, factory: ScriptedFactory([ScriptedConnection(replies: [.close])]))
        let result = await client.probe(timeoutS: 3)
        #expect(result.record.outcome == .failed(.other))
    }

    @Test(arguments: [(429, ProbeError.endpoint), (503, .endpoint), (500, .endpoint), (404, .http), (200, .http), (302, .http)])
    func statusMapping(status: Int, expected: ProbeError) async {
        let conn = ScriptedConnection(replies: [.bytes(Responses.status(status, body: "<html>error 1027</html>"))])
        let client = HTTP1NetTestClient(endpoint: endpoint, factory: ScriptedFactory([conn]))
        let result = await client.probe(timeoutS: 3)
        #expect(result.record.outcome == .failed(expected))
        let kept = await client.hasKeptConnection
        #expect(!kept && conn.wasCancelled)
    }

    @Test(arguments: [ConnectionFailure.noNetwork, .dns, .connect, .tls, .other])
    func openFailures(failure: ConnectionFailure) async {
        let client = HTTP1NetTestClient(endpoint: endpoint, factory: ScriptedFactory([
            ScriptedConnection(replies: [], openFailure: failure),
        ]))
        let result = await client.probe(timeoutS: 3)
        let expected: ProbeError = switch failure {
        case .noNetwork: .noNetwork
        case .dns: .dns
        case .connect: .connect
        case .tls: .tls
        default: .other
        }
        #expect(result.record.outcome == .failed(expected))
    }

    @Test func connectionCloseIsNotKept() async {
        let conn = ScriptedConnection(replies: [.bytes(Responses.ping(extra: "Connection: close\r\n"))])
        let client = HTTP1NetTestClient(endpoint: endpoint, factory: ScriptedFactory([conn]))
        let result = await client.probe(timeoutS: 3)
        #expect(result.record.probeOk)
        let kept = await client.hasKeptConnection
        #expect(!kept && conn.wasCancelled)
    }

    @Test func hangingProbeTimesOut() async {
        let conn = ScriptedConnection(replies: [.bytesThenHang(Data("HTTP/1.1 204".utf8))])
        let client = HTTP1NetTestClient(endpoint: endpoint, factory: ScriptedFactory([conn]))
        let watch = Stopwatch()
        let result = await client.probe(timeoutS: 0.3)
        #expect(result.record.outcome == .failed(.timeout))
        #expect(watch.elapsed < 2)
        let kept = await client.hasKeptConnection
        #expect(conn.wasCancelled && !kept)
    }

    @Test(arguments: ["HTTP/1.1 2O4 No\r\n\r\n", "SPDY 204\r\n\r\n", "HTTP/1.1 200 OK\r\nContent-Length: x\r\n\r\n",
                      "HTTP/1.1 204 OK\r\nbad header\r\n\r\n"])
    func malformedIsHTTP(raw: String) async {
        let client = HTTP1NetTestClient(endpoint: endpoint, factory: ScriptedFactory([
            ScriptedConnection(replies: [.bytes(Data(raw.utf8))]),
        ]))
        let result = await client.probe(timeoutS: 3)
        #expect(result.record.outcome == .failed(.http))
    }

    @Test func oversizedHeadIsHTTP() async {
        let huge = "HTTP/1.1 204 No Content\r\nX-Pad: " + String(repeating: "a", count: 20_000) + "\r\n\r\n"
        let client = HTTP1NetTestClient(endpoint: endpoint, factory: ScriptedFactory([
            ScriptedConnection(replies: [.bytes(Data(huge.utf8))]),
        ]))
        let outcome = await client.probe(timeoutS: 3).record.outcome
        #expect(outcome == .failed(.http))
    }

    @Test func cancellingTheCallerEndsTheProbe() async {
        let conn = ScriptedConnection(replies: [])  // no answer ever
        let client = HTTP1NetTestClient(endpoint: endpoint, factory: ScriptedFactory([conn]))
        let task = Task { await client.probe(timeoutS: 30) }
        try? await Task.sleep(nanoseconds: 100_000_000)
        let watch = Stopwatch()
        task.cancel()
        let result = await task.value
        #expect(watch.elapsed < 2)
        #expect(!result.record.probeOk && conn.wasCancelled)
    }
}

@Suite struct HTTP1TransferTests {
    let endpoint = NetTestEndpoint(scheme: .https, host: "rm-test.example")

    @Test(arguments: [(false, UInt64(1)), (false, 2), (true, 3), (true, 4), (true, 5)])
    func downloadCountsBody(chunked: Bool, seed: UInt64) async {
        let conn = ScriptedConnection(replies: [.bytes(Responses.download(1_048_576, chunked: chunked))], seed: seed)
        let client = HTTP1NetTestClient(endpoint: endpoint, factory: ScriptedFactory([conn]))
        let result = await client.download(bytes: 1_048_576, cutS: 5)
        #expect(result.error == nil)
        #expect(result.bytes == 1_048_576)
        #expect(result.wireBytes > 1_048_576)
        #expect(conn.sentText.hasPrefix("GET /down-1m.bin?r="))
        #expect(conn.wasCancelled)  // its own connection, closed after
    }

    @Test func downloadOfUnknownSizeIsOther() async {
        let client = HTTP1NetTestClient(endpoint: endpoint, factory: ScriptedFactory([]))
        let result = await client.download(bytes: 1234, cutS: 5)
        #expect(result == TransferResult(bytes: 0, ms: 0, error: .other, wireBytes: 0))
    }

    @Test func downloadCutKeepsBytesSoFar() async {
        let partial = Data("HTTP/1.1 200 OK\r\nContent-Length: 1048576\r\n\r\n".utf8) + Data(repeating: 1, count: 300_000)
        let conn = ScriptedConnection(replies: [.bytesThenHang(partial)])
        let client = HTTP1NetTestClient(endpoint: endpoint, factory: ScriptedFactory([conn]))
        let result = await client.download(bytes: 1_048_576, cutS: 0.4)
        #expect(result.error == .cut)
        #expect(result.bytes == 300_000)
        #expect(result.ms >= 300 && result.ms < 2000)
        #expect(result.kbps != nil && result.kbps! > 0)
    }

    @Test func downloadWithNoBytesIsTimeout() async {
        let client = HTTP1NetTestClient(endpoint: endpoint, factory: ScriptedFactory([ScriptedConnection(replies: [])]))
        let result = await client.download(bytes: 4_194_304, cutS: 0.3)
        #expect(result.error == .timeout && result.bytes == 0)
    }

    @Test func downloadEndpointTrouble() async {
        let client = HTTP1NetTestClient(endpoint: endpoint, factory: ScriptedFactory([
            ScriptedConnection(replies: [.bytes(Responses.status(503))]),
        ]))
        let result = await client.download(bytes: 1_048_576, cutS: 5)
        #expect(result.error == .endpoint && result.bytes == 0)
    }

    @Test func downloadNoNetwork() async {
        let client = HTTP1NetTestClient(endpoint: endpoint, factory: ScriptedFactory([
            ScriptedConnection(replies: [], openFailure: .noNetwork),
        ]))
        let result = await client.download(bytes: 1_048_576, cutS: 5)
        #expect(result == TransferResult(bytes: 0, ms: 0, error: .noNetwork, wireBytes: 0))
        #expect(result.kbps == nil)
    }

    @Test func uploadSendsBodyAndTakesWorkerCount() async {
        let conn = ScriptedConnection(replies: [.bytes(Responses.uploaded(262_144))])
        let client = HTTP1NetTestClient(endpoint: endpoint, factory: ScriptedFactory([conn]))
        let result = await client.upload(bytes: 262_144, cutS: 5)
        #expect(result.error == nil && result.bytes == 262_144)
        let text = conn.sentText
        #expect(text.hasPrefix("POST /up?r="))
        #expect(text.contains("Content-Length: 262144\r\n"))
        let headEnd = conn.sent.range(of: Data("\r\n\r\n".utf8))!.upperBound
        #expect(conn.sent.count - headEnd == 262_144)
    }

    @Test func uploadIsCappedAtTheWorkerLimit() async {
        let conn = ScriptedConnection(replies: [.bytes(Responses.uploaded(1_048_576))])
        let client = HTTP1NetTestClient(endpoint: endpoint, factory: ScriptedFactory([conn]))
        _ = await client.upload(bytes: 5_000_000, cutS: 5)
        #expect(conn.sentText.contains("Content-Length: 1048576\r\n"))
    }

    @Test func uploadCutReportsOnlyConfirmedBytes() async {
        // A slow link: 16 KiB per send, 50 ms each, about 6 sends fit in 0.3 s. The
        // Worker never answers, so nothing is confirmed.
        let conn = ScriptedConnection(replies: [.bytes(Responses.uploaded(262_144))], sendDelayNs: 50_000_000)
        let client = HTTP1NetTestClient(endpoint: endpoint, factory: ScriptedFactory([conn]))
        let result = await client.upload(bytes: 262_144, cutS: 0.3)
        #expect(result.error == .cut)
        #expect(result.bytes == 0 && result.kbps == nil && !result.bytesConfirmed)
        #expect(result.ms >= 250 && result.ms < 2000)
        // The handed over bytes still count for the budget.
        #expect(result.wireBytes > 16_384 && result.wireBytes < 262_144)
    }
}

@Suite struct HTTPHeadTests {
    @Test func framingRules() throws {
        func head(_ status: Int, _ headers: [(String, String)]) -> HTTPResponseHead {
            HTTPResponseHead(version: "HTTP/1.1", status: status, headers: headers.map { ($0.0.lowercased(), $0.1) })
        }
        #expect(try head(204, [("content-length", "10")]).framing() == .none)
        #expect(try head(304, []).framing() == .none)
        #expect(try head(200, [("content-length", "10")]).framing() == .length(10))
        #expect(try head(200, [("content-length", "10, 10")]).framing() == .length(10))
        #expect(throws: HTTPMalformed.self) { try head(200, [("content-length", "10, 11")]).framing() }
        #expect(throws: HTTPMalformed.self) { try head(200, [("content-length", "-1")]).framing() }
        #expect(try head(200, [("transfer-encoding", "gzip, chunked"), ("content-length", "5")]).framing() == .chunked)
        #expect(try head(200, [("transfer-encoding", "gzip")]).framing() == .untilClose)
        #expect(try head(200, []).framing() == .untilClose)
    }

    @Test func reuseRules() throws {
        #expect(try HTTPResponseHead.parse(Data("HTTP/1.1 204 No Content".utf8)).allowsReuse)
        #expect(!(try HTTPResponseHead.parse(Data("HTTP/1.1 204 X\r\nConnection: Close".utf8)).allowsReuse))
        #expect(!(try HTTPResponseHead.parse(Data("HTTP/1.0 204 X".utf8)).allowsReuse))
        #expect(try HTTPResponseHead.parse(Data("HTTP/1.0 204 X\r\nConnection: keep-alive".utf8)).allowsReuse)
    }

    @Test func headerNamesAreCaseInsensitive() throws {
        let head = try HTTPResponseHead.parse(Data("HTTP/1.1 204 No Content\r\nX-ASN-Group:  cellcom \r\nx-colo:TLV".utf8))
        #expect(head.value("X-Asn-Group") == "cellcom" && head.value("X-Colo") == "TLV")
    }

    @Test func requestHead() {
        let text = String(decoding: HTTPRequestBuilder.head(method: "POST", path: "/up", host: "h:8", contentLength: 5), as: UTF8.self)
        #expect(text == "POST /up HTTP/1.1\r\nHost: h:8\r\nUser-Agent: ReceptionMonitor/1\r\nAccept: */*\r\nCache-Control: no-cache\r\n"
            + "Content-Type: application/octet-stream\r\nContent-Length: 5\r\n\r\n")
    }
}

extension ProbeRecord {
    var probeOk: Bool {
        if case .passed = outcome { return true }
        return false
    }
}
