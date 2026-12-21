import Foundation
import ReceptionModel

/// What the recording screen shows. Published after every tick.
public struct RecorderStatus: Sendable, Equatable {
    public enum Phase: Sendable, Equatable {
        case idle
        case recording
        case finished(EndReason)
    }

    public var phase: Phase
    public var recordingID: RecordingID?
    public var startedWall: Date?
    public var elapsedS: Double
    public var tickCount: Int
    public var missedTicks: Int
    public var lastTick: RawTick?
    /// Seconds since Start of the last on-track fix.
    public var lastOnTrackS: Double?

    public static let idle = RecorderStatus(phase: .idle, recordingID: nil, startedWall: nil, elapsedS: 0,
                                            tickCount: 0, missedTicks: 0, lastTick: nil, lastOnTrackS: nil)
}

/// The result of one recording.
public struct RecordingSummary: Sendable, Equatable {
    public var id: RecordingID
    public var reason: EndReason
    public var tickCount: Int
    public var missedTicks: Int
    public var durationS: Double
    /// False when the store refused the end write; the recording is then left in
    /// `recording` and `recoverInterrupted` closes it at the next launch.
    public var saved: Bool
}

public enum RecorderError: Error, Equatable {
    case alreadyRecording
}
