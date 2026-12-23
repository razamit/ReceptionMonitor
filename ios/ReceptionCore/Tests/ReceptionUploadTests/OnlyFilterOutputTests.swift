import Foundation
@testable import ReceptionModel
import ReceptionRecorder
import Testing
@testable import ReceptionPrivacy
@testable import ReceptionUpload

/// S1: nothing but privacy filter output is sent (plan section 4, W21 S1).
///
/// Type design: `ChunkBuilder.build` takes a `PackagedRide`, which has no public
/// initializer and comes only from `RidePackager.filterAndPackage` (it runs the filter).
/// `UploadQueue.enqueue` takes only a `PreparedRide`, whose initializer is internal and
/// called only by `ChunkBuilder`. The queue sends only the bodies it stored at enqueue.
/// `SourceGuardTests` keeps those facts true; these tests check the bytes.
@Suite struct OnlyFilterOutputTests {
    static let cases: [TestSupport.PrivacyCase] = {
        let ids = (try? TestSupport.realRideCaseIDs()) ?? []
        return ids.compactMap { try? TestSupport.privacyCase($0) }
    }()

    static let filters: [String: PrivacyFilter] = {
        var out: [String: PrivacyFilter] = [:]
        for name in Set(cases.map(\.geometry)) { out[name] = try? TestSupport.filter(geometry: name) }
        return out
    }()

    static func meta(_ id: String = UUID().uuidString.lowercased()) -> RecordingMeta {
        var m = RecordingMeta(id: RecordingID(id), startedMono: 0, startedWall: Date(timeIntervalSince1970: 0),
                              tickIntervalS: 5, device: DeviceInfo(maker: "Apple", model: "iPhone16,1", osMajor: "18"),
                              start: RecordingStartInfo(appVersion: "1.0.0", consentVersion: 1, operatorMccmnc: "42502"))
        m.state = .recorded
        return m
    }

    /// Submits one recording through the manager and runs the queue against a healthy
    /// fake server. Returns the filter result and the decoded chunk bodies sent.
    static func sendThroughApp(_ c: TestSupport.PrivacyCase, ticks: [RawTick]) async throws
        -> (FilterResult, [ChunkRequest], RecordingTransport, UploadQueue) {
        let filter = try #require(filters[c.geometry])
        let transport = RecordingTransport()
        let queue = try UploadQueue(directory: TestSupport.tempDir(), protection: NoStorageProtection(),
                                    transport: transport, clock: ManualClock())
        let manager = RideUploadManager(queue: queue, filter: filter)
        _ = try await manager.submit(meta: meta(), ticks: ticks)
        #expect(await queue.run() == .done)
        let result = filter.run(RecordingAdapter.recording(from: ticks, geomVersion: filter.geometry.geomVersion))
        var chunks: [ChunkRequest] = []
        for (request, json) in zip(transport.requests, try transport.jsonBodies()) {
            switch request.call {
            case .chunk: chunks.append(try ContractCoding.decodeChunk(json))
            case .finish: _ = try ContractCoding.decodeFinish(json)
            case .delete: _ = try ContractCoding.decodeDelete(json)
            }
        }
        return (result, chunks, transport, queue)
    }

    @Test func fixtureSetIsLoaded() {
        #expect(Self.cases.count == 300)
        #expect(Self.cases.filter { $0.expectedRides > 0 }.count == 118)
    }

