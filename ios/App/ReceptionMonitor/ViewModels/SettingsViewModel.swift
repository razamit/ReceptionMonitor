import Foundation
import Observation

/// The settings screen: the "Upload rides" switch, or why it cannot be used.
@MainActor
@Observable
final class SettingsViewModel {
    private(set) var errorText: String?
    private let uploads: UploadCoordinator

    init(uploads: UploadCoordinator) { self.uploads = uploads }

    var isOn: Bool { uploads.isOn }
    /// Switching off is always possible; switching on needs consent.
    var canSwitch: Bool { uploads.isAvailable && (uploads.hasConsent || uploads.isOn) }

    var noteText: String {
        if !uploads.isAvailable { return "Upload is not available in this version. Rides stay on your phone." }
        if !uploads.hasConsent { return "Uploading needs your consent first. Rides stay on your phone." }
        return "Rides you record from now on are sent after they end. Only the part on the track between "
            + "stations is sent, never where you got on or off. Switching off stops new uploads; deletes are still sent."
    }

    func refresh() async { await uploads.refresh() }

    func setUpload(_ on: Bool) async {
        errorText = nil
        do { try await uploads.setEnabled(on) } catch {
            errorText = on ? "Upload could not be switched on."
                : "Upload is off for now, but this could not be saved. Free some space on the phone and try again."
        }
    }
}
