import Foundation
import Testing
import ReceptionFakes
import ReceptionModel
import ReceptionPrivacy
import ReceptionRecorder

/// The review's S2 probe of the recorder (copy only, goes to Tests/ReceptionUploadTests, the
/// one test target that sees the recorder and the filter). The real `RecordingManager` with
/// a clock that runs by itself: a sleep returns at its deadline plus the lateness the script
/// gives, and a radio read can take time. Writes W19_OUT/recorder.txt.
final class ScriptClock: RecorderClock, @unchecked Sendable {
    /// (sleep call number, deadline in s from the start, now in s from the start) to seconds late.
    typealias Late = @Sendable (Int, Double, Double, inout SplitMix) -> Double
    private let lock = NSLock()
    private var mono: Double
    private var sleeps = 0
    private var stall = 0.0
    private var stallAt: [Double: Double] = [:]
    private var rng: SplitMix
    let start: Double
    private let late: Late
    var onWake: (@Sendable () -> Void)?

    init(start: Double = 10_000, seed: UInt64 = 1, late: @escaping Late) {
        self.start = start
        mono = start
        rng = SplitMix(state: seed)
        self.late = late
    }

    func monotonicNow() -> Double {
        lock.lock(); defer { lock.unlock() }
        stallAt[mono] = stall
        return mono
    }

    func wallNow() -> Date {
        lock.lock(); defer { lock.unlock() }
        return Date(timeIntervalSince1970: 1_815_577_800 + (mono - start))
    }

    func sleep(untilMonotonic deadline: Double) async throws {
        try Task.checkCancellation()
        lock.withLock {
            // A deadline that has passed returns at once, as the real clock does.
            if deadline > mono {
                let l = late(sleeps, deadline - start, mono - start, &rng)
                stall += l
                mono = deadline + l
            }
            sleeps += 1
        }
        onWake?()
        await Task.yield()
    }

    /// A reading that takes `s` seconds.
    func block(_ s: Double) {
        lock.lock(); defer { lock.unlock() }
        mono += s
        stall += s
    }

    func draw(_ body: (inout SplitMix) -> Double) -> Double {
        lock.lock(); defer { lock.unlock() }
        return body(&rng)
    }

    /// The seconds of lateness and reading time given up to the moment `mono` was read.
    func stalls(at mono: Double) -> Double {
        lock.lock(); defer { lock.unlock() }
        return stallAt[mono] ?? .nan
    }
}

struct SplitMix: Sendable {
    var state: UInt64
    mutating func next() -> Double {
        state &+= 0x9E37_79B9_7F4A_7C15
        var z = state
        z = (z ^ (z >> 30)) &* 0xBF58_476D_1CE4_E5B9
        z = (z ^ (z >> 27)) &* 0x94D0_49BB_1331_11EB
        return Double((z ^ (z >> 31)) >> 11) / Double(1 << 53)
    }
    mutating func between(_ a: Double, _ b: Double) -> Double { a + (b - a) * next() }
}

final class ScriptRadio: RadioReader, @unchecked Sendable {
    private let lock = NSLock()
    private var reads = 0
    let clock: ScriptClock
    /// (read number) to seconds the read takes.
    let takes: @Sendable (Int, inout SplitMix) -> Double

    init(clock: ScriptClock, takes: @escaping @Sendable (Int, inout SplitMix) -> Double) {
        self.clock = clock
        self.takes = takes
    }

    func snapshot() async -> RadioSnapshot {
        let n = lock.withLock { () -> Int in
            reads += 1
            return reads - 1
        }
        let s = clock.draw { takes(n, &$0) }
        if s > 0 { clock.block(s) }
        return RadioSnapshot(rat: .lte, dataState: .connected, transport: .cellular)
    }
}

@Suite struct W19RecorderProbe {
    struct Row {
        var name: String
        var reason = "", ticks = 0, missed = 0, first = 0.0, last = 0.0, span = 0.0, leastGap = 0.0
        var mostGap = 0.0, filter = "", problems: [String] = []
    }

    static let filter = PrivacyFilter(geometry: try! TrackGeometry(bundle: .bundled()), params: FilterParams())

