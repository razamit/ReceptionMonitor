// Turns a raw tick plus the position the privacy filter gave it into a contract
// `Sample`. Only the filter (W19) calls this: it decides which ticks are kept, where
// they lie on the track and their offsets. Values outside the schema bounds are left
// out rather than sent, because one bad value makes the server reject the whole chunk.

/// Where the filter placed a kept tick (F8): a point on the track centerline.
public struct Placement: Sendable, Equatable {
    public var lat: Double
    public var lon: Double
    public var source: LocSource

    public init(lat: Double, lon: Double, source: LocSource) {
        self.lat = lat
        self.lon = lon
        self.source = source
    }
}

public enum SampleAssembler {
    public static func sample(from tick: RawTick, placement: Placement, offsetS: Int) -> Sample {
        var s = Sample(
            tOffsetS: offsetS,
            lat: placement.lat,
            lon: placement.lon,
            locSource: placement.source,
            rat: tick.radio.rat,
            inService: tick.radio.inService,
            dataState: tick.radio.dataState,
            transport: tick.radio.transport
        )
        if placement.source == .gps, let fix = tick.fix {
            // F1 keeps fixes up to 50 m, so a gps placement always has an accuracy in range.
            s.accuracyM = within(fix.reading.accuracyM, 0...50) ?? 50
            s.speedMps = within(fix.reading.speedMps, 0...100)
        }
        apply(tick.probe, to: &s)
        apply(tick.throughput, to: &s)
        s.batteryPct = tick.device.batteryPct.map { min(100, max(0, $0)) }
        s.charging = tick.device.charging
        s.screenOn = tick.device.screenOn
        return s
    }

    static func apply(_ probe: ProbeRecord?, to s: inout Sample) {
        guard let probe else { return }
        switch probe.outcome {
        case .passed(let latencyMs, let connReused):
            s.probeOk = true
            s.latencyMs = min(60000, max(0, latencyMs))
            s.connReused = connReused
        case .failed(let error):
            s.probeOk = false
            s.probeErr = error
        }
        s.connectMs = within(probe.connectMs, 0...60000)
        s.colo = probe.colo.flatMap { TextPatterns.colo($0) ? $0 : nil }
        s.asnGroup = probe.asnGroup.flatMap { TextPatterns.networkGroup($0) ? $0 : nil }
    }

    static func apply(_ test: ThroughputRecord?, to s: inout Sample) {
        guard let test else { return }
        if let down = test.down, let bytes = within(down.bytes, 0...16_000_000), let ms = within(down.ms, 0...60000) {
            s.downBytes = bytes
            s.downMs = ms
            s.downKbps = within(down.kbps, 0...10_000_000)
        }
        if let up = test.up, let bytes = within(up.bytes, 0...16_000_000), let ms = within(up.ms, 0...60000) {
            s.upBytes = bytes
            s.upMs = ms
            s.upKbps = within(up.kbps, 0...10_000_000)
        }
        s.testErr = test.error
    }

    private static func within<T: Comparable>(_ value: T?, _ bounds: ClosedRange<T>) -> T? {
        guard let value, bounds.contains(value) else { return nil }
        return value
    }

    private static func within(_ value: Double?, _ bounds: ClosedRange<Double>) -> Double? {
        guard let value, value.isFinite, bounds.contains(value) else { return nil }
        return value
    }
}
