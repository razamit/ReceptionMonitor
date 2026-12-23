import Foundation
@testable import ReceptionModel
import Testing
@testable import ReceptionPrivacy
@testable import ReceptionUpload

/// Chunk splitting, the server's chunk 0 rule, integer literals, gzip and the payload caps.
@Suite struct ChunkBuilderTests {
    static let identity = RideIdentity(rideId: "6f1c0c1e-8f0a-4b7e-9d53-2a4c1e7b9f10",
                                       rideSecret: String(repeating: "A", count: 43))

    /// A synthetic filtered ride of `n` samples with every iOS field set. Only tests can
    /// make one (internal initializers through `@testable`).
    static func packaged(_ n: Int) -> PackagedRide {
        let filtered = (0..<n).map { i in
            FilteredSample(tick: i, tOffsetS: i * 5, lat: 32.0 + Double(i) * 0.00011, lon: 34.81234,
                           locSource: .gps, line: "L1", m: Double(i) * 12, accuracyM: 12, speedMps: 21.5)
        }
        let samples = filtered.map { f -> Sample in
            var s = Sample(tOffsetS: f.tOffsetS, lat: f.lat, lon: f.lon, locSource: .gps,
                           radio: RadioReading(rat: .lte, dataState: .connected, transport: .cellular))
            s.accuracyM = 12
            s.speedMps = 21.5
            s.latencyMs = 84.25
            s.probeOk = true
            s.connReused = true
            s.connectMs = 120.5
            s.colo = "TLV"
            s.asnGroup = "cellcom"
            s.downKbps = 12_345.6
            s.downBytes = 100_000
            s.downMs = 640
            s.upKbps = 2_345.6
            s.upBytes = 25_000
            s.upMs = 810
            s.batteryPct = 77
            s.charging = false
            s.screenOn = false
            return s
        }
        let ride = FilteredRide(fromStation: "haifa-hof-hacarmel", toStation: "tel-aviv-savidor",
                                startedHour: "2027-01-05T07:00:00+02:00", durationS: max(0, (n - 1) * 5),
                                sampleCount: n, lateralP50M: 3.5, lateralP90M: 8.0, samples: filtered)
        return PackagedRide(ride: ride, samples: samples, testBytesDown: n * 100_000, testBytesUp: n * 25_000,
                            geomVersion: "2026-12-20.3")
    }

