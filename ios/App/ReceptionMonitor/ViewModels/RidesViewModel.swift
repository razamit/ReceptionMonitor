import Foundation
import Observation
import ReceptionRecorder

/// The list of local recordings.
@MainActor
@Observable
final class RidesViewModel {
    private(set) var recordings: [RecordingMeta] = []
    private let store: FileRideStore

    init(store: FileRideStore) { self.store = store }

    func reload() async {
        recordings = (try? await store.list()) ?? []
    }

    func delete(_ id: RecordingID) async {
        try? await store.discard(id)
        await reload()
    }
}
