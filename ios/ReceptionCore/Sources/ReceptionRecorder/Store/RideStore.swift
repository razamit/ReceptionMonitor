import Foundation
import ReceptionModel

/// Local ID of one recording. It never leaves the phone: the filter gives each kept leg
/// its own random `ride_id` (F9).
public struct RecordingID: Hashable, Codable, Sendable, CustomStringConvertible {
    public let value: String

    public init(_ value: String) { self.value = value }

    public static func make() -> RecordingID { RecordingID(UUID().uuidString.lowercased()) }

    public var description: String { value }
}

/// Why a recording ended (plan section 3).
public enum EndReason: String, Codable, Sendable, Equatable {
    /// The rider pressed Stop.
    case user
    /// 15 min without an on-track fix after having had one.
    case noTrackFix = "no_track_fix"
    /// 30 min from Start without any on-track fix.
    case noFixFromStart = "no_fix_from_start"
    /// 5 hours.
    case maxDuration = "max_duration"
    /// Battery under 10 percent and not charging.
    case lowBattery = "low_battery"
    /// The app was ended during the recording; found at the next launch.
    case interrupted
    /// The store could not write a tick.
    case storageError = "storage_error"
}

public enum RecordingState: String, Codable, Sendable, Equatable {
    case recording
    /// Ended. The filter (W19) moves it on to `filtered`, upload (W21) further.
    case recorded
}

/// What a recording knows about itself, written when it starts and when it ends.
public struct RecordingMeta: Codable, Sendable, Equatable {
    public static let currentFormat = 1

    public var format: Int
    public var id: RecordingID
    public var state: RecordingState
    public var tickIntervalS: Double
    public var startedMono: Double
    public var startedWall: Date
    public var endedMono: Double?
    public var endedWall: Date?
    public var endReason: EndReason?
    public var tickCount: Int
    /// Ticks the grid expected but the app did not record (it was not running).
    public var missedTicks: Int
    public var device: DeviceInfo
    public var appVersion: String
    public var budgetProfile: BudgetProfile
    public var consentVersion: Int
    /// The network that operators.json maps the rider's pick to; nil until picked.
    public var operatorMccmnc: String?

    public init(id: RecordingID, startedMono: Double, startedWall: Date, tickIntervalS: Double,
                device: DeviceInfo, start: RecordingStartInfo) {
        format = Self.currentFormat
        self.id = id
        state = .recording
        self.tickIntervalS = tickIntervalS
        self.startedMono = startedMono
        self.startedWall = startedWall
        tickCount = 0
        missedTicks = 0
        self.device = device
        appVersion = start.appVersion
        budgetProfile = start.budgetProfile
        consentVersion = start.consentVersion
        operatorMccmnc = start.operatorMccmnc
    }
}

/// What the app passes when the rider presses Start.
public struct RecordingStartInfo: Codable, Sendable, Equatable {
    public var appVersion: String
    public var budgetProfile: BudgetProfile
    public var consentVersion: Int
    public var operatorMccmnc: String?

    public init(appVersion: String, budgetProfile: BudgetProfile = .light, consentVersion: Int, operatorMccmnc: String? = nil) {
        self.appVersion = appVersion
        self.budgetProfile = budgetProfile
        self.consentVersion = consentVersion
        self.operatorMccmnc = operatorMccmnc
    }
}

public struct RecordingEnd: Sendable, Equatable {
    public var reason: EndReason
    public var endedMono: Double
    public var endedWall: Date
    public var tickCount: Int
    public var missedTicks: Int

    public init(reason: EndReason, endedMono: Double, endedWall: Date, tickCount: Int, missedTicks: Int) {
        self.reason = reason
        self.endedMono = endedMono
        self.endedWall = endedWall
        self.tickCount = tickCount
        self.missedTicks = missedTicks
    }
}

/// Local storage of raw recordings. Raw ticks never leave the phone and are excluded
/// from backups (plan section 2).
public protocol RideStore: Sendable {
    func create(_ meta: RecordingMeta) async throws
    func append(_ tick: RawTick, to id: RecordingID) async throws
    func finish(_ id: RecordingID, end: RecordingEnd) async throws
    /// Deletes a recording. Throws `stillRecording` for a recording in state `recording`
    /// unless `force` is set; only the recorder itself (and purge of unreadable folders)
    /// may force, so the rides list can never delete the ride being recorded.
    func discard(_ id: RecordingID, force: Bool) async throws
    func meta(_ id: RecordingID) async throws -> RecordingMeta?
    func list() async throws -> [RecordingMeta]
    func ticks(_ id: RecordingID) async throws -> [RawTick]
    /// Marks recordings left in `recording` by an app that was ended as `interrupted`.
    /// Call at launch, before a new recording starts.
    func recoverInterrupted(now: Date) async throws -> [RecordingID]
    /// Deletes recordings that ended more than `days` days before `now` (7 by default).
    /// A recording that cannot be deleted is skipped; the rest are still purged.
    func purge(olderThanDays days: Int, now: Date) async throws -> [RecordingID]
}

public extension RideStore {
    /// Deletes a finished recording; throws `stillRecording` for a running one.
    func discard(_ id: RecordingID) async throws { try await discard(id, force: false) }
}

public enum RideStoreError: Error, Equatable {
    case unknownRecording(RecordingID)
    case alreadyExists(RecordingID)
    case notRecording(RecordingID)
    /// A delete of the recording in progress without `force`.
    case stillRecording(RecordingID)
}
