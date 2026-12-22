import Foundation
#if canImport(FoundationNetworking)
import FoundationNetworking
#endif
#if canImport(Glibc)
import Glibc
#else
import Darwin
#endif
import Testing
@testable import ReceptionUpload

/// What leaves the phone besides the body (should-fix 7), and what a stopped transport
/// may still start (should-fix 12).
@Suite struct TransportRuleTests {
    /// Answers one request per connection with a fixed response and keeps its head.
    final class TinyServer: @unchecked Sendable {
        let port: UInt16
        private let fd: Int32
        private let lock = NSLock()
        private var _heads: [String] = []
        var heads: [String] { lock.withLock { _heads } }

        init(_ response: String) throws {
            #if canImport(Glibc)
            let fd = socket(AF_INET, Int32(SOCK_STREAM.rawValue), 0)
            #else
            let fd = socket(AF_INET, SOCK_STREAM, 0)
            #endif
            var addr = sockaddr_in()
            addr.sin_family = sa_family_t(AF_INET)
            addr.sin_addr.s_addr = inet_addr("127.0.0.1")
            var size = socklen_t(MemoryLayout<sockaddr_in>.size)
            let bound = withUnsafeMutablePointer(to: &addr) {
                $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { p in
                    bind(fd, p, size) == 0 && listen(fd, 8) == 0 && getsockname(fd, p, &size) == 0
                }
            }
            guard bound else { throw CocoaError(.fileReadUnknown) }
            self.fd = fd
            port = UInt16(bigEndian: addr.sin_port)
            Thread.detachNewThread { [self] in serve(response) }
        }

        private func serve(_ response: String) {
            for _ in 0..<4 {
                let c = accept(fd, nil, nil)
                guard c >= 0 else { return }
                var bytes = [UInt8](repeating: 0, count: 65_536)
                let n = read(c, &bytes, bytes.count)
                let text = String(decoding: bytes.prefix(max(0, n)), as: UTF8.self)
                lock.withLock { _heads.append(text.components(separatedBy: "\r\n\r\n")[0]) }
                _ = response.withCString { write(c, $0, strlen($0)) }
                shutdown(c, Int32(SHUT_WR))
                usleep(50_000)
                close(c)
            }
        }
    }

    static func chunk(_ ride: String = "ride-1") -> UploadRequest {
        UploadRequest(call: .chunk, rideId: ride, seq: 0, body: Data("x".utf8), bodyFile: nil)
    }

    /// On the wire: the fixed language and user agent, and nothing of the phone's own.
    @Test func headersOnTheWireAreFixed() async throws {
        let server = try TinyServer("HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\n{}")
        let endpoint = try #require(IngestEndpoint(baseURL: "http://127.0.0.1:\(server.port)/ingest"))
        let outcome = try await HTTPUploadTransport(endpoint: endpoint).send(Self.chunk())
        #expect(outcome == .answered(status: 200, body: Data("{}".utf8), retryAfterHeader: nil))
        let lines = try #require(server.heads.first).lowercased().components(separatedBy: "\r\n")
        #expect(lines.filter { $0.hasPrefix("accept-language:") } == ["accept-language: en"])
        #expect(lines.filter { $0.hasPrefix("user-agent:") } == ["user-agent: receptionmonitor"])
        let known: Set = ["host", "accept", "accept-encoding", "accept-language", "user-agent", "connection",
                          "content-type", "content-encoding", "content-length"]
        let names = Set(lines.dropFirst().compactMap { $0.split(separator: ":").first.map(String.init) })
        #expect(names.isSubset(of: known), "\(names.subtracting(known))")
    }

    /// A redirect is not followed: the other host sees nothing.
    @Test func redirectsAreRefused() async throws {
        let other = try TinyServer("HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\n{}")
        let server = try TinyServer("HTTP/1.1 307 Temporary Redirect\r\nLocation: http://127.0.0.1:\(other.port)/x\r\n"
            + "Content-Length: 0\r\nConnection: close\r\n\r\n")
        let endpoint = try #require(IngestEndpoint(baseURL: "http://127.0.0.1:\(server.port)/ingest"))
        let outcome = try await HTTPUploadTransport(endpoint: endpoint).send(Self.chunk())
        #expect(outcome == .answered(status: 307, body: Data(), retryAfterHeader: nil))
        #expect(server.heads.count == 1)
        #expect(other.heads.isEmpty)
    }

    /// The background session cannot refuse; an answer from another address counts as 308.
    @Test func anAnswerFromAnotherAddressIsNotTaken() throws {
        let endpoint = try #require(IngestEndpoint(baseURL: "https://a.invalid/ingest"))
        func outcome(_ url: String) -> TransportOutcome {
            endpoint.outcome(of: .chunk, response: HTTPURLResponse(url: URL(string: url)!, statusCode: 200,
                                                                    httpVersion: nil, headerFields: nil), body: Data("{}".utf8))
        }
        #expect(outcome("https://a.invalid/ingest/v1/chunk") == UploadQueueTests.answer(200))
        for url in ["https://b.invalid/ingest/v1/chunk", "http://a.invalid/ingest/v1/chunk", "https://a.invalid/other"] {
            #expect(outcome(url) == .answered(status: 308, body: Data(), retryAfterHeader: nil))
        }
        #expect(endpoint.outcome(of: .chunk, response: nil, body: Data()) == .noAnswer)
    }

