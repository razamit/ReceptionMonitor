import Foundation
import ReceptionRecorder
@testable import ReceptionUpload

/// Runs one client case of `tools/ingest_ref` (INTERFACE.md section 4, W21) against the
/// real queue: each step opens the queue again from its files (an app start), the fake
/// transport replays the expected exchanges in order, and the phone's final state per
/// ride must equal the model's.
struct ClientScriptDriver {
    struct Killed: Error {}

    let caseId: String
    let script: [String: Any]
    let expected: [String: Any]

    init(_ c: [String: Any], id: String) {
        caseId = c["case_id"] as? String ?? id
        script = c["script"] as! [String: Any]
        expected = c["expected"] as! [String: Any]
    }

    /// Failures, empty when the case passes.
    func run() async throws -> [String] {
        let rides = script["rides"] as! [[String: Any]]
        let bodies = try rides.map(Self.bodies)
        let ids = rides.map { (($0["chunks"] as! [[String: Any]])[0]["ride_id"] as! String) }
        let fake = ReplayTransport(exchanges: expected["exchanges"] as! [[String: Any]],
                                   faults: script["faults"] as! [[String: Any]], rideIds: ids, bodies: bodies)
        let dir = TestSupport.tempDir("client")
        defer { try? FileManager.default.removeItem(at: dir) }
        let clock = ManualClock(mono: 1_000)
        let open = {
            try UploadQueue(store: FileUploadStore(root: dir, protection: NoStorageProtection()), transport: fake,
                            clock: clock, params: UploadParams())
        }
        for (k, step) in (script["steps"] as! [[String: Any]]).enumerated() {
            fake.step = k
            let i = step["ride"] as? Int
            switch step["op"] as! String {
            case "enqueue":
                let q = try open()
                if rides[i!]["too_short"] as? Bool == true {
                    try await q.recordTooShort(id: ids[i!])
                } else {
                    let b = bodies[i!]
                    try await q.enqueue(PreparedRide(rideId: ids[i!], rideSecret: "s", summary: RideSummary(),
                                                     chunkBodies: b.chunks, finishBody: b.finish, deleteBody: b.delete))
                }
            case "run":
                _ = try await open().run()
                fake.run += 1
            case "advance":
                clock.advance((step["s"] as! NSNumber).doubleValue)
            case "user_delete":
                try await open().userDelete(rideId: ids[i!])
                fake.deletedByRider.insert(i!)
            case "app_update":
                try await open().appUpdated()
            case "clock_jump":
                clock.jumpWall((step["s"] as! NSNumber).doubleValue)
            case "form_delete", "server_housekeeping":
                break  // server side only; the replayed answers already reflect them
            default:
                return ["\(caseId): unknown step \(step)"]
            }
        }
        var failures = fake.failures
        if fake.next != fake.exchanges.count {
            failures.append("only \(fake.next) of \(fake.exchanges.count) exchanges used")
        }
        let got = try await open().rides()
        let want = expected["rides"] as! [[String: Any]]
        if got.count != want.count { failures.append("\(got.count) rides, expected \(want.count)") }
        for (k, (g, w)) in zip(got, want).enumerated() {
            let same = g.status.rawValue == w["status"] as? String && g.answer == w["answer"] as? String
                && g.reason == w["reason"] as? String && g.deletePending == w["delete_pending"] as? Bool
                && g.waitingUpdate == w["waiting_update"] as? Bool
            if !same {
                failures.append("ride \(k): \(g.status.rawValue) \(g.answer ?? "-") \(g.reason ?? "-") "
                    + "del \(g.deletePending) upd \(g.waitingUpdate), expected \(w)")
            }
        }
        failures += Self.planProperties(got: got, ids: ids, expected: expected)
        return failures.map { "\(caseId): \($0)" }
    }

    /// The plan's queue properties on the same run (section 5, Client queue).
    static func planProperties(got: [QueuedRide], ids: [String], expected: [String: Any]) -> [String] {
        var out: [String] = []
        let exchanges = expected["exchanges"] as! [[String: Any]]
        let server = (expected["server"] as? [String: Any])?["rides"] as? [String: Any] ?? [:]
        for (k, ride) in got.enumerated() {
            let mine = exchanges.filter { $0["ride"] as? Int == k && $0["call"] as? String != "delete" }
            let onlySoft = mine.allSatisfy { e in
                let code = e["http"] as? Int
                return code == nil || code == 429 || code == 503 || (code == 200 && e["fault"] is NSNull)
                    || e["fault"] as? String == "lost" || e["fault"] as? String == "kill_after_send"
            }
            if onlySoft && ride.status == .rejected && ride.reason != "expired" {
                out.append("ride \(k) met only 429, 503 or network errors but was given up")
            }
            if ride.status == .deleted && !ride.deletePending && server[ids[k]] != nil {
                out.append("ride \(k) shows deleted while the server still holds it")
            }
        }
        return out
    }

