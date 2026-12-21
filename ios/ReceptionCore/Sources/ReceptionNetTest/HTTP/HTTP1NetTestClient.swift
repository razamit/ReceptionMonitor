import Foundation
import ReceptionModel

/// The test client the app uses: a small HTTP/1.1 client over `ByteConnection`s (plan
/// section 3). On iOS the factory makes cellular-only `NWConnection`s, so the tests
/// measure the mobile network even when the phone joined the train Wi-Fi.
///
/// - Probe: GET /ping on a kept-alive connection. `latency_ms` is the time from sending
///   the request to having the response head. A new connection sets `conn_reused` false
///   and `connect_ms` to the time of resolve, connect and handshake. When a reused
///   connection turns out to be closed by the server before any response byte, the probe
///   tries once more on a new connection inside the same timeout.
/// - Download and upload each use their own connection and close it after, so a cut test
///   never leaves the probe connection half read.
/// - 204 (probe), 200 (download) and 204 (upload) pass. 429 and 5xx are endpoint trouble
///   (`endpoint`), other statuses are `http`, judged before any body is read.
/// - A download passes only with a body of exactly the requested size.
/// - An upload's bytes are those the Worker confirmed; a cut or failed upload reports 0
///   bytes and no kbps (`TransferResult.bytesConfirmed`).
///
/// Calls are meant to run one at a time (the `NetTestManager` does that).
public actor HTTP1NetTestClient: NetTestClient {
    private let endpoint: NetTestEndpoint
    private let factory: ByteConnectionFactory
    private var kept: HTTP1Stream?
    private var generator = SystemRandomNumberGenerator()

    public init(endpoint: NetTestEndpoint, factory: ByteConnectionFactory) {
        self.endpoint = endpoint
        self.factory = factory
    }

    /// True while a kept-alive probe connection is open (for tests).
    public var hasKeptConnection: Bool { kept != nil }

    public func close() async {
        kept?.connection.cancel()
        kept = nil
    }

    // MARK: Probe

    public func probe(timeoutS: Double) async -> ProbeResult {
        let scope = CancelScope()
        let path = EndpointPaths.ping + HTTPRequestBuilder.cacheBuster(using: &generator)
        let request = HTTPRequestBuilder.head(method: "GET", path: path, host: endpoint.hostHeader)
        let reusable = kept
        kept = nil
        var wire = 0
        let outcome: ProbeAttempt = await scope.run(deadline: timeoutS) {
            if let reusable {
                scope.attach(reusable.connection)
                let before = reusable.wireBytes  // the stream counts since it opened
                let first = await self.exchangeProbe(on: reusable, request: request, reused: true)
                wire += reusable.wireBytes - before
                guard case .stale = first, !scope.isCancelled else { return first }
            }
            let stream = HTTP1Stream(connection: self.factory.makeConnection(
                host: self.endpoint.host, port: self.endpoint.port, useTLS: self.endpoint.useTLS))
            scope.attach(stream.connection)
            let watch = Stopwatch()
            do {
                try await stream.connection.open()
            } catch {
                return .failed(Self.probeError(error))
            }
            let connectS = watch.elapsed
            var result = await self.exchangeProbe(on: stream, request: request, reused: false)
            wire += stream.wireBytes
            if case .passed(var record, let keep) = result {
                record.connectMs = roundedMs(connectS)
                result = .passed(record, keep: keep)
            }
            return result
        }
        switch outcome {
        case .passed(let record, let keep):
            // Detach under the scope's lock: a deadline timer that woke just now must not
            // cancel the connection after it is kept (review W20 finding 4).
            if let keep, scope.detach(keep.connection) { kept = keep } else { keep?.connection.cancel() }
            return ProbeResult(record: record, wireBytes: wire)
        case .failed(let error):
            scope.cancel(byDeadline: false)
            return ProbeResult(record: ProbeRecord(outcome: .failed(scope.didExpire ? .timeout : error)), wireBytes: wire)
        case .stale:
            scope.cancel(byDeadline: false)
            return ProbeResult(record: ProbeRecord(outcome: .failed(scope.didExpire ? .timeout : .other)), wireBytes: wire)
        }
    }

    private enum ProbeAttempt: Sendable {
        /// `keep` is the stream to keep alive, or nil when it must close.
        case passed(ProbeRecord, keep: HTTP1Stream?)
        case failed(ProbeError)
        /// A reused connection was closed before any response byte arrived.
        case stale
    }

    private nonisolated func exchangeProbe(on stream: HTTP1Stream, request: Data, reused: Bool) async -> ProbeAttempt {
        let receivedBefore = stream.bytesReceived
        let watch = Stopwatch()
        let head: HTTPResponseHead
        do {
            try await stream.send(request)
            head = try await stream.readHead()
        } catch {
            if reused, stream.bytesReceived == receivedBefore, let failure = error as? ConnectionFailure,
               failure == .closed || failure == .connect || failure == .other {
                stream.connection.cancel()
                return .stale
            }
            stream.connection.cancel()
            return .failed(Self.probeError(error))
        }
        let latencyS = watch.elapsed
        guard head.status == 204 else {
            // Endpoint or proxy trouble, judged from the status line alone: the body of a
            // 429 or 5xx is not read, so a large or endless one cannot turn it into a
            // network failure. The next probe starts on a new connection.
            stream.connection.cancel()
            return .failed(Self.statusError(head.status))
        }
        do {
            try await stream.discardBody(head.framing(), limit: 64 * 1024)
        } catch {
            stream.connection.cancel()
            return .failed(Self.probeError(error))
        }
        let keep = head.allowsReuse && !stream.hasBufferedBytes
        if !keep { stream.connection.cancel() }
        let colo = head.value("x-colo").flatMap { $0 == "unknown" ? nil : $0 }
        let record = ProbeRecord(outcome: .passed(latencyMs: roundedMs(latencyS), connReused: reused),
                                 colo: colo, asnGroup: head.value("x-asn-group"))
        return .passed(record, keep: keep ? stream : nil)
    }

    // MARK: Throughput

    public func download(bytes: Int, cutS: Double) async -> TransferResult {
        guard let objectPath = EndpointPaths.download(bytes) else {
            return TransferResult(bytes: 0, ms: 0, error: .other, wireBytes: 0)
        }
        let path = objectPath + HTTPRequestBuilder.cacheBuster(using: &generator)
        let request = HTTPRequestBuilder.head(method: "GET", path: path, host: endpoint.hostHeader)
        let stream = newStream()
        let scope = CancelScope()
        scope.attach(stream.connection)
        let progress = TransferProgress()
        let error: TestError? = await scope.run(deadline: cutS) {
            do {
                try await stream.connection.open()
                progress.markRequestSent()
                try await stream.send(request)
                let head = try await stream.readHead()
                guard head.status == 200 else { return Self.statusError(head.status).testError }
                let framing = try head.framing()
                // A body of the wrong size is not the test object (a proxy or portal page).
                if case .length(let length) = framing, length != bytes { return .http }
                // Reading stops at the requested size, so a longer body cannot run past
                // the planned budget.
                try await stream.discardBody(framing, limit: bytes) { progress.body = $0 }
                guard progress.body == bytes else { return .http }
                progress.markDone()
                return nil
            } catch {
                return Self.probeError(error).testError
            }
        }
        stream.connection.cancel()
        return progress.result(error: Self.finalError(error, scope: scope, bytes: progress.body),
                               wireBytes: stream.wireBytes)
    }

    public func upload(bytes: Int, cutS: Double) async -> TransferResult {
        let size = min(max(0, bytes), NetTestEndpoint.maxUploadBytes)
        let body = randomBody(size, using: &generator)
        let path = EndpointPaths.upload + HTTPRequestBuilder.cacheBuster(using: &generator)
        let request = HTTPRequestBuilder.head(method: "POST", path: path, host: endpoint.hostHeader, contentLength: size)
        let stream = newStream()
        let scope = CancelScope()
        scope.attach(stream.connection)
        let progress = TransferProgress()
        let error: TestError? = await scope.run(deadline: cutS) { [body] in
            do {
                try await stream.connection.open()
                progress.markRequestSent()
                try await stream.send(request)
                var offset = 0
                while offset < body.count {
                    let end = min(body.count, offset + 16 * 1024)
                    try await stream.send(body.subdata(in: offset..<end))
                    offset = end
                    progress.body = offset
                }
                let head = try await stream.readHead()
                guard head.status == 204 else { return Self.statusError(head.status).testError }
                // The Worker answers after reading the whole body, so the answer confirms
                // it; its own count wins when present.
                let counted = head.value("x-received-bytes").flatMap(Int.init).flatMap { $0 >= 0 ? $0 : nil }
                progress.confirm(counted ?? progress.body)
                progress.markDone()
                return nil
            } catch {
                return Self.probeError(error).testError
            }
        }
        stream.connection.cancel()
        // Without the Worker's answer only the handed over count is known, and that may
        // still have sat in the send buffer at the cut (review W20 finding 1): report
        // no bytes and no kbps. The handed over bytes still count for the budget.
        return progress.result(error: Self.finalError(error, scope: scope, bytes: progress.body),
                               wireBytes: stream.wireBytes, confirmedOnly: true)
    }

    private func newStream() -> HTTP1Stream {
        HTTP1Stream(connection: factory.makeConnection(host: endpoint.host, port: endpoint.port,
                                                       useTLS: endpoint.useTLS))
    }

    // MARK: Error mapping

    /// A test stopped by its cut deadline is `cut` when body bytes moved, else `timeout`.
    private static func finalError(_ error: TestError?, scope: CancelScope, bytes: Int) -> TestError? {
        guard scope.didExpire else { return error }
        return error == nil ? nil : (bytes > 0 ? .cut : .timeout)
    }

    static func statusError(_ status: Int) -> ProbeError {
        status == 429 || (500..<600).contains(status) ? .endpoint : .http
    }

    static func probeError(_ error: Error) -> ProbeError {
        if let failure = error as? ConnectionFailure { return failure.probeError }
        if error is HTTPMalformed { return .http }
        return .other
    }
}

