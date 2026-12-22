import Foundation
import ReceptionRecorder

/// What the app allows now (Android: `UploadGate`). Asked when a run starts and before
/// every chunk and finish. Owed delete calls do not ask: a delete is the rider's right and
/// carries no ride data.
public struct UploadGate: Sendable, Equatable {
    /// The rider's "Upload rides" switch. Off by default.
    public var uploadsOn: Bool
    /// The rider's consent holds.
    public var consent: Bool
    /// A recording is running: uploads would share the link with its measurements.
    public var recording: Bool

    public init(uploadsOn: Bool, consent: Bool, recording: Bool) {
        self.uploadsOn = uploadsOn
        self.consent = consent
        self.recording = recording
    }

    public var uploadsAllowed: Bool { uploadsOn && consent && !recording }
}

struct UploadSettingsState: Codable, Sendable, Equatable {
    /// When the switch went on; nil when it is off.
    var enabledSince: Date?
    /// The app version of the last upload run.
    var lastAppVersion: String?
    /// Consent was withdrawn and the unsent rides are not dropped yet.
    var withdrawalPending = false
}

protocol UploadSettingsStore: Sendable {
    /// What is stored, or the defaults (switch off) when there is nothing readable.
    func load() -> UploadSettingsState
    func save(_ state: UploadSettingsState) throws
    /// Removes what is stored, which needs no free space.
    func clear() throws
}

/// The rider's upload switch, off by default. Only recordings that started after it went
/// on are sent, so switching it on never sends rides from before the rider chose to share.
public final class UploadSettings: @unchecked Sendable {
    private let store: UploadSettingsStore
    private let wallNow: @Sendable () -> Date
    private let lock = NSLock()
    private var state: UploadSettingsState

    init(store: UploadSettingsStore, wallNow: @escaping @Sendable () -> Date = { Date() }) {
        self.store = store
        self.wallNow = wallNow
        state = store.load()
    }

    /// Recordings that started at or after this time may be sent; nil when off.
    var enabledSince: Date? { lock.withLock { state.enabledSince } }
    var isOn: Bool { enabledSince != nil }
    var withdrawalPending: Bool { lock.withLock { state.withdrawalPending } }

    /// Stays off when it cannot be saved. Already on keeps the first time.
    func switchOn() throws {
        try lock.withLock {
            guard state.enabledSince == nil else { return }
            var next = state
            next.enabledSince = wallNow()
            try store.save(next)
            state = next
        }
    }

    /// Off at once, whatever the disk does. Throws when even removing the file failed: the
    /// switch would then be on again after a restart, so the rider must be told.
    func switchOff(withdrawing: Bool = false) throws {
        try lock.withLock {
            state.enabledSince = nil
            if withdrawing { state.withdrawalPending = true }
            do { try store.save(state) } catch { try store.clear() }
        }
    }

    func withdrawalDone() throws {
        try lock.withLock {
            var next = state
            next.withdrawalPending = false
            try store.save(next)
            state = next
        }
    }

    /// Runs `action` when `version` is not the version of the last run. The version is
    /// kept only once the action succeeded.
    func onNewVersion(_ version: String, _ action: @Sendable () async throws -> Void) async throws {
        guard lock.withLock({ state.lastAppVersion }) != version else { return }
        try await action()
        try lock.withLock {
            var next = state
            next.lastAppVersion = version
            try store.save(next)
            state = next
        }
    }
}

/// `settings.json` in the upload folder, which is kept out of backups: a phone restored
/// from a backup starts with the switch off.
struct FileUploadSettingsStore: UploadSettingsStore {
    let url: URL
    let protection: StorageProtection

    func load() -> UploadSettingsState {
        (try? JSONDecoder().decode(UploadSettingsState.self, from: Data(contentsOf: url))) ?? UploadSettingsState()
    }

    func save(_ state: UploadSettingsState) throws {
        try JSONEncoder().encode(state).write(to: url, options: protection.writeOptions.union(.atomic))
        try? protection.protect(file: url)  // the write options already set the class
    }

    func clear() throws {
        if FileManager.default.fileExists(atPath: url.path) { try FileManager.default.removeItem(at: url) }
    }
}
