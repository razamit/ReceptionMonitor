// The rules of the v1 schemas that the Swift types cannot carry: ranges, patterns,
// lengths and conditional rules. Run it on every request body before upload; a chunk
// the server would reject with 422 is a bug on the phone.

public enum ContractValidator {
    public static func validate(_ ride: RideHeader, at path: String = "") -> [ContractViolation] {
        var v = Rules(path)
        v.equal(ride.schemaVersion, 1, "schema_version")
        v.pattern(ride.geomVersion, TextPatterns.geomVersion, "geom_version")
        v.pattern(ride.appVersion, TextPatterns.appVersion, "app_version")
        v.pattern(ride.osVersion, TextPatterns.osVersion, "os_version")
        v.range(ride.filterVersion, 1...1000, "filter_version")
        v.range(ride.consentVersion, 1...1000, "consent_version")
        v.name(ride.deviceMaker, hebrewArabic: false, "device_maker")
        v.name(ride.deviceModel, hebrewArabic: false, "device_model")
        v.pattern(ride.operatorMccmnc, TextPatterns.mccmnc, "operator_mccmnc")
        v.name(ride.operatorName, hebrewArabic: true, "operator_name")
        v.pattern(ride.simMccmnc, TextPatterns.mccmnc, "sim_mccmnc")
        v.pattern(ride.startedHour, TextPatterns.startedHour, "started_hour")
        v.range(ride.durationS, 0...18000, "duration_s")
        v.range(ride.sampleCount, 1...3600, "sample_count")
        v.range(ride.testBytesDown, 0...500_000_000, "test_bytes_down")
        v.range(ride.testBytesUp, 0...500_000_000, "test_bytes_up")
        v.range(ride.lateralP50M, 0...100, "lateral_p50_m")
        v.range(ride.lateralP90M, 0...100, "lateral_p90_m")
        if let attestation = ride.attestation {
            v.pattern(attestation.token, TextPatterns.attestationToken, "attestation/token")
        }

        switch ride.platform {
        case .ios:
            v.equal(ride.operatorSource, .user, "operator_source")
            if let kind = ride.attestation?.kind { v.equal(kind, .appAttest, "attestation/kind") }
            if ride.simMccmnc != nil || ride.roaming != nil || ride.multiSim != nil {
                v.fail("", "not", "iOS rides carry no sim_mccmnc, roaming or multi_sim")
            }
        case .android:
            if ride.roaming == nil || ride.multiSim == nil {
                v.fail("", "required", "Android rides need roaming and multi_sim")
            }
            v.equal(ride.operatorSource, .api, "operator_source")
            if let kind = ride.attestation?.kind { v.equal(kind, .playIntegrity, "attestation/kind") }
        }
        if (ride.lateralP50M == nil) != (ride.lateralP90M == nil) {
            v.fail("", "not", "lateral_p50_m and lateral_p90_m go together")
        }
        return v.found
    }

