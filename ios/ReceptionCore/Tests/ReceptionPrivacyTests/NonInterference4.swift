import Foundation
@testable import ReceptionPrivacy

/// NI-4 (SPEC.md section 5, W04 second fix round): each ride comes out the same from
/// the recording cut to its span (the leg's range widened over F5 splits, back to F8a's
/// line memory start, and to the F7 stretches), with every `tick` lowered by the span's
/// first index, as one of the cut's rides (the cut may hold a neighbouring ride too).
/// The span comes from this filter's own run, not from the model.
extension Properties {
    /// Returns the failures, and how many rides were checked.
    static func ni4(_ rec: FilterRecording, _ filter: PrivacyFilter) -> (failures: [String], rides: Int) {
        var spans: [ClosedRange<Int>] = []
        let result = filter.run(rec, spans: &spans)
        guard result.status == .ok else { return ([], 0) }
        guard spans.count == result.rides.count else { return (["spans \(spans.count) rides \(result.rides.count)"], 0) }
        var bad: [String] = []
        for (ride, span) in zip(result.rides, spans) {
            guard span.lowerBound >= 0, span.upperBound < rec.ticks.count else {
                bad.append("NI-4 span \(span) outside the recording")
                continue
            }
            var part = rec
            part.ticks = Array(rec.ticks[span])
            let got = filter.run(part)
            let want = lowered(ride, by: span.lowerBound)
            if !got.rides.contains(want) {
                bad.append("NI-4 ride \(ride.fromStation)-\(ride.toStation) span \(span.lowerBound)-\(span.upperBound): got \(got.rides.count) rides")
            }
        }
        return (bad, result.rides.count)
    }

    private static func lowered(_ ride: FilteredRide, by lo: Int) -> FilteredRide {
        let samples = ride.samples.map { s in
            FilteredSample(tick: s.tick - lo, tOffsetS: s.tOffsetS, lat: s.lat, lon: s.lon, locSource: s.locSource,
                           line: s.line, m: s.m, accuracyM: s.accuracyM, speedMps: s.speedMps)
        }
        return FilteredRide(fromStation: ride.fromStation, toStation: ride.toStation, startedHour: ride.startedHour,
                            durationS: ride.durationS, sampleCount: ride.sampleCount, lateralP50M: ride.lateralP50M,
                            lateralP90M: ride.lateralP90M, samples: samples)
    }
}
