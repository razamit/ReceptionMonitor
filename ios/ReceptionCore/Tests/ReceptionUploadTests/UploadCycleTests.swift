import Foundation
import ReceptionFakes
import ReceptionPrivacy
import ReceptionRecorder
import Testing
@testable import ReceptionModel
@testable import ReceptionUpload

/// The upload rules (review blocker B1): switch off by default, consent, no upload while a
/// recording runs, only recordings started after the switch went on, deletes in any case,
/// and no transport without an address.
@Suite struct UploadCycleTests {
    /// Settings in memory, with a full disk on demand.
    final class MemorySettings: UploadSettingsStore, @unchecked Sendable {
        struct Full: Error {}
        private let lock = NSLock()
        private var stored: UploadSettingsState?
        private var _failSave = false
        private var _failClear = false
        var failSave: Bool { get { lock.withLock { _failSave } } set { lock.withLock { _failSave = newValue } } }
        var failClear: Bool { get { lock.withLock { _failClear } } set { lock.withLock { _failClear = newValue } } }
        func load() -> UploadSettingsState { lock.withLock { stored } ?? UploadSettingsState() }
        func save(_ state: UploadSettingsState) throws {
            if failSave { throw Full() }
            lock.withLock { stored = state }
        }
        func clear() throws {
            if failClear { throw Full() }
            lock.withLock { stored = nil }
        }
    }

    /// The app around one queue folder, with everything the rules ask about in boxes.
    final class Rig: Sendable {
        let dir = TestSupport.tempDir("cycle")
        let consent = LockedBox(true)
        let recording = LockedBox(false)
        let wall = LockedBox(Date(timeIntervalSince1970: 1_800_000_000))
        let store = InMemoryRideStore()
        let settings = MemorySettings()
        let transport: UploadQueueTests.ScriptedTransport
        let clock = ManualClock()
        let queue: UploadQueue
        let cycle: UploadCycle

        init(version: String = "1", from old: Rig? = nil,
             answers: @escaping (UploadRequest) -> TransportOutcome = UploadQueueTests.healthy) throws {
            transport = UploadQueueTests.ScriptedTransport(answers)
            let c = Self.anyCase
            queue = try UploadQueue(store: FaultyStore(root: old?.dir ?? dir), transport: transport,
                                    clock: old?.clock ?? clock)
            cycle = UploadCycle(
                queue: queue, manager: RideUploadManager(queue: queue, filter: try TestSupport.filter(geometry: c.geometry)),
                recordings: store, settings: UploadSettings(store: old?.settings ?? settings, wallNow: { [wall] in wall.get() }),
                appVersion: version, consent: { [consent] in consent.get() }, recording: { [recording] in recording.get() })
        }

        static let anyCase = OnlyFilterOutputTests.cases.first { $0.expectedRides > 0 }!

        /// An ended recording with a kept leg, started `s` seconds after the rig's clock.
        @discardableResult
        func addRecording(startedIn s: Double) async throws -> RecordingID {
            var meta = OnlyFilterOutputTests.meta()
            meta.state = .recording
            meta.startedWall = wall.get().addingTimeInterval(s)
            try await store.create(meta)
            for tick in TestSupport.rawTicks(Self.anyCase.recording) { try await store.append(tick, to: meta.id) }
            try await store.finish(meta.id, end: RecordingEnd(reason: .user, endedMono: 0, endedWall: meta.startedWall,
                                                              tickCount: 1, missedTicks: 0))
            return meta.id
        }
    }

    // MARK: the switch and the gate

    @Test func offByDefaultSendsAndQueuesNothing() async throws {
        let rig = try Rig()
        try await rig.addRecording(startedIn: 10)
        #expect(await rig.cycle.isOn == false)
        #expect(await rig.cycle.runOnce() == nil)
        #expect(rig.transport.sent.isEmpty)
        #expect(await rig.cycle.rides().isEmpty)
    }

    @Test func onlyRecordingsStartedAfterTheSwitchAreSent() async throws {
        let rig = try Rig()
        let before = try await rig.addRecording(startedIn: -1)
        let after = try await rig.addRecording(startedIn: 0)
        try await rig.cycle.setEnabled(true)
        await rig.cycle.runOnce()
        #expect(await rig.queue.isSubmitted(recording: after.description))
        #expect(await !rig.queue.isSubmitted(recording: before.description))
        #expect(await rig.cycle.rides().allSatisfy { $0.status == .uploaded })
        #expect(!rig.transport.sent.isEmpty)
        var running = OnlyFilterOutputTests.meta()
        running.startedWall = .distantFuture
        #expect(RideUploadManager.eligible(running, startedSince: rig.wall.get()))
        running.state = .recording
        #expect(!RideUploadManager.eligible(running, startedSince: rig.wall.get()))
    }

