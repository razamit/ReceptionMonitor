import Foundation

/// The `filter` object of `schema/params.json` plus `recording.max_recording_s`
/// (SPEC.md: every threshold comes from there). The defaults are `params_version` 1; a
/// test checks them against the file, and the app loads the bundled copy.
public struct FilterParams: Sendable, Equatable {
    public var filterVersion = 1
    public var f1MaxAccuracyM: Double = 50
    public var f1MaxFixAgeS: Double = 5
    public var f1RejectMock = true
    public var f2CorridorM: Double = 100
    public var f2TunnelPortalM: Double = 150
    public var f3OffFixesToEndRun = 2
    public var f3MaxOnGapS: Double = 1200
    public var f4MinFixes = 3
    public var f4MaxFixGapS: Double = 15
    public var f4MinSpeedMps: Double = 8
    public var f4MinAdvanceM: Double = 60
    public var f5StationStopSplitS: Double = 180
    public var f5MinProgressM: Double = 2000
    public var f5MinPeakSpeedMps: Double = 15
    public var f5TrackStopMaxS: Double = 480
    public var f5TrackStopDM: Double = 20
    public var f5TrackStopMaxDM: Double = 40
    public var f6MaxOvershootM: Double = 300
    /// Groups of station ids that are one place (F6, "Same place"). Not a number, unlike
    /// the other values.
    public var f6SamePlace = [["hamifratz-central", "hamifratz-central-emek"]]
    public var f7MaxTrackM: Double = 20000
    public var f7MaxOpenM: Double = 3000
    public var f7MeanSpeedFixes = 12
    public var f7BrakeMps2: Double = 0.5
    public var f7MaxExtensionS: Double = 1200
    public var f7MaxFitSpeedMps: Double = 50
    public var f8LineSwitchM: Double = 15
    public var f9CoordDecimals = 5
    public var f9LateralDecimals = 1
    public var f10MinTicks = 60
    public var f10MinLengthM: Double = 5000
    public var f10MaxTicks = 3600
    public var maxRecordingS: Double = 18000

    public init() {}

    /// Reads a params.json document. Missing keys fail, so a renamed key cannot fall back
    /// to a default silently.
    public init(paramsJSON data: Data) throws {
        let file = try JSONDecoder().decode(File.self, from: data)
        let f = file.filter
        filterVersion = f.filter_version
        f1MaxAccuracyM = f.f1_max_accuracy_m
        f1MaxFixAgeS = f.f1_max_fix_age_s
        f1RejectMock = f.f1_reject_mock
        f2CorridorM = f.f2_corridor_m
        f2TunnelPortalM = f.f2_tunnel_portal_m
        f3OffFixesToEndRun = f.f3_off_fixes_to_end_run
        f3MaxOnGapS = f.f3_max_on_gap_s
        f4MinFixes = f.f4_min_fixes
        f4MaxFixGapS = f.f4_max_fix_gap_s
        f4MinSpeedMps = f.f4_min_speed_mps
        f4MinAdvanceM = f.f4_min_advance_m
        f5StationStopSplitS = f.f5_station_stop_split_s
        f5MinProgressM = f.f5_min_progress_m
        f5MinPeakSpeedMps = f.f5_min_peak_speed_mps
        f5TrackStopMaxS = f.f5_track_stop_max_s
        f5TrackStopDM = f.f5_track_stop_d_m
        f5TrackStopMaxDM = f.f5_track_stop_max_d_m
        f6MaxOvershootM = f.f6_max_overshoot_m
        f6SamePlace = f.f6_same_place
        f7MaxTrackM = f.f7_max_track_m
        f7MaxOpenM = f.f7_max_open_m
        f7MeanSpeedFixes = f.f7_mean_speed_fixes
        f7BrakeMps2 = f.f7_brake_mps2
        f7MaxExtensionS = f.f7_max_extension_s
        f7MaxFitSpeedMps = f.f7_max_fit_speed_mps
        f8LineSwitchM = f.f8_line_switch_m
        f9CoordDecimals = f.f9_coord_decimals
        f9LateralDecimals = f.f9_lateral_decimals
        f10MinTicks = f.f10_min_ticks
        f10MinLengthM = f.f10_min_length_m
        f10MaxTicks = f.f10_max_ticks
        maxRecordingS = file.recording.max_recording_s
    }

    private struct File: Decodable {
        struct Filter: Decodable {
            let filter_version: Int
            let f1_max_accuracy_m: Double
            let f1_max_fix_age_s: Double
            let f1_reject_mock: Bool
            let f2_corridor_m: Double
            let f2_tunnel_portal_m: Double
            let f3_off_fixes_to_end_run: Int
            let f3_max_on_gap_s: Double
            let f4_min_fixes: Int
            let f4_max_fix_gap_s: Double
            let f4_min_speed_mps: Double
            let f4_min_advance_m: Double
            let f5_station_stop_split_s: Double
            let f5_min_progress_m: Double
            let f5_min_peak_speed_mps: Double
            let f5_track_stop_max_s: Double
            let f5_track_stop_d_m: Double
            let f5_track_stop_max_d_m: Double
            let f6_max_overshoot_m: Double
            let f6_same_place: [[String]]
            let f7_max_track_m: Double
            let f7_max_open_m: Double
            let f7_mean_speed_fixes: Int
            let f7_brake_mps2: Double
            let f7_max_extension_s: Double
            let f7_max_fit_speed_mps: Double
            let f8_line_switch_m: Double
            let f9_coord_decimals: Int
            let f9_lateral_decimals: Int
            let f10_min_ticks: Int
            let f10_min_length_m: Double
            let f10_max_ticks: Int
        }

        struct Recording: Decodable {
            let max_recording_s: Double
        }

        let filter: Filter
        let recording: Recording
    }
}
