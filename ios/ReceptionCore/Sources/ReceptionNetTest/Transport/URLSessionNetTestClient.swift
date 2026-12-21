import Foundation
#if canImport(FoundationNetworking)
import FoundationNetworking
#endif
import ReceptionModel

/// The portable test client on `URLSession`. It runs on Linux (tests) and on Apple
/// platforms, but it cannot force the cellular interface: on a phone in the train Wi-Fi
/// it measures the Wi-Fi. The app uses `HTTP1NetTestClient` with
/// `CellularConnectionFactory`; this one is the fallback if the `NWConnection` route
/// fails on devices, and the simulator's client.
///
/// Timing comes from `URLSessionTaskMetrics` where the platform reports them (Apple):
/// request start to response start for latency, connect start to end for `connect_ms`,
/// and `isReusedConnection` for `conn_reused`. Linux Foundation reports no transaction
/// metrics; there latency is measured around the task, `conn_reused` is reported false and
/// `connect_ms` is left out. Those Linux values never reach a ride: the app is iOS only.
public final class URLSessionNetTestClient: NetTestClient, @unchecked Sendable {
    private let endpoint: NetTestEndpoint
    private let session: URLSession
    private let delegate = SessionDelegate()

    public init(endpoint: NetTestEndpoint) {
        self.endpoint = endpoint
        let config = URLSessionConfiguration.ephemeral
        config.urlCache = nil
        config.requestCachePolicy = .reloadIgnoringLocalAndRemoteCacheData
        config.httpShouldSetCookies = false
        config.httpMaximumConnectionsPerHost = 2
        #if canImport(Darwin)
        config.allowsCellularAccess = true
        config.allowsExpensiveNetworkAccess = true
        config.allowsConstrainedNetworkAccess = true
        config.waitsForConnectivity = false
        #endif
        session = URLSession(configuration: config, delegate: delegate, delegateQueue: nil)
    }

    deinit { session.invalidateAndCancel() }

    public func close() async {
        // URLSession keeps its own connection pool; there is nothing to close per call.
    }

    public func probe(timeoutS: Double) async -> ProbeResult {
        let request = makeRequest(EndpointPaths.ping, method: "GET", timeoutS: timeoutS)
        let outcome = await run(request, body: nil, deadlineS: timeoutS)
        let wire = outcome.estimatedWireBytes
        if let error = outcome.failure {
            let mapped: ProbeError = outcome.expired ? .timeout : error
            return ProbeResult(record: ProbeRecord(outcome: .failed(mapped)), wireBytes: wire)
        }
        guard let status = outcome.status, status == 204 else {
            let mapped = outcome.status.map(HTTP1NetTestClient.statusError) ?? .http
            return ProbeResult(record: ProbeRecord(outcome: .failed(mapped)), wireBytes: wire)
        }
        let reused = outcome.metrics?.reused ?? false
        let latencyS = outcome.metrics?.requestToResponseS ?? outcome.responseAfterS ?? outcome.elapsedS
        let colo = outcome.headers["x-colo"].flatMap { $0 == "unknown" ? nil : $0 }
        let record = ProbeRecord(outcome: .passed(latencyMs: roundedMs(latencyS), connReused: reused),
                                 connectMs: reused ? nil : outcome.metrics?.connectS.map(roundedMs),
                                 colo: colo, asnGroup: outcome.headers["x-asn-group"])
        return ProbeResult(record: record, wireBytes: wire)
    }

    public func download(bytes: Int, cutS: Double) async -> TransferResult {
        guard let path = EndpointPaths.download(bytes) else {
            return TransferResult(bytes: 0, ms: 0, error: .other, wireBytes: 0)
        }
        let request = makeRequest(path, method: "GET", timeoutS: cutS)
        let outcome = await run(request, body: nil, deadlineS: cutS)
        return transfer(outcome, okStatus: 200, bytes: outcome.bodyBytes)
    }