    @Test func withoutConsentTheSwitchStaysOffAndNothingIsSent() async throws {
        let rig = try Rig()
        rig.consent.update { $0 = false }
        await #expect(throws: UploadCycle.Failure.noConsent) { try await rig.cycle.setEnabled(true) }
        #expect(await rig.cycle.isOn == false)
        // Consent that ends while the switch is on closes the gate too.
        rig.consent.update { $0 = true }
        try await rig.cycle.setEnabled(true)
        rig.consent.update { $0 = false }
        try await rig.addRecording(startedIn: 10)
        await rig.cycle.runOnce()
        #expect(rig.transport.sent.isEmpty)
        #expect(await rig.cycle.rides().isEmpty)
    }

    /// Switch off, no consent, a recording running: each one alone holds chunks and
    /// finishes back and lets an owed delete out.
    @Test func everyClosedGateStillSendsOwedDeletes() async throws {
        for close in ["switch", "consent", "recording"] {
            let rig = try Rig()
            try await rig.cycle.setEnabled(true)
            let sent = try UploadQueueTests.ride(chunks: 1)
            try await rig.queue.enqueue(sent)
            await rig.cycle.runOnce()
            try await rig.queue.enqueue(try UploadQueueTests.ride(chunks: 1))
            try await rig.cycle.delete(rideId: sent.rideId)
            switch close {
            case "switch": try await rig.cycle.setEnabled(false)
            case "consent": rig.consent.update { $0 = false }
            default: rig.recording.update { $0 = true }
            }
            let due = await rig.cycle.runOnce()
            #expect(rig.transport.sent.map(\.call) == [.chunk, .finish, .delete], "\(close)")
            #expect(due == nil, "a waiting ride is not due while the gate is closed (\(close))")
            #expect(await rig.cycle.rides().map(\.status) == [.deleted, .queued], "\(close)")
        }
    }

    /// A recording starts while chunk 0 is out: the chunk is cancelled, nothing follows,
    /// the ride keeps its place without a backoff and goes when the recording ended.
    @Test func aRecordingThatStartsStopsTheUploadInFlight() async throws {
        let rig = try Rig()
        try await rig.cycle.setEnabled(true)
        try await rig.queue.enqueue(try UploadQueueTests.ride(chunks: 2))
        rig.transport.holdWhen { $0.call == .chunk }
        async let first = rig.cycle.runOnce()
        await rig.transport.waitForHeld()
        rig.recording.update { $0 = true }
        await rig.cycle.runOnce()
        _ = await first
        #expect(rig.transport.sent.map(\.call) == [.chunk])
        #expect(await rig.queue.nextDueAt() == rig.queue.now(), "no backoff for a request the app cancelled")
        rig.recording.update { $0 = false }
        await rig.cycle.runOnce()
        #expect(rig.transport.sent.map(\.call) == [.chunk, .chunk, .chunk, .finish])
        #expect(await rig.cycle.rides().map(\.status) == [.uploaded])
    }

