import Foundation

/// An on fix inside a run, placed on a line (F8a) and given its progress P.
struct RunFix: Sendable {
    let tick: Int
    let tMs: Int64
    let fix: Fix
    /// The F2 nearest track (its `d` is the lateral distance of F9).
    let nearest: LineDistance
    let pos: TrackPos
    /// Progress P and the orientation here.
    let progress: Progress
    /// An off fix lies between the previous on fix of the run and this one.
    let offBefore: Bool

    var p: Double { progress.p }
}

/// A run (F3): on fixes and the step into each one from the one before.
struct Run: Sendable {
    var fixes: [RunFix] = []
    /// `steps[k]` leads from `fixes[k - 1]` to `fixes[k]`; `steps[0]` is empty.
    var steps: [Step] = []

    var firstTick: Int { fixes[0].tick }
    var lastTick: Int { fixes[fixes.count - 1].tick }
}

/// F3 runs, F8a line choice and P.
struct RunBuilder: Sendable {
    let params: FilterParams
    let geometry: TrackGeometry

    func runs(ticks: [Tick], classes: [TickClass]) throws -> [Run] {
        let counter = ProgressCounter(params: params, geometry: geometry)
        var runs: [Run] = []
        var current: Run?
        var offsSinceOn = 0
        for (i, c) in classes.enumerated() {
            switch c {
            case .noFix:
                continue
            case .off:
                offsSinceOn += 1
            case let .on(fix, near):
                let tMs = ticks[i].tMs
                if var run = current, offsSinceOn < params.f3OffFixesToEndRun,
                   Double(tMs - run.fixes[run.fixes.count - 1].tMs) <= params.f3MaxOnGapS * 1000 {
                    let prev = run.fixes[run.fixes.count - 1]
                    let pos = place(fix, near: near, previousLine: prev.pos.line)
                    if let step = geometry.graph.step(from: prev.pos, to: pos) {
                        let progress = try counter.advance(prev.progress, over: step,
                                                           seconds: Double(tMs - prev.tMs) / 1000)
                        run.fixes.append(RunFix(tick: i, tMs: tMs, fix: fix, nearest: near, pos: pos,
                                                progress: progress, offBefore: offsSinceOn > 0))
                        run.steps.append(step)
                        current = run
                        offsSinceOn = 0
                        continue
                    }
                }
                if let run = current { runs.append(run) }
                var run = Run()
                run.fixes.append(RunFix(tick: i, tMs: tMs, fix: fix, nearest: near,
                                        pos: TrackPos(line: near.line, m: near.m), progress: .start, offBefore: false))
                run.steps.append(Step(visits: [], length: 0))
                current = run
                offsSinceOn = 0
            }
        }
        if let run = current { runs.append(run) }
        return runs
    }

    /// F8a: stay on the previous fix's line unless the nearest track is 15 m closer.
    func place(_ fix: Fix, near: LineDistance, previousLine: Int) -> TrackPos {
        guard previousLine != near.line else { return TrackPos(line: near.line, m: near.m) }
        let other = geometry.distance(lat: fix.lat, lon: fix.lon, line: previousLine)
        if other.d - near.d < params.f8LineSwitchM { return TrackPos(line: previousLine, m: other.m) }
        return TrackPos(line: near.line, m: near.m)
    }
}
