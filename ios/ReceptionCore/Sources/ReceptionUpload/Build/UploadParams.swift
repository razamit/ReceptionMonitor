import Foundation

/// The `upload` block of `schema/params.json`: chunk limits and the retry rules of plan
/// section 2. The defaults equal params version 1.
public struct UploadParams: Sendable, Equatable {
    public var maxChunks = 8
    public var maxSamplesPerChunk = 500
    public var maxSamplesPerRide = 3600
    public var maxChunkGzipBytes = 102_400
    public var maxChunkJSONBytes = 614_400
    /// Delay after the n-th failure in a row; the last value repeats.
    public var retryBackoffS: [Double] = [60, 300, 1800, 7200, 86400]
    public var keepIfOnly429503NetworkDays: Double = 30
    public var giveUpAfterOther5xxDays: Double = 14

    public init() {}

    public enum Failure: Error, Equatable {
        case missingUploadBlock
        case badValue(String)
    }

    /// Reads the `upload` block of params.json. Missing keys keep their defaults; a value
    /// of the wrong type or range throws.
    public init(paramsJSON data: Data) throws {
        guard let root = try JSONSerialization.jsonObject(with: data) as? [String: Any],
              let up = root["upload"] as? [String: Any] else { throw Failure.missingUploadBlock }
        func int(_ key: String, _ current: Int) throws -> Int {
            guard let raw = up[key] else { return current }
            guard let n = raw as? NSNumber, n.doubleValue == n.doubleValue.rounded(), n.intValue > 0 else {
                throw Failure.badValue(key)
            }
            return n.intValue
        }
        func days(_ key: String, _ current: Double) throws -> Double {
            guard let raw = up[key] else { return current }
            guard let n = raw as? NSNumber, n.doubleValue > 0 else { throw Failure.badValue(key) }
            return n.doubleValue
        }
        maxChunks = try int("max_chunks", maxChunks)
        maxSamplesPerChunk = try int("max_samples_per_chunk", maxSamplesPerChunk)
        maxSamplesPerRide = try int("max_samples_per_ride", maxSamplesPerRide)
        maxChunkGzipBytes = try int("max_chunk_gzip_bytes", maxChunkGzipBytes)
        maxChunkJSONBytes = try int("max_chunk_json_bytes", maxChunkJSONBytes)
        keepIfOnly429503NetworkDays = try days("keep_if_only_429_503_network_days", keepIfOnly429503NetworkDays)
        giveUpAfterOther5xxDays = try days("give_up_after_other_5xx_days", giveUpAfterOther5xxDays)
        if let raw = up["retry_backoff_s"] {
            guard let list = raw as? [NSNumber], !list.isEmpty, list.allSatisfy({ $0.doubleValue > 0 }) else {
                throw Failure.badValue("retry_backoff_s")
            }
            retryBackoffS = list.map(\.doubleValue)
        }
    }
}
