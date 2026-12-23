import Foundation
import ReceptionRecorder

/// Which request of a ride a body belongs to.
public enum UploadCall: String, Codable, Sendable, Equatable {
    case chunk
    case finish
    case delete
}

/// Where the queue keeps its state and the gzip request bodies. Bodies are written once,
/// when a `PreparedRide` is queued, and read back unchanged for every attempt.
protocol UploadStore: Sendable {
    func loadState() throws -> QueueState
    func saveState(_ state: QueueState) throws
    func writeBodies(of ride: PreparedRide) throws
    func body(rideId: String, call: UploadCall, seq: Int?) throws -> Data
    /// The file of that body, for transports that upload from a file.
    func bodyFile(rideId: String, call: UploadCall, seq: Int?) -> URL?
    /// Removes the chunk and finish bodies, and the delete body too unless `keepDelete`.
    func removeBodies(rideId: String, keepDelete: Bool) throws
    /// Notes beside the bodies that the ride is to be deleted, for when the state cannot be
    /// saved. Needs no free space. A ride noted before keeps its first reason.
    func noteDelete(rideId: String, reason: String) throws
    /// The reason noted by `noteDelete`, or nil. Stays until the delete body is removed.
    func notedDelete(rideId: String) -> String?
    /// Removes body folders of rides the state does not know (an enqueue cut short).
    func removeOrphans(keeping rideIds: Set<String>) throws
}

/// The queue on disk: `state.json` (written atomically) and one folder per ride with
/// `chunk-<seq>.json.gz`, `finish.json.gz` and `delete.json.gz`. A delete that could not be
/// saved renames the last one to `delete-<reason>.json.gz`: renaming needs no free space,
/// and a body that is missing for any other reason is never taken for a delete. The folder is excluded
/// from iCloud backup and device transfer through `StorageProtection` (plan section 2:
/// ride secrets and positions do not leave through a backup).
final class FileUploadStore: UploadStore, @unchecked Sendable {
    let root: URL
    private let protection: StorageProtection
    private let fm = FileManager.default

    init(root: URL, protection: StorageProtection) throws {
        self.root = root
        self.protection = protection
        try fm.createDirectory(at: root, withIntermediateDirectories: true)
        try protection.protect(directory: root)
    }

    private var stateURL: URL { root.appendingPathComponent("state.json") }

    private func rideDir(_ rideId: String) -> URL {
        root.appendingPathComponent(rideId, isDirectory: true)
    }

    private func name(_ call: UploadCall, _ seq: Int?) -> String {
        switch call {
        case .chunk: return "chunk-\(seq ?? -1).json.gz"
        case .finish: return "finish.json.gz"
        case .delete: return "delete.json.gz"
        }
    }

    func loadState() throws -> QueueState {
        guard fm.fileExists(atPath: stateURL.path) else { return QueueState() }
        let state = try JSONDecoder().decode(QueueState.self, from: Data(contentsOf: stateURL))
        guard state.version == QueueState.currentVersion else { throw CocoaError(.fileReadCorruptFile) }
        return state
    }

    func saveState(_ state: QueueState) throws {
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.sortedKeys]
        try encoder.encode(state).write(to: stateURL, options: protection.writeOptions.union(.atomic))
        // The new state is on disk now, written with the protection class in the options and
        // in a folder kept out of backups. Failing here would call a saved change unsaved.
        try? protection.protect(file: stateURL)
    }

    func writeBodies(of ride: PreparedRide) throws {
        let dir = rideDir(ride.rideId)
        try fm.createDirectory(at: dir, withIntermediateDirectories: true)
        try protection.protect(directory: dir)
        var files: [(String, Data)] = ride.chunkBodies.enumerated().map { (name(.chunk, $0.offset), $0.element) }
        files.append((name(.finish, nil), ride.finishBody))
        files.append((name(.delete, nil), ride.deleteBody))
        for (file, json) in files {
            let url = dir.appendingPathComponent(file)
            try Gzip.compress(json).write(to: url, options: protection.writeOptions.union(.atomic))
            try protection.protect(file: url)
        }
    }

    func body(rideId: String, call: UploadCall, seq: Int?) throws -> Data {
        try Data(contentsOf: file(rideId, call, seq))
    }

    func bodyFile(rideId: String, call: UploadCall, seq: Int?) -> URL? { file(rideId, call, seq) }

    private func file(_ rideId: String, _ call: UploadCall, _ seq: Int?) -> URL {
        let noted = call == .delete ? notedDelete(rideId: rideId) : nil
        return rideDir(rideId).appendingPathComponent(noted.map(Self.notedName) ?? name(call, seq))
    }

    private static func notedName(_ reason: String) -> String { "delete-\(reason).json.gz" }

    func noteDelete(rideId: String, reason: String) throws {
        guard notedDelete(rideId: rideId) == nil else { return }
        let dir = rideDir(rideId)
        try fm.moveItem(at: dir.appendingPathComponent(name(.delete, nil)),
                        to: dir.appendingPathComponent(Self.notedName(reason)))
    }

    func notedDelete(rideId: String) -> String? {
        let files = (try? fm.contentsOfDirectory(atPath: rideDir(rideId).path)) ?? []
        return files.first { $0.hasPrefix("delete-") }.map { String($0.dropFirst(7).prefix { $0 != "." }) }
    }

    func removeBodies(rideId: String, keepDelete: Bool) throws {
        let dir = rideDir(rideId)
        guard fm.fileExists(atPath: dir.path) else { return }
        if !keepDelete {
            try fm.removeItem(at: dir)
            return
        }
        for file in try fm.contentsOfDirectory(atPath: dir.path) where !file.hasPrefix("delete") {
            try fm.removeItem(at: dir.appendingPathComponent(file))
        }
    }

    func removeOrphans(keeping rideIds: Set<String>) throws {
        for item in try fm.contentsOfDirectory(atPath: root.path) where item != "state.json" {
            var isDir: ObjCBool = false
            let url = root.appendingPathComponent(item)
            if fm.fileExists(atPath: url.path, isDirectory: &isDir), isDir.boolValue, !rideIds.contains(item) {
                try fm.removeItem(at: url)
            }
        }
    }
}
