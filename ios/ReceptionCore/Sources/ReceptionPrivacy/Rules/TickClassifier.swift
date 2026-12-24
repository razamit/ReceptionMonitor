import Foundation

/// The class of every tick after F1 and F2 (SPEC.md: exactly one of on, off or no fix).
enum TickClass: Sendable, Equatable {
    case noFix
    case off
    /// A usable fix within the corridor, with its nearest track (F2 distance `d`).
    case on(Fix, nearest: LineDistance)

    var isFix: Bool { self != .noFix }

    var isOn: Bool {
        if case .on = self { return true }
        return false
    }
}

/// The checked ticks with, per tick, the F2 class and whether F1 accepts its fix.
struct ClassifiedTicks: Sendable {
    let ticks: [Tick]
    let classes: [TickClass]
    let usable: [Bool]
}

/// F11 input checks, F1 usable fix and F2 corridor.
struct TickClassifier: Sendable {
    let params: FilterParams
    let geometry: TrackGeometry

    /// F11: the checks on the recording itself, in a fixed order.
    static func check(_ rec: FilterRecording, geometry: TrackGeometry, params: FilterParams,
                      builtFilterVersion: Int) -> Result<CheckedRecording, FilterError> {
        guard rec.geomVersion == geometry.geomVersion else { return .failure(.geomVersion) }
        guard rec.filterVersion == params.filterVersion, builtFilterVersion == params.filterVersion
        else { return .failure(.filterVersion) }
        guard let wall = rec.wallMsAtT0, wall.isFinite else { return .failure(.badRecording) }
        var times: [Int64] = []
        times.reserveCapacity(rec.ticks.count)
        for t in rec.ticks {
            guard let ms = t.tMs, ms.isFinite, ms == ms.rounded(), abs(ms) < 9e15 else { return .failure(.badTick) }
            times.append(Int64(ms))
        }
        for i in times.indices.dropFirst() where times[i] <= times[i - 1] { return .failure(.tickOrder) }
        var ticks: [Tick] = []
        ticks.reserveCapacity(rec.ticks.count)
        for (i, t) in rec.ticks.enumerated() {
            guard let raw = t.fix else {
                ticks.append(Tick(tMs: times[i], fix: nil))
                continue
            }
            guard let lat = raw.lat, let lon = raw.lon, let acc = raw.accM, let fixT = raw.fixTMs, let mock = raw.mock,
                  lat.isFinite, lon.isFinite, acc.isFinite, fixT.isFinite,
                  raw.speedMps.map(\.isFinite) ?? true
            else { return .failure(.badFix) }
            let speed = raw.speedMps.flatMap { $0 >= 0 ? $0 : nil }
            ticks.append(Tick(tMs: times[i], fix: Fix(lat: lat, lon: lon, accM: acc, fixTMs: fixT, speed: speed, mock: mock)))
        }
        if let first = times.first, let last = times.last, Double(last - first) > params.maxRecordingS * 1000 {
            return .failure(.tooLongRecording)
        }
        return .success(CheckedRecording(wallMsAtT0: wall, ticks: ticks))
    }

    /// F1 then F2 for every tick, in order (F1's duplicate check needs the order).
    func classify(_ ticks: [Tick]) -> [TickClass] {
        classifyAll(ticks).classes
    }

    /// F1 then F2, with whether F1 accepts each tick's fix (F7's stretch stops at any
    /// usable fix, whatever its F2 class, and F5's track stop looks at every usable fix).
    func classifyAll(_ ticks: [Tick]) -> ClassifiedTicks {
        var lastUsedFixT: Double?
        var classes: [TickClass] = []
        var ok: [Bool] = []
        classes.reserveCapacity(ticks.count)
        ok.reserveCapacity(ticks.count)
        for tick in ticks {
            guard let fix = tick.fix, usable(fix, tick: tick, lastUsedFixT: lastUsedFixT) else {
                classes.append(.noFix)
                ok.append(false)
                continue
            }
            lastUsedFixT = fix.fixTMs
            classes.append(corridor(fix))
            ok.append(true)
        }
        return ClassifiedTicks(ticks: ticks, classes: classes, usable: ok)
    }

    /// F1: accuracy, age, mock, and a fix time after the last usable fix.
    func usable(_ fix: Fix, tick: Tick, lastUsedFixT: Double?) -> Bool {
        guard fix.accM <= params.f1MaxAccuracyM else { return false }
        let age = Double(tick.tMs) - fix.fixTMs
        guard age >= 0, age <= params.f1MaxFixAgeS * 1000 else { return false }
        if params.f1RejectMock && fix.mock { return false }
        if let last = lastUsedFixT, fix.fixTMs <= last { return false }
        return true
    }

    /// F2 for a usable fix. The far test comes first: a fix more than 100 m plus its
    /// accuracy from every centerline is off even when its nearest track point lies deep
    /// in a tunnel (W04 fix round). Only a fix closer than that can be "no fix" above a
    /// tunnel.
    func corridor(_ fix: Fix) -> TickClass {
        let near = geometry.nearest(lat: fix.lat, lon: fix.lon)
        if near.d > params.f2CorridorM + fix.accM { return .off }
        if geometry.isDeepInTunnel(TrackPos(line: near.line, m: near.m), portalM: params.f2TunnelPortalM) {
            return .noFix
        }
        if near.d <= params.f2CorridorM { return .on(fix, nearest: near) }
        return .noFix
    }
}
