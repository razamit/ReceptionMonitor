import Foundation
import Testing

/// S2: the queue against the reference model as the fake server (plan section 5, Client
/// queue; INTERFACE.md section 4). The committed fixtures run always; a generated stream
/// runs when `CLIENT_CASES_FILE` names a JSON lines file from
/// `python -m ingest_gen.cli client --count N --seed S` (scripts/client-queue-cases.sh).
@Suite struct ClientQueueModelTests {
    static let fixtureDir = TestSupport.url("schema/fixtures/ingest/client")

    @Test func committedClientFixtures() async throws {
        let names = try FileManager.default.contentsOfDirectory(atPath: Self.fixtureDir.path)
            .filter { $0.hasSuffix(".json") }.sorted()
        #expect(names.count == 40)
        var failures: [String] = []
        var tags = Set<String>()
        for name in names {
            let c = try JSONSerialization.jsonObject(with: Data(contentsOf: Self.fixtureDir.appendingPathComponent(name)))
                as! [String: Any]
            tags.formUnion(c["tags"] as? [String] ?? [])
            failures += try await ClientScriptDriver(c, id: name).run()
        }
        #expect(failures.isEmpty, "\(failures.count) failures:\n\(failures.prefix(15).joined(separator: "\n"))")
        // The fixture set reaches every situation the generator asserts.
        #expect(tags.isSuperset(of: ["lost", "kill_before_send", "kill_after_send", "status_429", "status_503",
                                     "status_404", "status_426", "user_delete", "clock_jump", "expired",
                                     "delete_retry", "delete_failed", "restart_after_404"]), "\(tags.sorted())")
    }

    @Test func generatedClientCases() async throws {
        guard let path = ProcessInfo.processInfo.environment["CLIENT_CASES_FILE"] else { return }
        let text = try String(contentsOfFile: path, encoding: .utf8)
        var count = 0
        var failures: [String] = []
        for line in text.split(separator: "\n") where !line.isEmpty {
            let c = try JSONSerialization.jsonObject(with: Data(line.utf8)) as! [String: Any]
            if c["header"] as? Bool == true { continue }
            count += 1
            failures += try await ClientScriptDriver(c, id: "line \(count)").run()
        }
        print("generated client cases: \(count), failures: \(failures.count)")
        #expect(count > 0)
        #expect(failures.isEmpty, "\(failures.count) failures:\n\(failures.prefix(15).joined(separator: "\n"))")
    }
}
