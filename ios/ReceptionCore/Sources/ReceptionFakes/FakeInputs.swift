import Foundation
import ReceptionModel
import ReceptionRecorder

/// Location source driven by the test: `push` delivers a reading as the platform would.
public final class FakeLocationSource: LocationSource, @unchecked Sendable {
    private let state = LockedBox<(sink: LatestFixBox?, starts: Int, stops: Int)>((nil, 0, 0))

    public init() {}

    public func start(sink: LatestFixBox) async {
        state.update { $0.sink = sink; $0.starts += 1 }
    }

    public func stop() async {
        state.update { $0.sink = nil; $0.stops += 1 }
    }

    /// Delivers a reading if started. Returns false when stopped (the reading is lost).
    @discardableResult
    public func push(_ reading: LocationReading) -> Bool {
        guard let sink = state.get().sink else { return false }
        sink.receive(reading)
        return true
    }

    public var isRunning: Bool { state.get().sink != nil }
    public var startCount: Int { state.get().starts }
    public var stopCount: Int { state.get().stops }
}

/// Radio reader returning whatever the test set last.
public final class FakeRadioReader: RadioReader, @unchecked Sendable {
    private let value: LockedBox<RadioSnapshot>
    private let reads = LockedBox(0)

    public init(_ initial: RadioSnapshot = RadioSnapshot(rat: .lte, inService: true, dataState: .connected, transport: .cellular)) {
        value = LockedBox(initial)
    }

    public func set(_ snapshot: RadioSnapshot) { value.update { $0 = snapshot } }
    public var readCount: Int { reads.get() }

    public func snapshot() async -> RadioSnapshot {
        reads.update { $0 += 1 }
        return value.get()
    }
}

/// Device state reader returning whatever the test set last.
public final class FakeDeviceStateReader: DeviceStateReader, @unchecked Sendable {
    private let value: LockedBox<DeviceSnapshot>

    public init(_ initial: DeviceSnapshot = DeviceSnapshot(batteryPct: 80, charging: false, screenOn: false)) {
        value = LockedBox(initial)
    }

    public func set(_ snapshot: DeviceSnapshot) { value.update { $0 = snapshot } }

    public func snapshot() async -> DeviceSnapshot { value.get() }
}

public struct FakeDeviceInfoReader: DeviceInfoReader {
    public var info: DeviceInfo

    public init(_ info: DeviceInfo = DeviceInfo(maker: "Apple", model: "iPhone16,1", osMajor: "18")) {
        self.info = info
    }

    public func read() -> DeviceInfo { info }
}

/// Records which folders and files were protected.
public final class RecordingStorageProtection: StorageProtection, @unchecked Sendable {
    private let urls = LockedBox<[URL]>([])

    public init() {}

    private let files = LockedBox<[URL]>([])

    public func protect(directory: URL) throws { urls.update { $0.append(directory) } }
    public func protect(file: URL) throws { files.update { $0.append(file) } }

    /// Owner read and write only, so a test can see that the attributes reached the file.
    public var fileAttributes: [FileAttributeKey: Any]? { [.posixPermissions: 0o600] }

    public var protectedDirectories: [URL] { urls.get() }
    public var protectedFiles: [URL] { files.get() }
}