/// Paths of the Worker routes.
enum EndpointPaths {
    static let ping = NetTestEndpoint.pingPath
    static let upload = NetTestEndpoint.uploadPath
    static func download(_ bytes: Int) -> String? { NetTestEndpoint.downloadPath(forBytes: bytes) }
}

/// Body bytes and timing of a transfer, written by the transfer and read after its cut.
final class TransferProgress: @unchecked Sendable {
    private let lock = NSLock()
    private var bodyBytes = 0
    private var confirmedBytes: Int?
    private var sentAt: ContinuousClock.Instant?
    private var doneAt: ContinuousClock.Instant?

    var body: Int {
        get { lock.lock(); defer { lock.unlock() }; return bodyBytes }
        set { lock.lock(); bodyBytes = newValue; lock.unlock() }
    }

    /// The peer confirmed `bytes` body bytes (upload).
    func confirm(_ bytes: Int) {
        lock.lock(); confirmedBytes = bytes; lock.unlock()
    }

    func markRequestSent() {
        lock.lock(); sentAt = .now; lock.unlock()
    }

    func markDone() {
        lock.lock(); doneAt = .now; lock.unlock()
    }

    /// Milliseconds from the request to the end (or to now, after a cut); 0 when the
    /// request was never sent. With `confirmedOnly` (upload) the bytes are the confirmed
    /// count, or 0 and unconfirmed when the peer never confirmed any.
    func result(error: TestError?, wireBytes: Int, confirmedOnly: Bool = false) -> TransferResult {
        lock.lock()
        let sent = sentAt
        let end = doneAt ?? .now
        let bytes = confirmedOnly ? (confirmedBytes ?? 0) : bodyBytes
        let confirmed = !confirmedOnly || confirmedBytes != nil
        lock.unlock()
        var ms = 0
        if let sent {
            let d = end - sent
            ms = wholeMs(Double(d.components.seconds) + Double(d.components.attoseconds) / 1e18)
        }
        return TransferResult(bytes: bytes, ms: ms, error: error, wireBytes: wireBytes, bytesConfirmed: confirmed)
    }
}