    @Test func noAddressMeansNoUploadAndNoTransport() async throws {
        var made = 0
        func open(_ base: String?) throws -> UploadCycle? {
            try UploadCycle.open(ingestBase: base, directory: TestSupport.tempDir(), protection: NoStorageProtection(),
                                 clock: ManualClock(), filter: nil, recordings: InMemoryRideStore(), appVersion: "1",
                                 consent: { true }, recording: { false }) { _ in
                made += 1
                return RecordingTransport()
            }
        }
        for base in [nil, "", " ", "$(RM_INGEST_ENDPOINT)"] { #expect(try open(base) == nil) }
        #expect(made == 0)
        let cycle = try #require(try open("https://ingest.invalid/functions/v1/ingest"))
        #expect(made == 1)
        #expect(await cycle.isOn == false)
        let spec = try String(contentsOf: TestSupport.url("ios/project.yml"), encoding: .utf8)
        #expect(spec.contains("RM_INGEST_ENDPOINT: \"\"\n"), "the default build has no ingest address")
    }

    // MARK: waking up for owed deletes (should-fix 8)

    @Test func aWakeIsAskedForOnlyWhenSomethingWaits() async throws {
        let now = Date(timeIntervalSince1970: 1_000)
        #expect(UploadWake.earliestBegin(after: nil, now: now) == nil)
        #expect(UploadWake.earliestBegin(after: 60, now: now) == now.addingTimeInterval(900))
        #expect(UploadWake.earliestBegin(after: 7200, now: now) == now.addingTimeInterval(7200))
        #expect(UploadWake.earliestBegin(after: 9e9, now: now) == now.addingTimeInterval(86_400))
        // An owed delete without an answer asks for one also with the switch off.
        let rig = try Rig { r in r.call == .delete ? .noAnswer : UploadQueueTests.healthy(r) }
        try await rig.cycle.setEnabled(true)
        let ride = try UploadQueueTests.ride(chunks: 1)
        try await rig.queue.enqueue(ride)
        #expect(await rig.cycle.runOnce() == nil)
        try await rig.cycle.delete(rideId: ride.rideId)
        try await rig.cycle.setEnabled(false)
        #expect(await rig.cycle.runOnce() == 60)
    }

    @Test func aCancelledWakeReturnsWhileTheRequestIsStillOut() async throws {
        let rig = try Rig()
        try await rig.cycle.setEnabled(true)
        try await rig.queue.enqueue(try UploadQueueTests.ride(chunks: 1))
        rig.transport.holdWhen { $0.call == .chunk }
        let run = Task { _ = await rig.cycle.runOnce() }
        let wake = Task { await UploadWake.waitUnlessCancelled(for: run) }
        await rig.transport.waitForHeld()
        wake.cancel()
        await wake.value  // would hang here if it waited for the request
        #expect(await rig.cycle.rides().map(\.status) == [.queued])
        rig.transport.release()
        await UploadWake.waitUnlessCancelled(for: run)
        #expect(await rig.cycle.rides().map(\.status) == [.uploaded])
    }

    // MARK: the switch on disk

    @Test func theSwitchIsKeptAndAFullDiskNeverLeavesItOn() throws {
        let url = TestSupport.tempDir().appendingPathComponent("settings.json")
        let file = FileUploadSettingsStore(url: url, protection: NoStorageProtection())
        let first = UploadSettings(store: file, wallNow: { Date(timeIntervalSince1970: 1_000) })
        #expect(!first.isOn)
        try first.switchOn()
        let again = UploadSettings(store: file, wallNow: { Date(timeIntervalSince1970: 5_000) })
        try again.switchOn()
        #expect(again.enabledSince == Date(timeIntervalSince1970: 1_000), "switching on again keeps the first time")
        try again.switchOff()
        #expect(!UploadSettings(store: file).isOn)

        let disk = MemorySettings()
        let s = UploadSettings(store: disk)
        disk.failSave = true
        #expect(throws: MemorySettings.Full.self) { try s.switchOn() }
        #expect(!s.isOn)
        disk.failSave = false
        try s.switchOn()
        disk.failSave = true
        try s.switchOff()
        #expect(!s.isOn && !UploadSettings(store: disk).isOn, "off without free space, also after a restart")
        disk.failSave = false
        try s.switchOn()
        disk.failSave = true
        disk.failClear = true
        #expect(throws: MemorySettings.Full.self) { try s.switchOff() }
        #expect(!s.isOn, "off for this process, and the caller knows it is not saved")
    }

    /// The app cannot go around the rules: the calls that queue or send are internal, only
    /// the cycle runs the queue, and the app never names the queue or the manager.
    @Test func onlyTheCycleRunsTheQueue() throws {
        #expect(try SourceGuardTests.uses("queue.run(", in: "ReceptionUpload") == ["ReceptionUpload/Manager/UploadCycle.swift"])
        #expect(try SourceGuardTests.uses(".submitPending(", in: "ReceptionUpload")
            == ["ReceptionUpload/Manager/UploadCycle.swift"])
        let files = try SourceGuardTests.files("ReceptionUpload")
        let queue = files.first { $0.0.hasSuffix("Queue/UploadQueue.swift") }!.1
        for call in ["run(", "enqueue(", "userDelete(", "withdrawConsent("] {
            #expect(!queue.contains("public func \(call)"))
        }
        #expect(!files.first { $0.0.hasSuffix("Manager/RideUploadManager.swift") }!.1.contains("public func submit"))
        let app = TestSupport.url("ios/App")
        for case let path as String in FileManager.default.enumerator(atPath: app.path)! where path.hasSuffix(".swift") {
            let code = try String(contentsOf: app.appendingPathComponent(path), encoding: .utf8)
            #expect(!code.contains("UploadQueue(") && !code.contains("RideUploadManager("), "\(path)")
        }
    }
}
