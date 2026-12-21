import ReceptionModel

/// Decides whether a fix counts as "on track" for the end rules. The recorder has no
/// rail geometry: the app passes `CorridorFixJudge` (ReceptionPrivacy, F1 and F2), and
/// `UsableFixJudge` (F1 only) is the default when none is given.
public protocol TrackFixJudge: Sendable {
    func isOnTrack(_ fix: LocationFix) -> Bool
}

/// F1 only: accuracy at most 50 m, at most 5 s old, not simulated.
public struct UsableFixJudge: TrackFixJudge {
    public let params: RecordingParams

    public init(params: RecordingParams = RecordingParams()) { self.params = params }

    public func isOnTrack(_ fix: LocationFix) -> Bool {
        fix.reading.accuracyM <= params.maxAccuracyM
            && fix.ageS <= params.maxFixAgeS
            && !(params.rejectMock && fix.reading.isSimulated)
    }
}

/// When a recording ends on its own (plan section 3). Pure, so it is tested alone.
public struct RecordingEndPolicy: Sendable, Equatable {
    public let params: RecordingParams

    public init(params: RecordingParams = RecordingParams()) { self.params = params }

    /// - Parameters:
    ///   - elapsedS: seconds since Start, monotonic.
    ///   - lastOnTrackS: seconds since Start of the last on-track fix, nil if none yet.
    public func endReason(elapsedS: Double, lastOnTrackS: Double?, device: DeviceSnapshot) -> EndReason? {
        if elapsedS >= params.maxRecordingS { return .maxDuration }
        if let pct = device.batteryPct, pct < params.batteryStopRidePct, device.charging != true {
            return .lowBattery
        }
        if let last = lastOnTrackS {
            if elapsedS - last >= params.endAfterNoFixOnceFixedS { return .noTrackFix }
        } else if elapsedS >= params.endAfterNoFixFromStartS {
            return .noFixFromStart
        }
        return nil
    }
}
