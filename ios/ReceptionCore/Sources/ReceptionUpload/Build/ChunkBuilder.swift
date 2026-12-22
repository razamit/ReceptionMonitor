import Foundation
import ReceptionModel
import ReceptionPrivacy

/// Cuts one filtered ride into upload requests (plan section 2, Upload format).
///
/// Chunk 0 is filled first, up to `maxSamplesPerChunk`, then the next chunk, so the
/// server's rule `sample_count <= max(500, max_chunks x samples in chunk 0)` always holds.
/// Every body is checked against the contract before it is accepted; a body that fails
/// is never queued (fail closed).
public enum ChunkBuilder {
    public enum Failure: Error, Equatable {
        case empty
        case tooManySamples(Int)
        case contract(String)
        case tooLarge(seq: Int)
    }

    /// - Parameters:
    ///   - ride: the privacy filter's output for one leg (see `PackagedRide`).
    ///   - template: device, app and operator fields; the filter's fields override it.
    ///   - identity: a fresh ride ID and secret per ride.
    public static func build(_ ride: PackagedRide, template: RideHeader, identity: RideIdentity,
                             params: UploadParams = UploadParams()) throws -> PreparedRide {
        let samples = ride.samples
        guard !samples.isEmpty else { throw Failure.empty }
        guard samples.count <= params.maxSamplesPerRide,
              samples.count <= params.maxChunks * params.maxSamplesPerChunk
        else { throw Failure.tooManySamples(samples.count) }

        let header = ride.header(from: template)
        var bodies: [Data] = []
        var start = 0
        while start < samples.count {
            let end = min(start + params.maxSamplesPerChunk, samples.count)
            let seq = bodies.count
            let chunk = ChunkRequest(rideId: identity.rideId, rideSecret: identity.rideSecret, seq: seq,
                                     ride: seq == 0 ? header : nil, samples: Array(samples[start..<end]))
            try check(ContractValidator.validate(chunk))
            let json = try ContractCoding.encode(chunk)
            guard json.count <= params.maxChunkJSONBytes,
                  try Gzip.compress(json).count <= params.maxChunkGzipBytes
            else { throw Failure.tooLarge(seq: seq) }
            bodies.append(json)
            start = end
        }
        let chunk0 = min(samples.count, params.maxSamplesPerChunk)
        guard header.sampleCount == samples.count,
              header.sampleCount <= max(params.maxSamplesPerChunk, params.maxChunks * chunk0)
        else { throw Failure.contract("sample_count") }

        let finish = FinishRequest(rideId: identity.rideId, rideSecret: identity.rideSecret,
                                   chunkCount: bodies.count, sampleCount: samples.count)
        try check(ContractValidator.validate(finish))
        let delete = DeleteRequest(rideId: identity.rideId, rideSecret: identity.rideSecret)
        try check(ContractValidator.validate(delete))

        let summary = RideSummary(fromStation: ride.ride.fromStation, toStation: ride.ride.toStation,
                                  startedHour: header.startedHour, durationS: header.durationS,
                                  sampleCount: header.sampleCount)
        return PreparedRide(rideId: identity.rideId, rideSecret: identity.rideSecret, summary: summary,
                            chunkBodies: bodies, finishBody: try ContractCoding.encode(finish),
                            deleteBody: try ContractCoding.encode(delete))
    }

    private static func check(_ violations: [ContractViolation]) throws {
        if let first = violations.first { throw Failure.contract(first.description) }
    }
}