    @Test(arguments: [1, 2, 60, 499, 500, 501, 999, 1000, 1001, 1500, 3599, 3600])
    func fillsChunkZeroFirst(n: Int) throws {
        let p = try ChunkBuilder.build(Self.packaged(n), template: TestSupport.template, identity: Self.identity)
        let chunks = try p.chunkBodies.map(ContractCoding.decodeChunk)
        #expect(chunks.map(\.seq) == Array(0..<chunks.count))
        #expect(chunks.count == (n + 499) / 500)
        #expect(chunks.dropLast().allSatisfy { $0.samples.count == 500 })
        #expect(chunks.reduce(0) { $0 + $1.samples.count } == n)
        #expect(chunks[0].ride?.sampleCount == n)
        #expect(chunks.dropFirst().allSatisfy { $0.ride == nil })
        // The W06 fix round rule: sample_count <= max(500, 8 x samples in chunk 0).
        #expect(n <= max(500, 8 * chunks[0].samples.count))
        let finish = try ContractCoding.decodeFinish(p.finishBody)
        #expect(finish.chunkCount == chunks.count && finish.sampleCount == n)
        #expect(try ContractCoding.decodeDelete(p.deleteBody)
            == DeleteRequest(rideId: Self.identity.rideId, rideSecret: Self.identity.rideSecret))
        #expect(p.summary.fromStation == "haifa-hof-hacarmel" && p.summary.sampleCount == n)
    }

    @Test func refusesMoreThanTheRideLimit() {
        #expect(throws: ChunkBuilder.Failure.tooManySamples(3601)) {
            try ChunkBuilder.build(Self.packaged(3601), template: TestSupport.template, identity: Self.identity)
        }
    }

    /// A body that breaks the contract is never queued (fail closed).
    @Test func refusesContractViolations() {
        var template = TestSupport.template
        template.operatorMccmnc = "bad"
        #expect(throws: ChunkBuilder.Failure.self) {
            try ChunkBuilder.build(Self.packaged(10), template: template, identity: Self.identity)
        }
        let badIdentity = RideIdentity(rideId: "not-a-uuid", rideSecret: "x")
        #expect(throws: ChunkBuilder.Failure.self) {
            try ChunkBuilder.build(Self.packaged(10), template: TestSupport.template, identity: badIdentity)
        }
    }

    /// W07 refuses an integer field written as `146.0`. Every integer key of schema/v1 is
    /// written without a fraction or exponent.
    @Test func integersAreWrittenAsIntegers() throws {
        let keys = try Self.integerKeys()
        #expect(keys.contains("t_offset_s") && keys.contains("seq") && keys.contains("battery_pct"))
        let p = try ChunkBuilder.build(Self.packaged(1200), template: TestSupport.template, identity: Self.identity)
        var seen = Set<String>()
        for body in p.chunkBodies + [p.finishBody] {
            let text = String(decoding: body, as: UTF8.self)
            for key in keys {
                var rest = text[...]
                while let r = rest.range(of: "\"\(key)\":") {
                    seen.insert(key)
                    let value = rest[r.upperBound...].prefix { "-0123456789.eE+".contains($0) }
                    #expect(!value.isEmpty && value.allSatisfy { "-0123456789".contains($0) }, "\(key): \(value)")
                    rest = rest[r.upperBound...]
                }
            }
        }
        #expect(seen.isSuperset(of: ["t_offset_s", "seq", "sample_count", "duration_s", "chunk_count", "battery_pct",
                                     "down_bytes", "up_ms", "consent_version", "test_bytes_down"]))
    }

    /// The fullest iOS chunk fits the payload caps (100 KB gzip, 600 KB JSON) and gzip
    /// round trips. The stored body is a gzip stream (magic 1f 8b).
    @Test func gzipAndCaps() throws {
        let params = try TestSupport.uploadParams()
        let p = try ChunkBuilder.build(Self.packaged(500), template: TestSupport.template, identity: Self.identity,
                                       params: params)
        let json = p.chunkBodies[0]
        let gz = try Gzip.compress(json)
        #expect(gz.prefix(2) == Data([0x1F, 0x8B]))
        #expect(json.count <= params.maxChunkJSONBytes && gz.count <= params.maxChunkGzipBytes)
        #expect(try Gzip.decompress(gz) == json)
        #expect(try Gzip.compress(json) == gz)
        #expect(throws: Gzip.Failure.self) { try Gzip.decompress(Data("not gzip".utf8)) }
        #expect(throws: Gzip.Failure.self) { try Gzip.decompress(gz.prefix(gz.count / 2)) }
    }

    @Test func paramsMatchTheSharedFile() throws {
        let p = try TestSupport.uploadParams()
        #expect(p == UploadParams())
    }

    static func integerKeys() throws -> Set<String> {
        var out = Set<String>()
        func walk(_ x: Any) {
            if let d = x as? [String: Any] {
                if let props = d["properties"] as? [String: Any] {
                    for (k, v) in props {
                        guard let p = v as? [String: Any] else { continue }
                        let t = p["type"]
                        if (t as? String) == "integer" || ((t as? [String])?.contains("integer") ?? false) { out.insert(k) }
                    }
                }
                d.values.forEach(walk)
            } else if let a = x as? [Any] {
                a.forEach(walk)
            }
        }
        for name in ["chunk", "ride", "sample", "finish", "delete", "common"] {
            walk(try TestSupport.json("schema/v1/\(name).schema.json"))
        }
        return out
    }
}