    /// Every sample sent is one of the filter's kept samples, in order, and every header
    /// field the filter decides comes from the filter.
    @Test func everySentSampleIsAFilterSample() async throws {
        var checkedRides = 0
        var failures: [String] = []
        for c in Self.cases.filter({ $0.expectedRides > 0 }).prefix(60) {
            let ticks = TestSupport.rawTicks(c.recording)
            let (result, chunks, _, _) = try await Self.sendThroughApp(c, ticks: ticks)
            let byRide = Dictionary(grouping: chunks, by: \.rideId)
            if byRide.count != result.rides.count { failures.append("\(c.id): \(byRide.count) rides sent") }
            for ride in result.rides {
                // Match the sent ride by its first sample's offset 0 position.
                guard let sent = byRide.values.first(where: { group in
                    let h = group.first { $0.seq == 0 }?.ride
                    return h?.startedHour == ride.startedHour && h?.sampleCount == ride.sampleCount
                        && group.sorted { $0.seq < $1.seq }.first?.samples.first?.lat == ride.samples.first?.lat
                }) else {
                    failures.append("\(c.id): ride \(ride.fromStation)-\(ride.toStation) not sent")
                    continue
                }
                let ordered = sent.sorted { $0.seq < $1.seq }
                #expect(ordered.map(\.seq) == Array(0..<ordered.count))
                let header = try #require(ordered.first?.ride)
                #expect(ordered.dropFirst().allSatisfy { $0.ride == nil })
                let samples = ordered.flatMap(\.samples)
                if samples.count != ride.samples.count { failures.append("\(c.id): sample count") }
                for (a, b) in zip(ride.samples, samples)
                where a.lat != b.lat || a.lon != b.lon || a.tOffsetS != b.tOffsetS || a.locSource != b.locSource
                    || a.accuracyM != b.accuracyM || a.speedMps != b.speedMps {
                    failures.append("\(c.id): sample at tick \(a.tick) differs")
                    break
                }
                if header.durationS != ride.durationS || header.startedHour != ride.startedHour
                    || header.geomVersion != Self.filters[c.geometry]?.geometry.geomVersion
                    || header.lateralP50M != ride.lateralP50M || header.lateralP90M != ride.lateralP90M {
                    failures.append("\(c.id): header differs from the filter")
                }
                checkedRides += 1
            }
        }
        #expect(checkedRides >= 50)
        #expect(failures.isEmpty, "\(failures.prefix(10))")
    }

    /// A recording without a kept leg sends nothing and shows as too short.
    @Test func noKeptLegSendsNothing() async throws {
        let empty = Self.cases.filter { $0.expectedRides == 0 }.prefix(20)
        #expect(empty.count >= 10)
        for c in empty {
            let (_, _, transport, queue) = try await Self.sendThroughApp(c, ticks: TestSupport.rawTicks(c.recording))
            #expect(transport.requests.isEmpty, "\(c.id)")
            #expect(await queue.rides().map(\.status) == [.tooShort], "\(c.id)")
        }
    }

    /// Non-interference at the upload layer: radio, test and device values of ticks
    /// outside the kept legs never change a byte sent. Changing a kept tick does (control).
    @Test func valuesOutsideKeptTicksNeverReachTheWire() async throws {
        var checked = 0
        for c in Self.cases.filter({ $0.expectedRides > 0 }).prefix(30) {
            let filter = try #require(Self.filters[c.geometry])
            let base = TestSupport.rawTicks(c.recording)
            let (result, packaged) = RidePackager.filterAndPackage(base, filter: filter)
            let kept = Set(result.rides.flatMap { $0.samples.map(\.tick) })
            var other = base
            for i in other.indices where !kept.contains(i) {
                other[i] = TestSupport.rawTicks(c.recording, salt: 17)[i]
            }
            #expect(other != base)
            let identity = RideIdentity(rideId: "6f1c0c1e-8f0a-4b7e-9d53-2a4c1e7b9f10",
                                        rideSecret: String(repeating: "A", count: 43))
            func bytes(_ ticks: [RawTick]) throws -> [Data] {
                let (_, rides) = RidePackager.filterAndPackage(ticks, filter: filter)
                return try rides.flatMap { ride -> [Data] in
                    let p = try ChunkBuilder.build(ride, template: TestSupport.template, identity: identity)
                    return p.chunkBodies + [p.finishBody]
                }
            }
            #expect(try bytes(base) == bytes(other), "\(c.id)")
            // Control: a kept tick's radio value does reach the wire.
            var touched = base
            if let k = kept.min() {
                let rat: RadioAccess = touched[k].radio.reading?.rat == .nr ? .lte : .nr
                touched[k].radio.reading?.rat = rat
                #expect(try bytes(base) != bytes(touched), "\(c.id) control")
            }
            #expect(packaged.count == result.rides.count)
            checked += 1
        }
        #expect(checked == 30)
    }

