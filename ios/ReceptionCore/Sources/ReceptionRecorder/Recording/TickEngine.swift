import Foundation
import ReceptionModel

/// Builds one raw tick from the inputs. The radio and device reads run side by side.
/// Finished active test results, if any, go on the tick.
public struct TickEngine: Sendable {
    public let fixes: LatestFixBox
    public let radio: RadioReader
    public let device: DeviceStateReader
    public let activeTests: ActiveTestRunner?

    public init(fixes: LatestFixBox, radio: RadioReader, device: DeviceStateReader, activeTests: ActiveTestRunner? = nil) {
        self.fixes = fixes
        self.radio = radio
        self.device = device
        self.activeTests = activeTests
    }

    public func makeTick(index: Int, monoS: Double, wallTime: Date) async -> RawTick {
        async let radioSnapshot = radio.snapshot()
        async let deviceSnapshot = device.snapshot()
        let fix = fixes.fix(atMonotonic: monoS)
        let results = activeTests?.takeResults() ?? .none
        return RawTick(index: index, monoS: monoS, wallTime: wallTime, fix: fix,
                       radio: await radioSnapshot, device: await deviceSnapshot,
                       probe: results.probe, throughput: results.throughput)
    }
}
