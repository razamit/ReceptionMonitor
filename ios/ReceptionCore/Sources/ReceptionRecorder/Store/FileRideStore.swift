import Foundation
import ReceptionModel

/// Recordings on disk, one folder each:
///
///     <root>/<recording id>/meta.json    written whole and atomically
///     <root>/<recording id>/ticks.jsonl  one RawTick per line, appended each tick
///
/// An actor, so appends, finishes and purges never interleave. Each append is flushed
/// to disk, so a crash loses at most the tick being written; a cut last line is skipped
/// when reading.
public actor FileRideStore: RideStore {
    private let root: URL
    private let protection: StorageProtection
    private var handles: [RecordingID: FileHandle] = [:]
    private var rootProtected = false
    private let encoder: JSONEncoder
    private let decoder: JSONDecoder

    public init(root: URL, protection: StorageProtection) {
        self.root = root
        self.protection = protection
        encoder = JSONEncoder()
        encoder.dateEncodingStrategy = .secondsSince1970
        encoder.outputFormatting = [.sortedKeys]
        decoder = JSONDecoder()
        decoder.dateDecodingStrategy = .secondsSince1970
    }

    private func folder(_ id: RecordingID) -> URL { root.appendingPathComponent(id.value, isDirectory: true) }
    private func metaURL(_ id: RecordingID) -> URL { folder(id).appendingPathComponent("meta.json") }
    private func ticksURL(_ id: RecordingID) -> URL { folder(id).appendingPathComponent("ticks.jsonl") }

    private func ensureRoot() throws {
        guard !rootProtected else { return }
        try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
        try protection.protect(directory: root)
        rootProtected = true
    }

    public func create(_ meta: RecordingMeta) throws {
        try ensureRoot()
        let dir = folder(meta.id)
        guard !FileManager.default.fileExists(atPath: dir.path) else { throw RideStoreError.alreadyExists(meta.id) }
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: false)
        try protection.protect(directory: dir)
        try writeMeta(meta)
        let ticksPath = ticksURL(meta.id).path
        guard FileManager.default.createFile(atPath: ticksPath, contents: nil,
                                             attributes: protection.fileAttributes) else {
            throw CocoaError(.fileWriteUnknown)
        }
        try protection.protect(file: ticksURL(meta.id))
        // Open the handle now, not at tick 0: an open handle marks the recording as
        // live, so launch housekeeping that runs between create and the first tick
        // does not close it as interrupted.
        _ = try openHandle(meta.id)
    }

    public func append(_ tick: RawTick, to id: RecordingID) throws {
        let handle = try openHandle(id)
        var line = try encoder.encode(tick)
        line.append(0x0A)
        try handle.write(contentsOf: line)
        try handle.synchronize()
    }

    public func finish(_ id: RecordingID, end: RecordingEnd) throws {
        closeHandle(id)
        guard var meta = try readMeta(id) else { throw RideStoreError.unknownRecording(id) }
        guard meta.state == .recording else { throw RideStoreError.notRecording(id) }
        meta.state = .recorded
        meta.endReason = end.reason
        meta.endedMono = end.endedMono
        meta.endedWall = end.endedWall
        meta.tickCount = end.tickCount
        meta.missedTicks = end.missedTicks
        try writeMeta(meta)
    }

    public func discard(_ id: RecordingID, force: Bool) throws {
        if !force, handles[id] != nil || (try? readMeta(id))?.state == .recording {
            throw RideStoreError.stillRecording(id)
        }
        closeHandle(id)
        let dir = folder(id)
        if FileManager.default.fileExists(atPath: dir.path) {
            try FileManager.default.removeItem(at: dir)
        }
    }

    public func meta(_ id: RecordingID) throws -> RecordingMeta? { try readMeta(id) }

    /// Newest first. A folder without a readable meta.json is skipped.
    public func list() throws -> [RecordingMeta] {
        guard FileManager.default.fileExists(atPath: root.path) else { return [] }
        let names = try FileManager.default.contentsOfDirectory(atPath: root.path)
        return names.compactMap { try? readMeta(RecordingID($0)) }
            .sorted { $0.startedWall > $1.startedWall }
    }

    public func ticks(_ id: RecordingID) throws -> [RawTick] {
        guard FileManager.default.fileExists(atPath: folder(id).path) else { throw RideStoreError.unknownRecording(id) }
        let data = try Data(contentsOf: ticksURL(id))
        let lines = data.split(separator: 0x0A, omittingEmptySubsequences: true)
        var ticks: [RawTick] = []
        ticks.reserveCapacity(lines.count)
        for (index, line) in lines.enumerated() {
            do {
                ticks.append(try decoder.decode(RawTick.self, from: Data(line)))
            } catch where index == lines.count - 1 {
                // A line cut by a crash in the middle of a write.
                break
            }
        }
        return ticks
    }

    public func recoverInterrupted(now: Date) throws -> [RecordingID] {
        var recovered: [RecordingID] = []
        for var meta in try list() where meta.state == .recording && handles[meta.id] == nil {
            let stored = (try? ticks(meta.id)) ?? []
            meta.state = .recorded
            meta.endReason = .interrupted
            meta.tickCount = stored.count
            if let last = stored.last {
                meta.endedMono = last.monoS
                meta.endedWall = last.wallTime
                meta.missedTicks = max(0, last.index + 1 - stored.count)
            } else {
                meta.endedWall = now
            }
            try writeMeta(meta)
            recovered.append(meta.id)
        }
        return recovered
    }

    /// Also removes folders whose meta.json is missing or unreadable (damaged, or a
    /// future format) once nothing in them changed for `days` days, so raw locations
    /// never outlive the 7 day promise. A folder that fails to delete is skipped.
    public func purge(olderThanDays days: Int, now: Date) throws -> [RecordingID] {
        let cutoff = now.addingTimeInterval(-Double(days) * 86_400)
        guard FileManager.default.fileExists(atPath: root.path) else { return [] }
        var removed: [RecordingID] = []
        for name in try FileManager.default.contentsOfDirectory(atPath: root.path).sorted() {
            let id = RecordingID(name)
            guard handles[id] == nil, isDirectory(folder(id)) else { continue }
            let expired: Bool
            switch Result(catching: { try readMeta(id) }) {
            case .success(let meta?):
                expired = meta.state != .recording && (meta.endedWall ?? meta.startedWall) < cutoff
            case .success(nil), .failure:
                expired = newestModification(in: folder(id)).map { $0 < cutoff } ?? false
            }
            guard expired else { continue }
            do {
                try discard(id, force: true)
                removed.append(id)
            } catch {
                continue
            }
        }
        return removed
    }

    // MARK: Files

    private func openHandle(_ id: RecordingID) throws -> FileHandle {
        if let handle = handles[id] { return handle }
        guard let meta = try readMeta(id) else { throw RideStoreError.unknownRecording(id) }
        guard meta.state == .recording else { throw RideStoreError.notRecording(id) }
        let handle = try FileHandle(forWritingTo: ticksURL(id))
        try handle.seekToEnd()
        handles[id] = handle
        return handle
    }

    private func closeHandle(_ id: RecordingID) {
        if let handle = handles.removeValue(forKey: id) {
            try? handle.close()
        }
    }

    private func readMeta(_ id: RecordingID) throws -> RecordingMeta? {
        let url = metaURL(id)
        guard FileManager.default.fileExists(atPath: url.path) else { return nil }
        return try decoder.decode(RecordingMeta.self, from: Data(contentsOf: url))
    }

    private func writeMeta(_ meta: RecordingMeta) throws {
        let url = metaURL(meta.id)
        try encoder.encode(meta).write(to: url, options: protection.writeOptions.union(.atomic))
        try protection.protect(file: url)
    }

    private func isDirectory(_ url: URL) -> Bool {
        var isDir: ObjCBool = false
        return FileManager.default.fileExists(atPath: url.path, isDirectory: &isDir) && isDir.boolValue
    }

    /// The newest modification date of the folder and the files directly in it.
    private func newestModification(in dir: URL) -> Date? {
        let fm = FileManager.default
        let names = (try? fm.contentsOfDirectory(atPath: dir.path)) ?? []
        let paths = [dir.path] + names.map { dir.appendingPathComponent($0).path }
        return paths.compactMap { (try? fm.attributesOfItem(atPath: $0))?[.modificationDate] as? Date }.max()
    }
}
