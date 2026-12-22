import Foundation
import ReceptionModel

/// One ride ready for upload: the filter's ride, its contract samples and the header
/// fields the filter decides. Built only from filter output (plan section 4): it has no
/// public initializer, and the only public way to get one is `filterAndPackage`, which
/// runs the filter. The upload chunk builder (ReceptionUpload) accepts nothing else.
public struct PackagedRide: Sendable, Equatable {
    public let ride: FilteredRide
    public let samples: [Sample]
    public let testBytesDown: Int
    public let testBytesUp: Int
    /// The geometry version the filter ran on.
    public let geomVersion: String

    /// The ride header: device and app fields from `template`, the rest from the filter.
    public func header(from template: RideHeader) -> RideHeader {
        var h = template
        h.geomVersion = geomVersion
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
    /// Internal on purpose: a `FilterResult` can be decoded from any JSON, so a public
    /// `package` would let content that never passed the filter become a `PackagedRide`.
    static func package(_ result: FilterResult, ticks: [RawTick], geomVersion: String) -> [PackagedRide] {
        guard result.status == .ok else { return [] }
        return result.rides.map { ride in
            let samples = ride.samples.map { s in
                SampleAssembler.sample(from: ticks[s.tick],
                                       placement: Placement(lat: s.lat, lon: s.lon, source: s.locSource),
                                       offsetS: s.tOffsetS)
            }
            return PackagedRide(ride: ride, samples: samples,
                                testBytesDown: samples.reduce(0) { $0 + ($1.downBytes ?? 0) },
                                testBytesUp: samples.reduce(0) { $0 + ($1.upBytes ?? 0) },
                                geomVersion: geomVersion)
        }
    }

    /// Filter then package: the whole on-phone path from stored ticks to upload content.
    /// An `error` result gives no rides (F11).
    public static func filterAndPackage(_ ticks: [RawTick], filter: PrivacyFilter) -> (FilterResult, [PackagedRide]) {
        let rec = RecordingAdapter.recording(from: ticks, geomVersion: filter.geometry.geomVersion)
        let result = filter.run(rec)
        return (result, package(result, ticks: ticks, geomVersion: filter.geometry.geomVersion))
    }
}
