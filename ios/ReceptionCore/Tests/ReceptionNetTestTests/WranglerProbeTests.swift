import Foundation
import Testing
import ReceptionFakes
@testable import ReceptionModel
import ReceptionRecorder
@testable import ReceptionNetTest

/// Probes against a real local `wrangler dev` of `worker/` (W08). Runs only when
/// `RC_NETTEST_BASE` is set, such as `http://127.0.0.1:8813`; the script
/// `ios/ReceptionCore/scripts/wrangler-probes.sh` starts the Worker and sets it.
enum Wrangler {
    static let base = ProcessInfo.processInfo.environment["RC_NETTEST_BASE"]
    static var endpoint: NetTestEndpoint { NetTestEndpoint(baseURL: base!)! }
    static var enabled: Bool { base.flatMap(NetTestEndpoint.init(baseURL:)) != nil }

    /// Writes one line to stderr so the run log keeps the measured values.
    static func log(_ text: String) {
        FileHandle.standardError.write(Data("[wrangler] \(text)\n".utf8))
    }

    /// A sample built from the result passes the contract's rules (colo, asn_group, ranges).
    static func sampleViolations(probe: ProbeRecord? = nil, throughput: ThroughputRecord? = nil) -> [ContractViolation] {
        let tick = RawTick(index: 0, monoS: 0, wallTime: Date(), fix: nil,
                           radio: RadioSnapshot(rat: .lte, inService: true, dataState: .connected, transport: .wifi),
                           device: DeviceSnapshot(), probe: probe, throughput: throughput)
        let sample = SampleAssembler.sample(from: tick, placement: Placement(lat: 32.79410, lon: 35.00230, source: .interpolated),
                                            offsetS: 0)
        return ContractValidator.validate(sample)
    }
}

#if os(Linux)
@Suite(.enabled(if: Wrangler.enabled), .serialized)
struct WranglerHTTP1Tests {
    let client = HTTP1NetTestClient(endpoint: Wrangler.endpoint, factory: PosixConnectionFactory())

    @Test func probesConnectOnceThenReuse() async throws {
        var results: [ProbeResult] = []
        for _ in 0..<5 { results.append(await client.probe(timeoutS: 3)) }
        await client.close()
        for (i, result) in results.enumerated() {
            guard case .passed(let latency, let reused) = result.record.outcome else {
                Issue.record("probe \(i) failed: \(result.record)")
                continue
            }
            #expect(reused == (i > 0))
            #expect((result.record.connectMs != nil) == (i == 0))
            #expect(latency >= 0 && latency < 3000)
            #expect(result.wireBytes > 100 && result.wireBytes < 1000)
            #expect(Wrangler.sampleViolations(probe: result.record).isEmpty)
            Wrangler.log("probe \(i): latency \(latency) ms reused \(reused) connect \(result.record.connectMs.map { "\($0)" } ?? "-") ms colo \(result.record.colo ?? "-") asn \(result.record.asnGroup ?? "-") wire \(result.wireBytes) B")
        }
        let asn = try #require(results.first?.record.asnGroup)
        #expect(TextPatterns.networkGroup(asn))
    }

    @Test(arguments: [BudgetProfile.light, .detailed])
    func throughputOfAProfile(profile: BudgetProfile) async {
        let budget = NetTestParams().budget(profile)
        let down = await client.download(bytes: budget.downBytes, cutS: budget.downCutS)
        let up = await client.upload(bytes: budget.upBytes, cutS: budget.upCutS)
        #expect(down.error == nil && down.bytes == budget.downBytes)
        #expect(up.error == nil && up.bytes == budget.upBytes)
        #expect(down.wireBytes > budget.downBytes && up.wireBytes > budget.upBytes)
        #expect(down.wireBytes + up.wireBytes <= BudgetManager.plannedThroughputBytes(budget))
        let record = ThroughputRecord(down: down.direction, up: up.direction, error: down.error ?? up.error)
        #expect(Wrangler.sampleViolations(throughput: record).isEmpty)
        Wrangler.log("\(profile) down \(down.bytes) B in \(down.ms) ms = \(down.kbps ?? 0) kbps; up \(up.bytes) B in \(up.ms) ms = \(up.kbps ?? 0) kbps; wire \(down.wireBytes + up.wireBytes) B")
    }

    @Test func aTinyCutStopsTheDownload() async {
        let result = await client.download(bytes: 4_194_304, cutS: 0.002)
        #expect(result.error == .cut || result.error == .timeout)
        #expect(result.bytes < 4_194_304)
        Wrangler.log("2 ms cut: \(result.error.map { $0.rawValue } ?? "none"), \(result.bytes) B")
    }