    public func upload(bytes: Int, cutS: Double) async -> TransferResult {
        let size = min(max(0, bytes), NetTestEndpoint.maxUploadBytes)
        var generator = SystemRandomNumberGenerator()
        let body = randomBody(size, using: &generator)
        var request = makeRequest(EndpointPaths.upload, method: "POST", timeoutS: cutS)
        request.setValue("application/octet-stream", forHTTPHeaderField: "Content-Type")
        let outcome = await run(request, body: body, deadlineS: cutS)
        let counted = outcome.headers["x-received-bytes"].flatMap(Int.init)
        var result = transfer(outcome, okStatus: 204, bytes: counted ?? Int(outcome.sentBytes))
        // Only the Worker's answer confirms bytes; `countOfBytesSent` may count bytes still
        // in the send buffer (review W20 finding 1).
        if outcome.failure != nil || outcome.status != 204 {
            result.bytes = 0
            result.bytesConfirmed = false
        }
        return result
    }

    // MARK: Helpers

    private func makeRequest(_ path: String, method: String, timeoutS: Double) -> URLRequest {
        var generator = SystemRandomNumberGenerator()
        var request = URLRequest(url: endpoint.url(path + HTTPRequestBuilder.cacheBuster(using: &generator)),
                                 cachePolicy: .reloadIgnoringLocalAndRemoteCacheData, timeoutInterval: timeoutS + 1)
        request.httpMethod = method
        request.setValue(HTTPRequestBuilder.userAgent, forHTTPHeaderField: "User-Agent")
        request.setValue("no-cache", forHTTPHeaderField: "Cache-Control")
        return request
    }

    private func transfer(_ outcome: TaskOutcome, okStatus: Int, bytes: Int) -> TransferResult {
        let ms = wholeMs(outcome.metrics?.requestToEndS ?? outcome.elapsedS)
        var error: TestError?
        if let failure = outcome.failure {
            error = outcome.expired ? (bytes > 0 ? .cut : .timeout) : failure.testError
        } else if outcome.status != okStatus {
            error = outcome.status.map { HTTP1NetTestClient.statusError($0).testError } ?? .http
        }
        return TransferResult(bytes: bytes, ms: ms, error: error, wireBytes: outcome.estimatedWireBytes)
    }

    static func map(_ error: Error) -> ProbeError {
        guard let urlError = error as? URLError else { return .other }
        switch urlError.code {
        case .timedOut: return .timeout
        case .notConnectedToInternet, .dataNotAllowed, .internationalRoamingOff, .callIsActive: return .noNetwork
        case .cannotFindHost, .dnsLookupFailed: return .dns
        case .cannotConnectToHost: return .connect
        case .secureConnectionFailed, .serverCertificateUntrusted, .serverCertificateHasBadDate,
             .serverCertificateNotYetValid, .serverCertificateHasUnknownRoot, .clientCertificateRejected:
            return .tls
        case .badServerResponse, .cannotParseResponse: return .http
        default: return .other
        }
    }

    private func run(_ request: URLRequest, body: Data?, deadlineS: Double) async -> TaskOutcome {
        let task: URLSessionTask = body.map { session.uploadTask(with: request, from: $0) } ?? session.dataTask(with: request)
        let watch = Stopwatch()
        let expired = LockedFlag()
        let timer = Task {
            do { try await Task.sleep(nanoseconds: UInt64(max(0, deadlineS) * 1_000_000_000)) } catch { return }
            expired.set()
            task.cancel()
        }
        defer { timer.cancel() }
        var outcome = await withTaskCancellationHandler {
            await withCheckedContinuation { (continuation: CheckedContinuation<TaskOutcome, Never>) in
                delegate.register(task.taskIdentifier, watch: watch, continuation: continuation)
                task.resume()
            }
        } onCancel: {
            task.cancel()
        }
        outcome.elapsedS = watch.elapsed
        outcome.sentBytes = max(outcome.sentBytes, task.countOfBytesSent)
        outcome.expired = expired.value && outcome.failure != nil
        return outcome
    }
}

