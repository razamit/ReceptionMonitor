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
                radio: RadioSnapshot(rat: .nr, dataState: .connected, transport: .wifi, rawTechnology: "CTRadioAccessTechnologyNRNSA"),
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
        // Item 6: every file gets the protection itself, meta.json on each rewrite.
        #expect(protection.protectedFiles.map(\.lastPathComponent) == ["meta.json", "ticks.jsonl", "meta.json"])
        let ticksPath = root.appendingPathComponent(m.id.value).appendingPathComponent("ticks.jsonl").path
        let perms = try FileManager.default.attributesOfItem(atPath: ticksPath)[.posixPermissions] as? Int
        #expect(perms == 0o600)
        await #expect(throws: RideStoreError.notRecording(m.id)) { try await store.append(tick(3), to: m.id) }
        try? FileManager.default.removeItem(at: root)
    }

    /// Ticket 0027: "not read" and "no service" stay different on disk.
    @Test func notReadAndNoServiceStayDifferentInTheStore() async throws {
        let m = meta()
        let radios = [RadioSnapshot(reading: nil), RadioSnapshot(reading: nil, rawTechnology: "CTRadioAccessTechnology6G"),
                      RadioSnapshot(rat: .none, dataState: .disconnected, transport: .none),
                      RadioSnapshot(rat: .lte, dataState: .unknown, transport: .none, rawTechnology: "CTRadioAccessTechnologyLTE")]
        try await store.create(m)
        for (i, radio) in radios.enumerated() {
            var t = tick(i)
            t.radio = radio
            try await store.append(t, to: m.id)
        }
        #expect(try await store.ticks(m.id).map(\.radio) == radios)
        try? FileManager.default.removeItem(at: root)
    }

    /// Ticks stored by a build from before ticket 0027 had the four values directly under
    /// `radio`. They still decode. `NONE` there did not say whether the radio was read.
    @Test func ticksOfAnOlderBuildDecode() async throws {
        let m = meta()
        try await store.create(m)
        let old = [
            #"{"dataState":"connected","inService":true,"rat":"NR","rawTechnology":"CTRadioAccessTechnologyNRNSA","transport":"wifi"}"#,
            #"{"dataState":"unknown","inService":false,"rat":"NONE","transport":"none"}"#,
            #"{"dataState":"disconnected","inService":false,"rat":"NONE","transport":"none"}"#,
            #"{"dataState":"connected","inService":true,"rat":"NONE","rawTechnology":"CTRadioAccessTechnology6G","transport":"cellular"}"#,
        ]
        let lines = old.enumerated().map { i, radio in
            #"{"device":{"batteryPct":70},"index":\#(i),"monoS":\#(100 + i * 5),"radio":\#(radio),"wallTime":1815577800}"# + "\n"
        }
        let file = root.appendingPathComponent(m.id.value).appendingPathComponent("ticks.jsonl")
        let handle = try FileHandle(forWritingTo: file)
        try handle.seekToEnd()
        try handle.write(contentsOf: Data(lines.joined().utf8))
        try handle.close()
        let ticks = try await store.ticks(m.id)
        #expect(ticks.map(\.index) == [0, 1, 2, 3])
        #expect(ticks.map(\.radio) == [
            RadioSnapshot(rat: .nr, dataState: .connected, transport: .wifi, rawTechnology: "CTRadioAccessTechnologyNRNSA"),
            RadioSnapshot(reading: nil),
            RadioSnapshot(reading: nil),
            RadioSnapshot(reading: nil, rawTechnology: "CTRadioAccessTechnology6G"),
        ])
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

    @Test func theRunningRecordingCannotBeDeletedWithoutForce() async throws {
        let m = meta()
        try await store.create(m)
        try await store.append(tick(0), to: m.id)
        await #expect(throws: RideStoreError.stillRecording(m.id)) { try await store.discard(m.id) }
        try await store.append(tick(1), to: m.id)  // still recording
        // Also refused when only the meta says recording (no open handle in this instance).
        let other = FileRideStore(root: root, protection: protection)
        await #expect(throws: RideStoreError.stillRecording(m.id)) { try await other.discard(m.id) }
        try await store.finish(m.id, end: RecordingEnd(reason: .user, endedMono: 105, endedWall: wall, tickCount: 2, missedTicks: 0))
        try await store.discard(m.id)
        #expect(try await store.meta(m.id) == nil)
        try? FileManager.default.removeItem(at: root)
    }

    @Test func launchHousekeepingBetweenCreateAndTickZeroKeepsTheRecording() async throws {
        let m = meta()
        try await store.create(m)
        #expect(try await store.recoverInterrupted(now: wall).isEmpty)
        try await store.append(tick(0), to: m.id)
        #expect(try await store.meta(m.id)?.state == .recording)
        try? FileManager.default.removeItem(at: root)
    }

    @Test func purgeRemovesUnreadableFoldersAfterSevenDays() async throws {
        try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
        func damaged(_ name: String, ageDays: Double) throws -> URL {
            let dir = root.appendingPathComponent(name, isDirectory: true)
            try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: false)
            try Data("{not json".utf8).write(to: dir.appendingPathComponent("meta.json"))
            try Data("{\"lat\":32.5}\n".utf8).write(to: dir.appendingPathComponent("ticks.jsonl"))
            let date = wall.addingTimeInterval(-ageDays * 86_400)
            for path in [dir.appendingPathComponent("meta.json"), dir.appendingPathComponent("ticks.jsonl"), dir] {
                try FileManager.default.setAttributes([.modificationDate: date], ofItemAtPath: path.path)
            }
            return dir
        }
        _ = try damaged("old-damaged", ageDays: 8)
        _ = try damaged("recent-damaged", ageDays: 2)
        let noMeta = root.appendingPathComponent("old-no-meta", isDirectory: true)
        try FileManager.default.createDirectory(at: noMeta, withIntermediateDirectories: false)
        try FileManager.default.setAttributes([.modificationDate: wall.addingTimeInterval(-9 * 86_400)], ofItemAtPath: noMeta.path)
        let removed = try await store.purge(olderThanDays: 7, now: wall)
        #expect(Set(removed.map(\.value)) == ["old-damaged", "old-no-meta"])
        #expect(try FileManager.default.contentsOfDirectory(atPath: root.path) == ["recent-damaged"])
        try? FileManager.default.removeItem(at: root)
    }

    @Test func oneFailingDeleteDoesNotStopThePurge() async throws {
        let stuck = meta(wall.addingTimeInterval(-8 * 86_400))
        let old = meta(wall.addingTimeInterval(-9 * 86_400))
        for m in [stuck, old] {
            try await store.create(m)
            try await store.append(tick(0), to: m.id)
            try await store.finish(m.id, end: RecordingEnd(reason: .user, endedMono: 100, endedWall: m.startedWall, tickCount: 1, missedTicks: 0))
        }
        let stuckDir = root.appendingPathComponent(stuck.id.value)
        try FileManager.default.setAttributes([.posixPermissions: 0o500], ofItemAtPath: stuckDir.path)
        defer {
            try? FileManager.default.setAttributes([.posixPermissions: 0o700], ofItemAtPath: stuckDir.path)
            try? FileManager.default.removeItem(at: root)
        }
        #expect(try await store.purge(olderThanDays: 7, now: wall) == [old.id])
        #expect(try await store.list().map(\.id) == [stuck.id])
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