    @Test func probeAfterTheTransfersStillReusesItsConnection() async {
        _ = await client.probe(timeoutS: 3)
        _ = await client.download(bytes: 1_048_576, cutS: 5)
        let again = await client.probe(timeoutS: 3)
        #expect(again.record.outcome == .passed(latencyMs: latencyOf(again), connReused: true))
        await client.close()
    }

    private func latencyOf(_ result: ProbeResult) -> Double {
        if case .passed(let latency, _) = result.record.outcome { return latency }
        return -1
    }

    @Test func networkFailuresMap() async {
        let refused = HTTP1NetTestClient(endpoint: NetTestEndpoint(scheme: .http, host: "127.0.0.1", port: 1),
                                         factory: PosixConnectionFactory())
        let outcome1 = await refused.probe(timeoutS: 3).record.outcome
        #expect(outcome1 == .failed(.connect))
        let unknown = HTTP1NetTestClient(endpoint: NetTestEndpoint(scheme: .http, host: "no-such-host.invalid"),
                                         factory: PosixConnectionFactory())
        let outcome2 = await unknown.probe(timeoutS: 3).record.outcome
        #expect(outcome2 == .failed(.dns))
        var tls = Wrangler.endpoint
        tls.scheme = .https
        let noTLS = HTTP1NetTestClient(endpoint: tls, factory: PosixConnectionFactory())
        let outcome3 = await noTLS.probe(timeoutS: 3).record.outcome
        #expect(outcome3 == .failed(.tls))
    }

    /// The whole loop on the real clock with a fast schedule: probes, one throughput
    /// test, results handed over, and a clean stop.
    @Test func managerRunsTheScheduleOnTheRealClock() async {
        var params = NetTestParams()
        params.light.probeEveryS = 0.5
        params.light.throughputEveryS = 2
        let clock = SystemRecorderClock()
        let manager = NetTestManager(client: client, clock: clock, device: FakeDeviceStateReader(), params: params)
        await manager.start(startMono: clock.monotonicNow(), profile: .light)
        var probes: [ProbeRecord] = []
        var tests: [ThroughputRecord] = []
        for _ in 0..<26 {
            try? await Task.sleep(nanoseconds: 100_000_000)
            let taken = manager.takeResults()
            if let probe = taken.probe { probes.append(probe) }
            if let test = taken.throughput { tests.append(test) }
        }
        await manager.stop()
        let stats = manager.stats
        #expect(stats.probes >= 4 && stats.probesPassed == stats.probes)
        #expect(stats.throughputTests >= 1)
        #expect(tests.allSatisfy { $0.error == nil && $0.down?.bytes == 1_048_576 && $0.up?.bytes == 262_144 })
        #expect(manager.takeResults() == .none)
        Wrangler.log("manager 2.6 s: \(stats.probes) probes, \(stats.throughputTests) throughput tests, \(stats.bytesTotal) B, dropped \(stats.resultsDropped); taken \(probes.count) probes, \(tests.count) tests")
    }
}
#endif

@Suite(.enabled(if: Wrangler.enabled), .serialized)
struct WranglerURLSessionTests {
    let client = URLSessionNetTestClient(endpoint: Wrangler.endpoint)

    @Test func probeDownloadUpload() async {
        let probe = await client.probe(timeoutS: 3)
        guard case .passed(let latency, let reused) = probe.record.outcome else {
            Issue.record("probe failed: \(probe.record)")
            return
        }
        #expect(latency >= 0 && latency < 3000)
        #expect(probe.record.asnGroup.map(TextPatterns.networkGroup) == true)
        #expect(Wrangler.sampleViolations(probe: probe.record).isEmpty)
        let down = await client.download(bytes: 1_048_576, cutS: 5)
        #expect(down.error == nil && down.bytes == 1_048_576)
        let up = await client.upload(bytes: 262_144, cutS: 5)
        #expect(up.error == nil && up.bytes == 262_144)
        Wrangler.log("URLSession: probe \(latency) ms reused \(reused) connect \(probe.record.connectMs.map { "\($0)" } ?? "-"); down \(down.kbps ?? 0) kbps; up \(up.kbps ?? 0) kbps")
    }

    @Test func failuresMap() async {
        let refused = URLSessionNetTestClient(endpoint: NetTestEndpoint(scheme: .http, host: "127.0.0.1", port: 1))
        let outcome4 = await refused.probe(timeoutS: 3).record.outcome
        #expect(outcome4 == .failed(.connect))
        let tiny = await client.download(bytes: 4_194_304, cutS: 0.002)
        #expect(tiny.error == .cut || tiny.error == .timeout)
    }
}