/// What one task did.
struct TaskOutcome: Sendable {
    struct Metrics: Sendable {
        var reused: Bool
        var connectS: Double?
        var requestToResponseS: Double?
        var requestToEndS: Double?
    }

    var status: Int?
    var headers: [String: String] = [:]
    var bodyBytes = 0
    var sentBytes: Int64 = 0
    /// The task's error, already mapped.
    var failure: ProbeError?
    var metrics: Metrics?
    var responseAfterS: Double?
    var elapsedS: Double = 0
    var expired = false

    /// Body bytes plus a fixed allowance for the request and response heads.
    var estimatedWireBytes: Int { bodyBytes + Int(sentBytes) + 2 * 512 }
}

final class LockedFlag: @unchecked Sendable {
    private let lock = NSLock()
    private var flag = false

    func set() {
        lock.lock(); flag = true; lock.unlock()
    }

    var value: Bool {
        lock.lock(); defer { lock.unlock() }; return flag
    }
}

/// Collects each task's response, body count and metrics, and resumes its waiter when
/// the task completes.
final class SessionDelegate: NSObject, URLSessionDataDelegate, @unchecked Sendable {
    private struct Pending {
        var watch: Stopwatch
        var outcome = TaskOutcome()
        var continuation: CheckedContinuation<TaskOutcome, Never>
    }

    private let lock = NSLock()
    private var pending: [Int: Pending] = [:]

    func register(_ id: Int, watch: Stopwatch, continuation: CheckedContinuation<TaskOutcome, Never>) {
        lock.lock()
        pending[id] = Pending(watch: watch, continuation: continuation)
        lock.unlock()
    }

    private func update(_ id: Int, _ change: (inout Pending) -> Void) {
        lock.lock()
        if var entry = pending[id] {
            change(&entry)
            pending[id] = entry
        }
        lock.unlock()
    }

    func urlSession(_ session: URLSession, dataTask: URLSessionDataTask, didReceive response: URLResponse,
                    completionHandler: @escaping (URLSession.ResponseDisposition) -> Void) {
        update(dataTask.taskIdentifier) { entry in
            entry.outcome.responseAfterS = entry.watch.elapsed
            if let http = response as? HTTPURLResponse {
                entry.outcome.status = http.statusCode
                for (key, value) in http.allHeaderFields {
                    if let name = key as? String, let text = value as? String {
                        entry.outcome.headers[name.lowercased()] = text
                    }
                }
            }
        }
        completionHandler(.allow)
    }

    func urlSession(_ session: URLSession, dataTask: URLSessionDataTask, didReceive data: Data) {
        update(dataTask.taskIdentifier) { $0.outcome.bodyBytes += data.count }
    }

    func urlSession(_ session: URLSession, task: URLSessionTask, didSendBodyData bytesSent: Int64,
                    totalBytesSent: Int64, totalBytesExpectedToSend: Int64) {
        update(task.taskIdentifier) { $0.outcome.sentBytes = totalBytesSent }
    }

    func urlSession(_ session: URLSession, task: URLSessionTask, didFinishCollecting metrics: URLSessionTaskMetrics) {
        guard let last = metrics.transactionMetrics.last else { return }
        var collected = TaskOutcome.Metrics(reused: last.isReusedConnection)
        if let start = last.connectStartDate, let end = last.connectEndDate {
            collected.connectS = end.timeIntervalSince(start)
        }
        if let start = last.requestStartDate {
            collected.requestToResponseS = last.responseStartDate.map { $0.timeIntervalSince(start) }
            collected.requestToEndS = last.responseEndDate.map { $0.timeIntervalSince(start) }
        }
        update(task.taskIdentifier) { $0.outcome.metrics = collected }
    }

    func urlSession(_ session: URLSession, task: URLSessionTask, didCompleteWithError error: Error?) {
        lock.lock()
        let entry = pending.removeValue(forKey: task.taskIdentifier)
        lock.unlock()
        guard var entry else { return }
        entry.outcome.failure = error.map(URLSessionNetTestClient.map)
        entry.continuation.resume(returning: entry.outcome)
    }
}