    /// One recording to its end. A fresh fix comes with every wake, so only the 5 hour limit
    /// (or the script) ends it.
    static func record(_ name: String, start: Double = 10_000, seed: UInt64 = 1, store: RideStore = InMemoryRideStore(),
                       late: @escaping ScriptClock.Late = { _, _, _, _ in 0 },
                       takes: @escaping @Sendable (Int, inout SplitMix) -> Double = { _, _ in 0 }) async throws -> (Row, [RawTick]) {
        let clock = ScriptClock(start: start, seed: seed, late: late)
        let location = FakeLocationSource()
        clock.onWake = { [unowned clock] in
            location.push(LocationReading(lat: 32.79412, lon: 35.00231, accuracyM: 8, speedMps: 0, timestamp: clock.wallNow()))
        }
        let manager = RecordingManager(clock: clock, location: location, radio: ScriptRadio(clock: clock, takes: takes),
                                       device: FakeDeviceStateReader(), store: store, deviceInfo: FakeDeviceInfoReader())
        let id = try await manager.start(RecordingStartInfo(appVersion: "1.0.0", budgetProfile: .light, consentVersion: 1,
                                                            operatorMccmnc: "42502"))
        let summary = try #require(await manager.waitUntilFinished())
        let ticks = try await store.ticks(id)
        var row = Row(name: name)
        row.reason = summary.reason.rawValue
        row.ticks = summary.tickCount
        row.missed = summary.missedTicks
        // The times as the filter gets them.
        let rec = RecordingAdapter.recording(from: ticks, geomVersion: filter.geometry.geomVersion)
        let t = rec.ticks.map { $0.tMs! }
        let t0 = (start * 1000).rounded()
        if let a = t.first, let b = t.last {
            row.first = a - t0
            row.last = b - t0
            row.span = b - a
        }
        let gaps = zip(t, t.dropFirst()).map { $1 - $0 }
        row.leastGap = gaps.min() ?? 0
        row.mostGap = gaps.max() ?? 0
        let (result, _) = RidePackager.filterAndPackage(ticks, filter: filter)
        row.filter = result.status == .ok ? "accepts" : "REFUSES \(result.error?.rawValue ?? "?")"

        if ticks.count != summary.tickCount { row.problems.append("stored \(ticks.count) ticks, summary \(summary.tickCount)") }
        if summary.reason == .maxDuration, summary.tickCount + summary.missedTicks != 3600 {
            row.problems.append("ticks + missed = \(summary.tickCount + summary.missedTicks), not 3600")
        }
        if row.leastGap < 1000, t.count > 1 { row.problems.append("two ticks \(row.leastGap) ms apart") }
        if row.span > 18_000_000 { row.problems.append("span over 18,000,000 ms") }
        if result.status != .ok { row.problems.append("filter error") }
        // Every second of a gap over 10 s is lateness or reading time the script gave.
        for (a, b) in zip(ticks, ticks.dropFirst()) {
            let given = clock.stalls(at: b.monoS) - clock.stalls(at: a.monoS)
            if !(b.monoS - a.monoS <= 10 + given + 1e-6) {
                row.problems.append("gap of \(b.monoS - a.monoS) s at slot \(b.index) with \(given) s of stall")
                break
            }
        }
        if zip(ticks, ticks.dropFirst()).contains(where: { $1.index <= $0.index }) { row.problems.append("slot numbers not rising") }
        return (row, ticks)
    }

