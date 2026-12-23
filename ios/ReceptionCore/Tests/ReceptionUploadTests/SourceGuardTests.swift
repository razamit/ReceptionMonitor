import Foundation
import Testing

/// Keeps the type design of S1 true as the code changes: the only way content reaches the
/// wire is filter output, through `ChunkBuilder`, the queue's store and its one send call.
@Suite struct SourceGuardTests {
    static let sources = TestSupport.url("ios/ReceptionCore/Sources")

    /// (path relative to Sources, code with comments removed)
    static func files(_ target: String) throws -> [(String, String)] {
        let dir = sources.appendingPathComponent(target)
        let paths = FileManager.default.enumerator(atPath: dir.path)?.compactMap { $0 as? String } ?? []
        return try paths.filter { $0.hasSuffix(".swift") }.sorted().map { rel in
            let text = try String(contentsOf: dir.appendingPathComponent(rel), encoding: .utf8)
            let code = text.split(separator: "\n", omittingEmptySubsequences: false)
                .map { line -> Substring in
                    guard let r = line.range(of: "//") else { return line }
                    return line[..<r.lowerBound]
                }
                .joined(separator: "\n")
            return ("\(target)/\(rel)", code)
        }
    }

    static func uses(_ needle: String, in target: String) throws -> [String] {
        try files(target).filter { $0.1.contains(needle) }.map(\.0)
    }

    @Test func onlyTheBuilderMakesPreparedRides() throws {
        #expect(try Self.uses("PreparedRide(", in: "ReceptionUpload") == ["ReceptionUpload/Build/ChunkBuilder.swift"])
        #expect(try Self.uses("ChunkRequest(", in: "ReceptionUpload") == ["ReceptionUpload/Build/ChunkBuilder.swift"])
        #expect(try Self.uses("FinishRequest(", in: "ReceptionUpload") == ["ReceptionUpload/Build/ChunkBuilder.swift"])
        #expect(try Self.uses("DeleteRequest(", in: "ReceptionUpload") == ["ReceptionUpload/Build/ChunkBuilder.swift"])
        // The initializer stays internal: no `public init` in PreparedRide.swift.
        let prepared = try Self.files("ReceptionUpload").first { $0.0.hasSuffix("Build/PreparedRide.swift") }!.1
        let body = prepared[prepared.range(of: "struct PreparedRide")!.lowerBound...]
        #expect(!body.contains("public init"))
        #expect(!body.contains("Codable") && !body.contains("Decodable"))
    }

    @Test func packagedRidesComeOnlyFromTheFilter() throws {
        let packager = try Self.files("ReceptionPrivacy").first { $0.0.hasSuffix("App/RidePackager.swift") }!.1
        #expect(!packager.contains("public static func package("))
        #expect(!packager.contains("public init"))
        let decl = packager[packager.range(of: "struct PackagedRide")!.lowerBound...]
        #expect(!decl.prefix(400).contains("Codable"))
        #expect(try Self.uses("PackagedRide(", in: "ReceptionPrivacy") == ["ReceptionPrivacy/App/RidePackager.swift"])
        #expect(try Self.uses("PackagedRide(", in: "ReceptionUpload").isEmpty)
    }

    @Test func onlyTheQueueSends() throws {
        #expect(try Self.uses(".send(", in: "ReceptionUpload") == ["ReceptionUpload/Queue/UploadQueue.swift"])
        #expect(try Self.uses("writeBodies(", in: "ReceptionUpload").sorted()
            == ["ReceptionUpload/Queue/UploadQueue.swift", "ReceptionUpload/Store/UploadStore.swift"])
        // The queue hands over only bodies read from its store.
        let queue = try Self.files("ReceptionUpload").first { $0.0.hasSuffix("Queue/UploadQueue.swift") }!.1
        #expect(queue.components(separatedBy: "UploadRequest(").count == 2)
        #expect(queue.contains("store.body(rideId: rideId, call: call, seq: seq)"))
    }

    /// Only the manager touches recordings, and only through `filterAndPackage`.
    @Test func rawTicksGoOnlyThroughTheFilter() throws {
        #expect(try Self.uses("RawTick", in: "ReceptionUpload") == ["ReceptionUpload/Manager/RideUploadManager.swift"])
        #expect(try Self.uses("FilterResult", in: "ReceptionUpload").isEmpty)
        let manager = try Self.files("ReceptionUpload").first { $0.0.hasSuffix("Manager/RideUploadManager.swift") }!.1
        #expect(manager.contains("RidePackager.filterAndPackage(ticks, filter: filter)"))
    }
}
