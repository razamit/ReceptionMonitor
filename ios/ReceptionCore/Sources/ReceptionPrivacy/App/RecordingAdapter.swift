import Foundation
import ReceptionModel

/// Turns the recorder's stored ticks into the filter's input. The tick index of the
/// filter is the position in the list, not `RawTick.index` (a grid slot that can skip).
public enum RecordingAdapter {
    public static func recording(from ticks: [RawTick], geomVersion: String,
                                 filterVersion: Int = PrivacyFilter.builtFilterVersion) -> FilterRecording {
        let tMs = ticks.map { ($0.monoS * 1000).rounded() }
        // Wall time of monotonic 0, from the first tick. Only started_hour uses it.
        let wall = ticks.first.map { $0.wallTime.timeIntervalSince1970 * 1000 - tMs[0] }
        let out = zip(ticks, tMs).map { tick, t -> FilterTick in
            guard let fix = tick.fix else { return FilterTick(tMs: t) }
            let r = fix.reading
            return FilterTick(tMs: t, fix: FilterFix(lat: r.lat, lon: r.lon, accM: r.accuracyM,
                                                     fixTMs: t - (fix.ageS * 1000).rounded(),
                                                     speedMps: r.speedMps, mock: r.isSimulated))
        }
        return FilterRecording(filterVersion: filterVersion, geomVersion: geomVersion,
                               wallMsAtT0: wall ?? 0, ticks: out)
    }
}
