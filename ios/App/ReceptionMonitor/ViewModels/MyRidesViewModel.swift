import Foundation
import Observation
import ReceptionUpload

/// My rides: uploaded and queued rides with their status, ID and deletion code. Formats
/// only; the queue decides.
@MainActor
@Observable
final class MyRidesViewModel {
    static let deleteFailedText = "The delete is not finished, because it could not be saved. Nothing more of this "
        + "ride will be uploaded. Free some space on the phone and the app will finish the delete. If the ride is "
        + "still listed after that, delete it again."

    /// Set when a delete could not be saved; the ride is then still listed as it was.
    var errorText: String?
    private let uploads: UploadCoordinator

    init(uploads: UploadCoordinator) { self.uploads = uploads }

    var rides: [QueuedRide] { uploads.rides.reversed() }

    func refresh() async {
        await uploads.refresh()
        uploads.kick()
    }

    func delete(_ ride: QueuedRide) async {
        do { try await uploads.delete(ride) } catch { errorText = Self.deleteFailedText }
    }

    func canDelete(_ ride: QueuedRide) -> Bool {
        ride.status != .deleted && ride.status != .deleteFailed && ride.status != .tooShort
    }

    func title(_ ride: QueuedRide) -> String {
        guard let from = ride.summary.fromStation, let to = ride.summary.toStation else { return "Recording" }
        return "\(from) to \(to)"
    }

    func statusText(_ ride: QueuedRide) -> String {
        switch ride.status {
        case .queued, .uploading:
            return ride.waitingUpdate ? "Waiting for an app update" : "Waiting to upload"
        case .uploaded:
            return ride.answer == "quarantined" ? "Uploaded, held for review" : "Uploaded"
        case .rejected:
            return ride.reason == "expired" ? "Not uploaded (too old)" : "Not accepted by the server"
        case .tooShort:
            return "Too short, nothing to upload"
        case .deleted:
            return ride.deletePending ? "Deleting from the server" : "Deleted"
        case .deleteFailed:
            return "Delete failed. Use the form on the privacy page with the ride ID and deletion code."
        }
    }

    func detailText(_ ride: QueuedRide) -> String? {
        guard let hour = ride.summary.startedHour else { return nil }
        let minutes = (ride.summary.durationS ?? 0) / 60
        return "\(hour.prefix(10)) \(hour.dropFirst(11).prefix(5)), \(minutes) min"
    }
}