    public static func validate(_ s: Sample, at path: String = "") -> [ContractViolation] {
        var v = Rules(path)
        v.range(s.tOffsetS, 0...18000, "t_offset_s")
        v.range(s.lat, 29.4...33.4, "lat")
        v.range(s.lon, 34.2...35.95, "lon")
        v.range(s.accuracyM, 0...50, "accuracy_m")
        v.range(s.speedMps, 0...100, "speed_mps")
        v.range(s.rsrp, -156...(-31), "rsrp")
        v.range(s.rsrq, -43...20, "rsrq")
        v.range(s.rssi, -120...(-25), "rssi")
        v.range(s.sinr, -23...40, "sinr")
        v.range(s.cqi, 0...15, "cqi")
        v.range(s.timingAdvance, 0...3846, "timing_advance")
        v.range(s.nrSsRsrp, -156...(-31), "nr_ss_rsrp")
        v.range(s.nrSsRsrq, -43...20, "nr_ss_rsrq")
        v.range(s.nrSsSinr, -23...40, "nr_ss_sinr")
        v.range(s.pci, 0...1007, "pci")
        v.range(s.tac, 0...16_777_215, "tac")
        v.range(s.arfcn, 0...3_279_165, "arfcn")
        v.range(s.band, 1...1024, "band")
        v.range(s.bandwidthKhz, 0...400_000, "bandwidth_khz")
        v.range(s.neighbourCount, 0...255, "neighbour_count")
        v.range(s.cellInfoAgeMs, 0...3_600_000, "cell_info_age_ms")
        v.range(s.cellId, 0...68_719_476_735, "cell_id")
        v.range(s.latencyMs, 0...60000, "latency_ms")
        v.range(s.connectMs, 0...60000, "connect_ms")
        v.pattern(s.colo, TextPatterns.colo, "colo")
        if let group = s.asnGroup, !TextPatterns.networkGroup(group) {
            v.fail("asn_group", "enum", "not a network group of operators.json")
        }
        v.range(s.downKbps, 0...10_000_000, "down_kbps")
        v.range(s.downBytes, 0...16_000_000, "down_bytes")
        v.range(s.downMs, 0...60000, "down_ms")
        v.range(s.upKbps, 0...10_000_000, "up_kbps")
        v.range(s.upBytes, 0...16_000_000, "up_bytes")
        v.range(s.upMs, 0...60000, "up_ms")
        v.range(s.batteryPct, 0...100, "battery_pct")

        // dependentRequired
        let group = [s.rat != nil, s.inService != nil, s.dataState != nil, s.transport != nil]
        if group.contains(true) && group.contains(false) {
            v.fail("", "dependentRequired", "rat, in_service, data_state and transport go together")
        }
        // The Android-only fields are exactly the radio details.
        if s.rat == nil && !s.androidOnlyFieldsPresent.isEmpty {
            v.fail("", "dependentRequired",
                   "radio details need rat: \(s.androidOnlyFieldsPresent.joined(separator: ", "))")
        }
        let needsProbeOk = s.latencyMs != nil || s.probeErr != nil || s.connReused != nil || s.connectMs != nil
        if needsProbeOk && s.probeOk == nil {
            v.fail("", "dependentRequired", "probe fields need probe_ok")
        }
        if s.downKbps != nil && (s.downBytes == nil || s.downMs == nil) {
            v.fail("", "dependentRequired", "down_kbps needs down_bytes and down_ms")
        }
        if s.upKbps != nil && (s.upBytes == nil || s.upMs == nil) {
            v.fail("", "dependentRequired", "up_kbps needs up_bytes and up_ms")
        }
        // allOf: accuracy only and always with a gps fix.
        if s.locSource == .gps && s.accuracyM == nil {
            v.fail("", "required", "gps samples need accuracy_m")
        } else if s.locSource != .gps && s.accuracyM != nil {
            v.fail("", "not", "only gps samples carry accuracy_m")
        }
        // allOf: probe outcome.
        if s.probeOk == true {
            if s.latencyMs == nil || s.connReused == nil {
                v.fail("", "required", "a passed probe needs latency_ms and conn_reused")
            }
            if s.probeErr != nil { v.fail("", "not", "a passed probe has no probe_err") }
        } else if s.probeOk == false {
            if s.probeErr == nil { v.fail("", "required", "a failed probe needs probe_err") }
            if s.latencyMs != nil { v.fail("", "not", "a failed probe has no latency_ms") }
        }
        return v.found
    }

