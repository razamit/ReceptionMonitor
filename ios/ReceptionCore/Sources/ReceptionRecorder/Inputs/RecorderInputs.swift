import ReceptionModel

/// Where location readings come from. The CoreLocation one lives in
/// `Apple/CoreLocationSource.swift`; tests use `FakeLocationSource`.
public protocol LocationSource: AnyObject, Sendable {
    /// Starts delivering readings into `sink` until `stop()`.
    func start(sink: LatestFixBox) async
    func stop() async
}

/// Radio state of the data connection, read once a tick. A radio that could not be read is
/// a snapshot without a reading, never one that says "no service".
public protocol RadioReader: Sendable {
    func snapshot() async -> RadioSnapshot
}

/// Battery and screen, read once a tick.
public protocol DeviceStateReader: Sendable {
    func snapshot() async -> DeviceSnapshot
}

/// Device facts written into a recording when it starts.
public struct DeviceInfo: Codable, Sendable, Equatable {
    public var maker: String
    public var model: String
    public var osMajor: String

    public init(maker: String, model: String, osMajor: String) {
        self.maker = maker
        self.model = model
        self.osMajor = osMajor
    }
}

public protocol DeviceInfoReader: Sendable {
    func read() -> DeviceInfo
}
