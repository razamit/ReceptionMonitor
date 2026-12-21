import Foundation
import ReceptionModel
#if canImport(Darwin)
import Darwin
#elseif canImport(Glibc)
import Glibc
#endif

/// Device model from `uname` (such as "iPhone16,1") and the OS major version. Works on
/// every platform; names pass through `NameCleaner` so the header never holds text the
/// schema refuses.
public struct SystemDeviceInfoReader: DeviceInfoReader {
    public init() {}

    public func read() -> DeviceInfo {
        var info = utsname()
        uname(&info)
        let machine = withUnsafeBytes(of: &info.machine) { raw -> String in
            let bytes = raw.prefix { $0 != 0 }
            return String(decoding: bytes, as: UTF8.self)
        }
        #if os(iOS) || os(macOS)
        let maker = "Apple"
        #else
        let maker = "Unknown"
        #endif
        let major = ProcessInfo.processInfo.operatingSystemVersion.majorVersion
        return DeviceInfo(
            maker: NameCleaner.deviceText(maker) ?? "Unknown",
            model: NameCleaner.deviceText(machine) ?? "Unknown",
            osMajor: String(min(999, max(0, major)))
        )
    }
}
