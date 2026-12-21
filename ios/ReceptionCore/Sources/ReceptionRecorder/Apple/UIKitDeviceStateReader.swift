#if canImport(UIKit) && os(iOS)
import UIKit
import ReceptionModel

/// Battery and screen on iPhone. iOS reports the battery level in steps of 5 percent.
/// There is no screen state API: `screen_on` is true while the app is active, false
/// while protected data is unavailable (the phone is locked with a passcode), and
/// omitted otherwise.
///
/// Not built or run yet: Linux cannot compile UIKit. To check on the Mac.
public final class UIKitDeviceStateReader: DeviceStateReader {
    @MainActor
    public init() {
        UIDevice.current.isBatteryMonitoringEnabled = true
    }

    public func snapshot() async -> DeviceSnapshot {
        await MainActor.run {
            let device = UIDevice.current
            let level = device.batteryLevel
            let pct: Int? = level < 0 ? nil : Int((level * 100).rounded())
            let charging: Bool?
            switch device.batteryState {
            case .charging, .full: charging = true
            case .unplugged: charging = false
            default: charging = nil
            }
            let app = UIApplication.shared
            let screenOn: Bool? = app.applicationState == .active ? true : (app.isProtectedDataAvailable ? nil : false)
            return DeviceSnapshot(batteryPct: pct, charging: charging, screenOn: screenOn)
        }
    }
}
#endif