    /// Ticket 0027: a kept tick whose radio was not read goes out at its own place and time
    /// without the radio group, and a tick without service goes out as `NONE`, `false`.
    @Test func anUnreadRadioIsSentWithoutTheGroupAndNoServiceIsSentAsRead() async throws {
        let c = try #require(Self.cases.first { $0.expectedRides == 1 })
        let filter = try #require(Self.filters[c.geometry])
        var ticks = TestSupport.rawTicks(c.recording)
        let kept = filter.run(RecordingAdapter.recording(from: ticks, geomVersion: filter.geometry.geomVersion))
            .rides[0].samples.map(\.tick)
        try #require(kept.count > 6)
        ticks[kept[1]].radio = RadioSnapshot(reading: nil)
        ticks[kept[2]].radio = RadioSnapshot(reading: nil, rawTechnology: "CTRadioAccessTechnology6G")
        ticks[kept[4]].radio = RadioSnapshot(rat: .none, dataState: .disconnected, transport: .none)

        let (result, chunks, transport, _) = try await Self.sendThroughApp(c, ticks: ticks)
        let samples = chunks.sorted { $0.seq < $1.seq }.flatMap(\.samples)
        #expect(samples.map(\.tOffsetS) == result.rides[0].samples.map(\.tOffsetS))
        for (i, s) in samples.enumerated() {
            if i == 1 || i == 2 {
                #expect(s.rat == nil && s.inService == nil && s.dataState == nil && s.transport == nil)
                #expect(s.batteryPct == ticks[kept[i]].device.batteryPct)
            } else if i == 4 {
                #expect(s.rat == RadioAccess.none && s.inService == false && s.dataState == .disconnected)
                #expect(s.transport == Transport.none)
            } else {
                #expect(s.inService == true && s.dataState == .connected && s.transport == .cellular)
            }
        }
        // The raw technology string stays on the phone.
        for body in try transport.jsonBodies() {
            #expect(!String(decoding: body, as: UTF8.self).contains("CTRadioAccess"))
        }
    }

    /// Without a filter (no readable geometry) nothing is queued.
    @Test func noFilterQueuesNothing() async throws {
        let transport = RecordingTransport()
        let queue = try UploadQueue(directory: TestSupport.tempDir(), protection: NoStorageProtection(),
                                    transport: transport, clock: ManualClock())
        let manager = RideUploadManager(queue: queue, filter: nil)
        let c = try #require(Self.cases.first { $0.expectedRides > 0 })
        await #expect(throws: RideUploadManager.Failure.noFilter) {
            try await manager.submit(meta: Self.meta(), ticks: TestSupport.rawTicks(c.recording))
        }
        _ = await queue.run()
        #expect(transport.requests.isEmpty)
        #expect(await queue.rides().isEmpty)
    }

    /// A recording is filtered and queued once; a repeat sends nothing new.
    @Test func recordingIsSubmittedOnce() async throws {
        let c = try #require(Self.cases.first { $0.expectedRides > 0 })
        let filter = try #require(Self.filters[c.geometry])
        let queue = try UploadQueue(directory: TestSupport.tempDir(), protection: NoStorageProtection(),
                                    transport: RecordingTransport(), clock: ManualClock())
        let manager = RideUploadManager(queue: queue, filter: filter)
        let m = Self.meta()
        let ticks = TestSupport.rawTicks(c.recording)
        guard case let .queued(ids) = try await manager.submit(meta: m, ticks: ticks) else {
            Issue.record("not queued")
            return
        }
        #expect(ids.count == c.expectedRides)
        #expect(try await manager.submit(meta: m, ticks: ticks) == .alreadySubmitted)
        #expect(await queue.rides().count == ids.count)
        var noOperator = Self.meta()
        noOperator.operatorMccmnc = nil
        await #expect(throws: RideUploadManager.Failure.noOperator) {
            try await manager.submit(meta: noOperator, ticks: ticks)
        }
    }
}
