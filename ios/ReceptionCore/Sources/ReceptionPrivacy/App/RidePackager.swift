import Foundation
import ReceptionModel

/// One ride ready for upload: the filter's ride, its contract samples and the header
/// fields the filter decides. Built only from filter output (plan section 4).
public struct PackagedRide: Sendable, Equatable {
    public let ride: FilteredRide
    public let samples: [Sample]
    public let testBytesDown: Int
    public let testBytesUp: Int

    /// The ride header: device and app fields from `template`, the rest from the filter.
    public func header(from template: RideHeader) -> RideHeader {
        var h = template
        h.startedHour = ride.startedHour
        h.durationS = ride.durationS
        h.sampleCount = ride.sampleCount
        h.testBytesDown = testBytesDown
        h.testBytesUp = testBytesUp
        h.lateralP50M = ride.lateralP50M
        h.lateralP90M = ride.lateralP90M
        return h
    }
}

/// Joins filter output with the stored ticks: each kept sample takes its radio, test and
/// device values from its tick and its position, source and offset from the filter.
/// Nothing else of the recording reaches the samples.
public enum RidePackager {
    public static func package(_ result: FilterResult, ticks: [RawTick]) -> [PackagedRide] {
        guard result.status == .ok else { return [] }
        return result.rides.map { ride in
            let samples = ride.samples.map { s in
                SampleAssembler.sample(from: ticks[s.tick],
                                       placement: Placement(lat: s.lat, lon: s.lon, source: s.locSource),
                                       offsetS: s.tOffsetS)
            }
            return PackagedRide(ride: ride, samples: samples,
                                testBytesDown: samples.reduce(0) { $0 + ($1.downBytes ?? 0) },
                                testBytesUp: samples.reduce(0) { $0 + ($1.upBytes ?? 0) })
        }
    }

    /// Filter then package: the whole on-phone path from stored ticks to upload content.
    /// An `error` result gives no rides (F11).
    public static func filterAndPackage(_ ticks: [RawTick], filter: PrivacyFilter) -> (FilterResult, [PackagedRide]) {
        let rec = RecordingAdapter.recording(from: ticks, geomVersion: filter.geometry.geomVersion)
        let result = filter.run(rec)
        return (result, package(result, ticks: ticks))
    }
}
