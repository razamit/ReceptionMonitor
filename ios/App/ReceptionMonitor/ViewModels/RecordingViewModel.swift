import Foundation
import Observation
import ReceptionModel
import ReceptionRecorder

/// State and actions of the recording screen. Logic lives in `RecordingManager`; this
/// only forwards and formats.
@MainActor
@Observable
final class RecordingViewModel {
    private(set) var status = RecorderStatus.idle
    private(set) var authorization: CoreLocationSource.Authorization
    private(set) var errorText: String?
    /// False until launch housekeeping (recovery and purge) has run, so Start cannot
    /// race it.
    private(set) var isReady = false
    /// Called when a recording starts, so uploads in flight stop.
    var onRecordingStarted: (() -> Void)?
    /// Called when a recording ends, so the upload flow can pick it up.
    var onRecordingEnded: (() -> Void)?

    private let manager: RecordingManager
    private let location: CoreLocationSource
    private let appVersion: String

    init(manager: RecordingManager, location: CoreLocationSource, appVersion: String) {
        self.manager = manager
        self.location = location
        self.appVersion = appVersion
        authorization = location.authorization
        location.onAuthorizationChange = { [weak self] in self?.authorization = $0 }
    }

    var isRecording: Bool { status.phase == .recording }
    var hasPermission: Bool { authorization == .whenInUse || authorization == .always }
    var canStart: Bool { isReady && hasPermission }
    var needsPreciseLocation: Bool { hasPermission && !location.hasPreciseLocation }

    func markReady() { isReady = true }

    /// Follows the manager's status for the life of the app.
    func observe() async {
        for await next in await manager.statusUpdates() {
            let wasRecording = status.phase == .recording
            status = next
            if !wasRecording && next.phase == .recording { onRecordingStarted?() }
            if wasRecording && next.phase != .recording { onRecordingEnded?() }
        }
    }

    func requestPermission() { location.requestWhenInUse() }

    func start() async {
        errorText = nil
        do {
            // Consent version and operator pick come from W22 and W31.
            _ = try await manager.start(RecordingStartInfo(appVersion: appVersion, consentVersion: 1))
        } catch {
            errorText = "A recording is already running."
        }
    }

    func stop() async {
        await manager.stop()
    }

    var elapsedText: String {
        let total = Int(status.elapsedS)
        return String(format: "%d:%02d:%02d", total / 3600, (total / 60) % 60, total % 60)
    }

    var fixText: String {
        guard let fix = status.lastTick?.fix else { return "No fix yet" }
        return String(format: "%.0f m, %.0f s old", fix.reading.accuracyM, fix.ageS)
    }

    var radioText: String {
        guard let tick = status.lastTick else { return "-" }
        guard let radio = tick.radio.reading else { return "Not read" }
        return "\(radio.rat.rawValue), data \(radio.dataState.rawValue), via \(radio.transport.rawValue)"
    }
}