    @Test func aStoppedTransportStartsOnlyDeletesOfTheRide() {
        let stops = UploadStopList()
        func starts(_ r: UploadRequest, _ ticket: Int) -> Bool {
            var began = false
            let ok = stops.start(r, ticket: ticket) { began = true }
            #expect(ok == began)
            return ok
        }
        let delete = UploadRequest(call: .delete, rideId: "a", seq: nil, body: Data(), bodyFile: nil)
        let early = stops.ticket()
        #expect(starts(Self.chunk("a"), early))
        stops.stop(rideId: "a")
        #expect(!starts(Self.chunk("a"), stops.ticket()))
        #expect(starts(delete, stops.ticket()))
        #expect(starts(Self.chunk("b"), early))
        stops.stopUploads()
        #expect(!starts(Self.chunk("b"), early), "came in before the stop")
        #expect(starts(Self.chunk("b"), stops.ticket()), "a later one may start")
        #expect(starts(delete, early))
        #expect(UploadRequest.isUpload(key: Self.chunk().key) && !UploadRequest.isUpload(key: delete.key))
        #expect(!UploadRequest.isUpload(key: "something else"))
    }

    /// Keeps every request open until it is answered or cancelled.
    final class OpenProtocol: URLProtocol, @unchecked Sendable {
        private static let lock = NSLock()
        nonisolated(unsafe) private static var open: [String: OpenProtocol] = [:]

        static func isOpen(_ call: UploadCall) -> Bool { lock.withLock { open[call.rawValue] != nil } }
        static func answer(_ call: UploadCall) {
            guard let p = lock.withLock({ open.removeValue(forKey: call.rawValue) }) else { return }
            let r = HTTPURLResponse(url: p.request.url!, statusCode: 200, httpVersion: "HTTP/1.1", headerFields: nil)!
            p.client?.urlProtocol(p, didReceive: r, cacheStoragePolicy: .notAllowed)
            p.client?.urlProtocolDidFinishLoading(p)
        }

        override class func canInit(with request: URLRequest) -> Bool { true }
        override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }
        override func startLoading() { Self.lock.withLock { Self.open[request.url!.lastPathComponent] = self } }
        override func stopLoading() {}
    }

    /// The rider deletes a ride whose delete call is already out (R6): that call goes on,
    /// while a chunk of the ride is cancelled.
    @Test func cancellingARideLeavesItsDeleteCallAlone() async throws {
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [OpenProtocol.self]
        let endpoint = try #require(IngestEndpoint(baseURL: "https://ingest.invalid/ingest"))
        let transport = HTTPUploadTransport(endpoint: endpoint, session: URLSession(configuration: config))
        async let chunk = transport.send(Self.chunk("a"))
        async let delete = transport.send(UploadRequest(call: .delete, rideId: "a", seq: nil, body: Data("x".utf8),
                                                        bodyFile: nil))
        while !OpenProtocol.isOpen(.chunk) || !OpenProtocol.isOpen(.delete) { try await Task.sleep(nanoseconds: 1_000_000) }
        await transport.cancel(rideId: "a")
        #expect(try await chunk == .noAnswer)
        OpenProtocol.answer(.delete)
        #expect(try await delete == .answered(status: 200, body: Data(), retryAfterHeader: nil))
    }

    /// Cancelling one ride leaves the request of another one alone.
    @Test func cancellingARideLeavesOtherRidesAlone() async throws {
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [OpenProtocol.self]
        let endpoint = try #require(IngestEndpoint(baseURL: "https://ingest.invalid/ingest"))
        let transport = HTTPUploadTransport(endpoint: endpoint, session: URLSession(configuration: config))
        let request = UploadRequest(call: .finish, rideId: "b", seq: nil, body: Data("x".utf8), bodyFile: nil)
        async let finish = transport.send(request)
        while !OpenProtocol.isOpen(.finish) { try await Task.sleep(nanoseconds: 1_000_000) }
        await transport.cancel(rideId: "a")
        OpenProtocol.answer(.finish)
        #expect(try await finish == .answered(status: 200, body: Data(), retryAfterHeader: nil))
    }

    /// The transport goes by the ticket the queue took before it asked the gate (R3).
    @Test func aChunkWithATicketFromBeforeAStopIsRefused() async throws {
        let server = try TinyServer("HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\n{}")
        let endpoint = try #require(IngestEndpoint(baseURL: "http://127.0.0.1:\(server.port)/ingest"))
        let transport = HTTPUploadTransport(endpoint: endpoint)
        var chunk = Self.chunk()
        chunk.ticket = transport.uploadTicket()
        await transport.cancelUploads()
        #expect(try await transport.send(chunk) == .noAnswer)
        #expect(server.heads.isEmpty)
        chunk.ticket = transport.uploadTicket()
        #expect(try await transport.send(chunk) == .answered(status: 200, body: Data("{}".utf8), retryAfterHeader: nil))
    }
}
