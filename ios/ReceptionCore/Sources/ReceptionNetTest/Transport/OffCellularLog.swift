import Foundation
import ReceptionModel
import ReceptionRecorder

/// Counts test connections that came up on another interface although cellular was
/// required (review W20 finding 3). Such a connection fails as `no_network` and measures
/// nothing; this log keeps which interface it was on, for the recording screen and the
/// field report. The contract has no field for it.
public final class OffCellularLog: Sendable {
    private let box = LockedBox<[Transport: Int]>([:])

    public init() {}

    public func record(_ transport: Transport) {
        box.update { $0[transport, default: 0] += 1 }
    }

    /// Connections refused so far, by the interface they were on.
    public var counts: [Transport: Int] { box.get() }
}
