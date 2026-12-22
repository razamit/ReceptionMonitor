import Foundation

/// What My rides shows of a ride. Stations are absent for rides that never had a kept leg.
public struct RideSummary: Codable, Sendable, Equatable {
    public var fromStation: String?
    public var toStation: String?
    /// `started_hour` as sent (Israel time, on the hour).
    public var startedHour: String?
    public var durationS: Int?
    public var sampleCount: Int?

    public init(fromStation: String? = nil, toStation: String? = nil, startedHour: String? = nil,
                durationS: Int? = nil, sampleCount: Int? = nil) {
        self.fromStation = fromStation
        self.toStation = toStation
        self.startedHour = startedHour
        self.durationS = durationS
        self.sampleCount = sampleCount
    }
}

/// The request bodies of one ride, as JSON. Its initializer is internal and its only
/// caller in this module is `ChunkBuilder.build`, which takes a `PackagedRide`, the
/// privacy filter's output. `UploadQueue.enqueue` takes nothing else, and the queue sends
/// only bodies it stored from a `PreparedRide`. So no other content can reach the wire
/// (plan section 4; the source guard test in ReceptionUploadTests keeps it that way).
public struct PreparedRide: Sendable, Equatable {
    public let rideId: String
    /// The deletion code shown in My rides. Never logged.
    public let rideSecret: String
    public let summary: RideSummary
    let chunkBodies: [Data]
    let finishBody: Data
    let deleteBody: Data

    public var chunkCount: Int { chunkBodies.count }

    init(rideId: String, rideSecret: String, summary: RideSummary, chunkBodies: [Data], finishBody: Data,
         deleteBody: Data) {
        self.rideId = rideId
        self.rideSecret = rideSecret
        self.summary = summary
        self.chunkBodies = chunkBodies
        self.finishBody = finishBody
        self.deleteBody = deleteBody
    }
}