    @Test func recordings() async throws {
        var rows: [Row] = []
        func add(_ r: (Row, [RawTick])) { rows.append(r.0) }
        let lastSlot = 17_995.0
        add(try await Self.record("A on time"))
        add(try await Self.record("B the radio read of the last tick takes 5.1 s", takes: { n, _ in n == 3599 ? 5.1 : 0 }))
        add(try await Self.record("C the last slot wakes 4.95 s late", late: { _, d, _, _ in d == lastSlot ? 4.95 : 0 }))
        add(try await Self.record("D a stall of 10 min that ends 150 ms before 5 h", late: { _, d, _, _ in d == 17_400 ? 599.85 : 0 }))
        add(try await Self.record("E the last slot wakes 4.9996 s late", late: { _, d, _, _ in d == lastSlot ? 4.9996 : 0 }))
        add(try await Self.record("F the last slot wakes 5.0 s late", late: { _, d, _, _ in d == lastSlot ? 5.0 : 0 }))
        add(try await Self.record("G the last slot wakes 4.9999999 s late", late: { _, d, _, _ in d == lastSlot ? 4.9999999 : 0 }))
        add(try await Self.record("H as G, the start at 10,000.0004996 s", start: 10_000.0004996,
                                  late: { _, d, _, _ in abs(d - lastSlot) < 0.001 ? 4.9999999 : 0 }))
        add(try await Self.record("I every radio read takes 4.5 s", takes: { _, _ in 4.5 }))
        add(try await Self.record("J every wake is 4.5 s late", late: { _, _, _, _ in 4.5 }))
        add(try await Self.record("K every second wake is 4.5 s late", late: { n, _, _, _ in n % 2 == 1 ? 4.5 : 0 }))
        add(try await Self.record("L one wake 4.5 s late (slot 100)", late: { _, d, _, _ in d == 500 ? 4.5 : 0 }))
        add(try await Self.record("M the radio read of tick 0 takes 4.5 s", takes: { n, _ in n == 0 ? 4.5 : 0 }))
        add(try await Self.record("N every radio read takes 9.5 s", takes: { _, _ in 9.5 }))
        add(try await Self.record("O the radio read of tick 0 takes 5 h", takes: { n, _ in n == 0 ? 18_000 : 0 }))
        add(try await Self.record("P every wake is 4.2 s late, every read takes 0.5 s", late: { _, _, _, _ in 4.2 }, takes: { _, _ in 0.5 }))

        // Stalls drawn at random, 40 recordings.
        var worst = Row(name: "R 40 recordings with wakes and reads drawn at random")
        worst.leastGap = .infinity
        var counts: [Int] = []
        for seed in 1...40 {
            let (row, _) = try await Self.record("R\(seed)", seed: UInt64(seed), late: { _, _, _, rng in
                let p = rng.next()
                if p < 0.75 { return rng.between(0, 0.02) }
                if p < 0.90 { return rng.between(0, 6) }
                if p < 0.97 { return rng.between(3.9, 5.1) }
                return rng.between(0, 800)
            }, takes: { _, rng in
                let p = rng.next()
                if p < 0.85 { return 0 }
                if p < 0.95 { return rng.between(0, 6) }
                return rng.between(3.9, 10.2)
            })
            counts.append(row.ticks)
            worst.reason = row.reason
            worst.leastGap = min(worst.leastGap, row.leastGap)
            worst.mostGap = max(worst.mostGap, row.mostGap)
            worst.span = max(worst.span, row.span)
            worst.last = max(worst.last, row.last)
            if row.filter != "accepts" { worst.filter = row.filter }
            worst.problems += row.problems.map { "R\(seed): \($0)" }
        }
        worst.ticks = counts.min()!
        worst.missed = 3600 - counts.min()!
        if worst.filter.isEmpty { worst.filter = "accepts (all 40)" }
        rows.append(worst)

        // The same script on the file store: the times come back from JSON as they went in.
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("w19-\(UUID().uuidString)")
        let late: ScriptClock.Late = { _, _, _, rng in rng.next() < 0.3 ? rng.between(0, 9) : rng.between(0, 0.004) }
        let (inMemory, a) = try await Self.record("S in memory", start: 123_456.789_012_3, seed: 7, late: late)
        let (onDisk, b) = try await Self.record("S the same on FileRideStore", start: 123_456.789_012_3, seed: 7,
                                                store: FileRideStore(root: dir, protection: RecordingStorageProtection()), late: late)
        try? FileManager.default.removeItem(at: dir)
        var s = onDisk
        if a.map(\.monoS) != b.map(\.monoS) { s.problems.append("times differ from the run in memory") }
        s.problems += inMemory.problems
        rows.append(s)

        // The filter's own limit, on recording A with only its last tick moved.
        let (_, ticksA) = try await Self.record("A")
        var edge: [String] = []
        for extra in [0.0, 4.999, 5.0, 5.001, 10.1] {
            var moved = ticksA
            moved[moved.count - 1].monoS += extra
            let (result, _) = RidePackager.filterAndPackage(moved, filter: Self.filter)
            let rec = RecordingAdapter.recording(from: moved, geomVersion: Self.filter.geometry.geomVersion)
            let span = rec.ticks.last!.tMs! - rec.ticks[0].tMs!
            edge.append("  span \(Int(span)) ms: \(result.status == .ok ? "ok" : "error \(result.error?.rawValue ?? "?")")")
        }

        // What the app builds on the main thread at a start, here and in a debug build.
        var load: [String] = []
        for _ in 0..<2 {
            let t0 = Date()
            let made = PrivacyFilter(geometry: try TrackGeometry(bundle: .bundled()), params: FilterParams())
            _ = CorridorFixJudge.bundled(params: made.params)
            load.append("\(Int(Date().timeIntervalSince(t0) * 1000)) ms")
        }

        var lines = ["name | end | ticks | missed | first tick ms | last tick ms | span ms | least gap ms | most gap ms | filter | problems"]
        for r in rows {
            lines.append("\(r.name) | \(r.reason) | \(r.ticks) | \(r.missed) | \(Int(r.first)) | \(Int(r.last)) | \(Int(r.span)) | "
                + "\(Int(r.leastGap)) | \(Int(r.mostGap)) | \(r.filter) | \(r.problems.isEmpty ? "none" : r.problems.prefix(3).joined(separator: "; "))")
        }
        lines.append("the filter on recording A with its last tick moved:")
        lines += edge
        lines.append("bundle, geometry, filter and corridor judge made twice (first, second): \(load.joined(separator: ", "))")
        let out = URL(fileURLWithPath: ProcessInfo.processInfo.environment["W19_OUT"] ?? "/tmp")
        try (lines.joined(separator: "\n") + "\n").write(to: out.appendingPathComponent("recorder.txt"), atomically: true, encoding: .utf8)
        #expect(rows.allSatisfy { $0.problems.isEmpty || $0.name.hasPrefix("O ") }, "\(rows.filter { !$0.problems.isEmpty }.map { "\($0.name): \($0.problems.prefix(2))" })")
    }
}
