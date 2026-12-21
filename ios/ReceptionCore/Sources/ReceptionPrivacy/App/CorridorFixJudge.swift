import Foundation
import ReceptionModel
import ReceptionRecorder

/// The recorder's end rules count a fix as "on track" only when the filter would: F1
/// (accuracy, age, not simulated) and F2 class "on" (within the corridor, not deep in a
/// tunnel). Ticket 0006 item 5: with F1 alone, a rider who walks home with the app still
/// recording kept the recording alive.
public struct CorridorFixJudge: TrackFixJudge {
    private let classifier: TickClassifier

    public init(geometry: TrackGeometry, params: FilterParams) {
        classifier = TickClassifier(params: params, geometry: geometry)
    }

    /// The shipped geometry and the given params; nil when the bundle cannot be read.
    public static func bundled(params: FilterParams) -> CorridorFixJudge? {
        guard let bundle = try? PhoneBundle.bundled(), let geometry = try? TrackGeometry(bundle: bundle) else { return nil }
        return CorridorFixJudge(geometry: geometry, params: params)
    }

    public func isOnTrack(_ fix: LocationFix) -> Bool {
        let r = fix.reading
        guard r.lat.isFinite, r.lon.isFinite, r.accuracyM.isFinite, fix.ageS.isFinite else { return false }
        let ageMs = (fix.ageS * 1000).rounded()
        let candidate = Fix(lat: r.lat, lon: r.lon, accM: r.accuracyM, fixTMs: -ageMs,
                            speed: r.speedMps.flatMap { $0 >= 0 ? $0 : nil }, mock: r.isSimulated)
        guard classifier.usable(candidate, tick: Tick(tMs: 0, fix: candidate), lastUsedFixT: nil) else { return false }
        if case .on = classifier.corridor(candidate) { return true }
        return false
    }
}
