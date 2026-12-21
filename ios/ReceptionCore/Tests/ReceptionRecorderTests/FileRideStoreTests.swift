import Foundation
import Testing
import ReceptionFakes
import ReceptionModel
@testable import ReceptionRecorder

@Suite struct FileRideStoreTests {
    let root: URL
    let protection = RecordingStorageProtection()
    let store: FileRideStore
    let wall = Date(timeIntervalSince1970: 1_815_577_800)

    init() {
        root = FileManager.default.temporaryDirectory.appendingPathComponent("rc-store-\(UUID().uuidString)")
        store = FileRideStore(root: root, protection: protection)
    }

    func meta(_ startedWall: Date? = nil) -> RecordingMeta {
        RecordingMeta(id: .make(), startedMono: 100, startedWall: startedWall ?? wall, tickIntervalS: 5,
                      device: DeviceInfo(maker: "Apple", model: "iPhone16,1", osMajor: "18"),
                      start: Rig.startInfo)
    }

    func tick(_ index: Int) -> RawTick {
        RawTick(index: index, monoS: 100 + Double(index) * 5, wallTime: wall.addingTimeInterval(Double(index) * 5),
                fix: LocationFix(reading: LocationReading(lat: 32.5, lon: 34.9, accuracyM: 9, speedMps: nil, timestamp: wall), ageS: 1),
                radio: RadioSnapshot(rat: .nr, inService: true, dataState: .connected, transport: .wifi, rawTechnology: "CTRadioAccessTechnologyNRNSA"),
                device: DeviceSnapshot(batteryPct: 70, charging: false, screenOn: nil))
    }

    @Test func roundTripAndProtection() async throws {
        let m = meta()
        try await store.create(m)
        for i in 0..<3 { try await store.append(tick(i), to: m.id) }
        try await store.finish(m.id, end: RecordingEnd(reason: .user, endedMono: 115, endedWall: wall, tickCount: 3, missedTicks: 0))
        #expect(try await store.ticks(m.id) == (0..<3).map(tick))
        let saved = try #require(try await store.meta(m.id))
        #expect(saved.state == .recorded && saved.endReason == .user && saved.tickCount == 3)
        #expect(protection.protectedDirectories.map(\.lastPathComponent) == [root.lastPathComponent, m.id.value])
        await #expect(throws: RideStoreError.notRecording(m.id)) { try await store.append(tick(3), to: m.id) }
        try? FileManager.default.removeItem(at: root)
    }

    @Test func aLineCutByACrashIsSkipped() async throws {
        let m = meta()
        try await store.create(m)
        try await store.append(tick(0), to: m.id)
        try await store.append(tick(1), to: m.id)
        let file = root.appendingPathComponent(m.id.value).appendingPathComponent("ticks.jsonl")
        let handle = try FileHandle(forWritingTo: file)
        try handle.seekToEnd()
        try handle.write(contentsOf: Data(#"{"index":2,"monoS":11"#.utf8))
        try handle.close()
        #expect(try await store.ticks(m.id).map(\.index) == [0, 1])
        try? FileManager.default.removeItem(at: root)
    }

    @Test func interruptedRecordingsAreClosedAtLaunch() async throws {
        let m = meta()
        try await store.create(m)
        try await store.append(tick(0), to: m.id)
        try await store.append(tick(4), to: m.id)
        // A new store instance stands for the next app launch.
        let relaunched = FileRideStore(root: root, protection: protection)
        #expect(try await relaunched.recoverInterrupted(now: wall) == [m.id])
        let saved = try #require(try await relaunched.meta(m.id))
        #expect(saved.state == .recorded && saved.endReason == .interrupted)
        #expect(saved.tickCount == 2 && saved.missedTicks == 3 && saved.endedMono == 120)
        #expect(try await relaunched.recoverInterrupted(now: wall).isEmpty)
        try? FileManager.default.removeItem(at: root)
    }

    @Test func purgeRemovesRecordingsOlderThanSevenDays() async throws {
        let old = meta(wall.addingTimeInterval(-8 * 86_400))
        let recent = meta(wall.addingTimeInterval(-6 * 86_400))
        let running = meta(wall.addingTimeInterval(-9 * 86_400))
        for m in [old, recent, running] { try await store.create(m) }
        for m in [old, recent] {
            try await store.finish(m.id, end: RecordingEnd(reason: .user, endedMono: 200, endedWall: m.startedWall, tickCount: 0, missedTicks: 0))
        }
        #expect(try await store.purge(olderThanDays: 7, now: wall) == [old.id])
        #expect(Set(try await store.list().map(\.id)) == [recent.id, running.id])
        #expect(try await store.list().first?.id == recent.id)  // newest first
        try? FileManager.default.removeItem(at: root)
    }

    @Test func recorderWritesToTheFileStoreEndToEnd() async throws {
        let rig = Rig(store: store)
        let id = try await rig.startAndTakeFirstTick()
        rig.location.push(rig.reading())
        await rig.clock.step(by: 5)
        await rig.clock.step(by: 5)
        let summary = try #require(await rig.manager.stop())
        #expect(summary.saved && summary.tickCount == 3)
        let ticks = try await store.ticks(id)
        #expect(ticks.count == 3 && ticks[1].fix != nil)
        #expect(try await store.meta(id)?.state == .recorded)
        try? FileManager.default.removeItem(at: root)
    }
}
