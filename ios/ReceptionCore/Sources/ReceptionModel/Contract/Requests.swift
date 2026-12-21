// Upload request bodies (schema/v1/chunk, finish and delete). The ride ID and secret
// travel in the body, never in the URL (plan section 2, Upload format).

public struct ChunkRequest: Codable, Sendable, Equatable {
    public var rideId: String
    public var rideSecret: String
    public var seq: Int
    /// Present in seq 0 only.
    public var ride: RideHeader?
    public var samples: [Sample]

    public init(rideId: String, rideSecret: String, seq: Int, ride: RideHeader?, samples: [Sample]) {
        self.rideId = rideId
        self.rideSecret = rideSecret
        self.seq = seq
        self.ride = ride
        self.samples = samples
    }

    enum CodingKeys: String, CodingKey, CaseIterable {
        case rideId = "ride_id"
        case rideSecret = "ride_secret"
        case seq, ride, samples
    }

    static let keyShape = KeyShape.object(
        CodingKeys.allCases.map(\.rawValue),
        nested: [
            CodingKeys.ride.rawValue: RideHeader.keyShape,
            CodingKeys.samples.rawValue: .array(Sample.keyShape),
        ],
        integers: ["seq"]
    )
}

public struct FinishRequest: Codable, Sendable, Equatable {
    public var rideId: String
    public var rideSecret: String
    public var chunkCount: Int
    public var sampleCount: Int

    public init(rideId: String, rideSecret: String, chunkCount: Int, sampleCount: Int) {
        self.rideId = rideId
        self.rideSecret = rideSecret
        self.chunkCount = chunkCount
        self.sampleCount = sampleCount
    }

    enum CodingKeys: String, CodingKey, CaseIterable {
        case rideId = "ride_id"
        case rideSecret = "ride_secret"
        case chunkCount = "chunk_count"
        case sampleCount = "sample_count"
    }

    static let keyShape = KeyShape.object(CodingKeys.allCases.map(\.rawValue), integers: ["chunk_count", "sample_count"])
}

public struct DeleteRequest: Codable, Sendable, Equatable {
    public var rideId: String
    public var rideSecret: String

    public init(rideId: String, rideSecret: String) {
        self.rideId = rideId
        self.rideSecret = rideSecret
    }

    enum CodingKeys: String, CodingKey, CaseIterable {
        case rideId = "ride_id"
        case rideSecret = "ride_secret"
    }

    static let keyShape = KeyShape.object(CodingKeys.allCases.map(\.rawValue))
}