    struct Bodies {
        let chunks: [Data]
        let finish: Data
        let delete: Data
    }

    static func bodies(_ ride: [String: Any]) throws -> Bodies {
        func data(_ x: Any) throws -> Data { try JSONSerialization.data(withJSONObject: x, options: [.sortedKeys]) }
        return Bodies(chunks: try (ride["chunks"] as! [Any]).map(data), finish: try data(ride["finish"]!),
                      delete: try data(ride["delete"]!))
    }
}

/// Replays `expected.exchanges`: checks each request against the next exchange and the
/// stored body, then answers with the model's answer, an injected status, no answer, or
/// an app kill.
final class ReplayTransport: UploadTransport, @unchecked Sendable {
    let exchanges: [[String: Any]]
    let faults: [[String: Any]]
    let rideIds: [String]
    let bodies: [ClientScriptDriver.Bodies]
    var next = 0
    var run = 0
    var step = 0
    var failures: [String] = []
    var deletedByRider: Set<Int> = []

    init(exchanges: [[String: Any]], faults: [[String: Any]], rideIds: [String], bodies: [ClientScriptDriver.Bodies]) {
        self.exchanges = exchanges
        self.faults = faults
        self.rideIds = rideIds
        self.bodies = bodies
    }

    func cancel(rideId: String) async {}

    func send(_ request: UploadRequest) async throws -> TransportOutcome {
        guard let ride = rideIds.firstIndex(of: request.rideId) else {
            failures.append("unknown ride \(request.rideId)")
            throw ClientScriptDriver.Killed()
        }
        let b = bodies[ride]
        let want: Data = switch request.call {
        case .chunk: b.chunks[request.seq ?? 0]
        case .finish: b.finish
        case .delete: b.delete
        }
        // Only the bytes queued for this request are sent, gzip encoded.
        if (try? Gzip.decompress(request.body)) != want {
            failures.append("ride \(ride) \(request.call) \(request.seq ?? -1): body differs from the queued one")
        }
        if request.call != .delete && deletedByRider.contains(ride) {
            failures.append("ride \(ride): \(request.call) sent after the rider deleted it")
        }
        guard next < exchanges.count else {
            failures.append("extra request: ride \(ride) \(request.call) \(request.seq ?? -1) at step \(step)")
            throw ClientScriptDriver.Killed()
        }
        let ex = exchanges[next]
        next += 1
        let seq = ex["seq"] as? Int
        guard ex["ride"] as? Int == ride, ex["call"] as? String == request.call.rawValue, seq == request.seq,
              ex["run"] as? Int == run, ex["step"] as? Int == step else {
            failures.append("exchange \(next - 1): got ride \(ride) \(request.call) \(request.seq ?? -1) run \(run) "
                + "step \(step), expected \(ex.filter { $0.key != "response" })")
            throw ClientScriptDriver.Killed()
        }
        switch ex["fault"] as? String {
        case "kill_before_send"?, "kill_after_send"?:
            throw ClientScriptDriver.Killed()
        case "network"?, "lost"?:
            return .noAnswer
        case let f? where f.hasPrefix("status_"):
            let code = Int(f.dropFirst(7))!
            var body: [String: Any] = [:]
            if code == 429 || code == 503 {
                body["retry_after_s"] = fault(ride: ride, call: request.call.rawValue, seq: seq,
                                              attempt: ex["attempt"] as! Int)?["retry_after_s"] ?? 60
            }
            return .answered(status: code, body: try JSONSerialization.data(withJSONObject: body), retryAfterHeader: nil)
        default:
            let response = ex["response"] ?? [String: Any]()
            return .answered(status: ex["http"] as! Int, body: try JSONSerialization.data(withJSONObject: response),
                             retryAfterHeader: nil)
        }
    }

    private func fault(ride: Int, call: String, seq: Int?, attempt: Int) -> [String: Any]? {
        faults.first { f in
            let range = f["attempts"] as! [Int]
            return f["ride"] as? Int == ride && f["call"] as? String == call && (f["seq"] as? Int) == seq
                && range[0] <= attempt && attempt <= range[1]
        }
    }
}
