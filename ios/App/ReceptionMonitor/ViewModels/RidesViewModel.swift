import Foundation
import Observation
import ReceptionRecorder

/// The list of local recordings.
@MainActor
@Observable
final class RidesViewModel {
    private(set) var recordings: [RecordingMeta] = []
    static let deleteFailedText = "The recording is still on this phone. Free some space and delete it again. Rides "
        + "from it that were waiting will not be uploaded."
    static let stillRecordingText = "This recording is still running. End it first, then delete it."

    /// Set when a delete failed; the recording is then still there.
    var errorText: String?
    private let store: FileRideStore
    private let uploads: UploadCoordinator

    init(store: FileRideStore, uploads: UploadCoordinator) {
        self.store = store
        self.uploads = uploads
    }

    func reload() async {
        recordings = (try? await store.list()) ?? []
    }

    /// The rides made from the recording go too, on the server as well.
    func delete(_ id: RecordingID) async {
        do { try await uploads.deleteRecording(id) } catch RideStoreError.stillRecording {
            errorText = Self.stillRecordingText
        } catch { errorText = Self.deleteFailedText }
        await reload()
    }
}