    public static func validate(_ chunk: ChunkRequest) -> [ContractViolation] {
        var v = Rules("")
        v.pattern(chunk.rideId, TextPatterns.rideId, "ride_id")
        v.pattern(chunk.rideSecret, TextPatterns.rideSecret, "ride_secret")
        v.range(chunk.seq, 0...7, "seq")
        if chunk.seq == 0 && chunk.ride == nil {
            v.fail("", "required", "chunk 0 carries the ride header")
        } else if chunk.seq != 0 && chunk.ride != nil {
            v.fail("", "not", "only chunk 0 carries the ride header")
        }
        if chunk.samples.isEmpty { v.fail("/samples", "minItems", "at least 1 sample") }
        if chunk.samples.count > 500 { v.fail("/samples", "maxItems", "at most 500 samples") }
        if chunk.ride?.platform == .ios {
            for (index, sample) in chunk.samples.enumerated() where !sample.androidOnlyFieldsPresent.isEmpty {
                v.fail("/samples/\(index)", "not",
                       "an iOS ride carries no Android-only field: \(sample.androidOnlyFieldsPresent.joined(separator: ", "))")
            }
        }
        var found = v.found
        if let ride = chunk.ride { found += validate(ride, at: "/ride") }
        for (index, sample) in chunk.samples.enumerated() {
            found += validate(sample, at: "/samples/\(index)")
        }
        return found
    }

    public static func validate(_ finish: FinishRequest) -> [ContractViolation] {
        var v = Rules("")
        v.pattern(finish.rideId, TextPatterns.rideId, "ride_id")
        v.pattern(finish.rideSecret, TextPatterns.rideSecret, "ride_secret")
        v.range(finish.chunkCount, 1...8, "chunk_count")
        v.range(finish.sampleCount, 1...3600, "sample_count")
        return v.found
    }

    public static func validate(_ delete: DeleteRequest) -> [ContractViolation] {
        var v = Rules("")
        v.pattern(delete.rideId, TextPatterns.rideId, "ride_id")
        v.pattern(delete.rideSecret, TextPatterns.rideSecret, "ride_secret")
        return v.found
    }
}

/// Collects violations under a base JSON Pointer.
private struct Rules {
    let base: String
    var found: [ContractViolation] = []

    init(_ base: String) { self.base = base }

    private func at(_ field: String) -> String { field.isEmpty ? base : base + "/" + field }

    mutating func fail(_ field: String, _ keyword: String, _ message: String) {
        found.append(ContractViolation(field.hasPrefix("/") ? base + field : at(field), keyword, message))
    }

    mutating func range<T: Comparable>(_ value: T?, _ bounds: ClosedRange<T>, _ field: String) {
        guard let value else { return }
        if value < bounds.lowerBound { fail(field, "minimum", "\(value) is below \(bounds.lowerBound)") }
        if value > bounds.upperBound { fail(field, "maximum", "\(value) is above \(bounds.upperBound)") }
    }

    mutating func range(_ value: Double?, _ bounds: ClosedRange<Double>, _ field: String) {
        guard let value else { return }
        if !value.isFinite { fail(field, "type", "not a finite number"); return }
        if value < bounds.lowerBound { fail(field, "minimum", "\(value) is below \(bounds.lowerBound)") }
        if value > bounds.upperBound { fail(field, "maximum", "\(value) is above \(bounds.upperBound)") }
    }

    mutating func pattern(_ value: String?, _ matches: (String) -> Bool, _ field: String) {
        guard let value else { return }
        if !matches(value) { fail(field, "pattern", "does not match the schema pattern") }
    }

    /// device_text or operator_text: the shape is `pattern`, a phone number is `not`.
    mutating func name(_ value: String?, hebrewArabic: Bool, _ field: String) {
        guard let value else { return }
        let shape = hebrewArabic ? TextPatterns.operatorTextShape(value) : TextPatterns.deviceTextShape(value)
        if !shape {
            fail(field, "pattern", "characters outside the allowed set")
        } else if TextPatterns.looksLikePhoneNumber(value) {
            fail(field, "not", "looks like a phone number")
        }
    }

    mutating func equal<T: Equatable>(_ value: T, _ expected: T, _ field: String) {
        if value != expected { fail(field, "const", "must be \(expected)") }
    }
}
