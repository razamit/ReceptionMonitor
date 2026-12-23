#if canImport(CoreTelephony) && canImport(Network) && os(iOS)
import CoreTelephony
import Network
import ReceptionModel

/// Radio state on iPhone (plan section 3): the radio technology of the data SIM from
/// `serviceCurrentRadioAccessTechnology[dataServiceIdentifier]`, data state from a path
/// monitor restricted to cellular, and the default network from a second monitor.
/// iOS gives no signal strength, cell or operator (decision 3).
///
/// Not built or run yet: Linux cannot compile CoreTelephony or Network. To check on the
/// Mac, including whether the cellular monitor reports `satisfied` with Wi-Fi joined.
public final class CoreTelephonyRadioReader: RadioReader, @unchecked Sendable {
    private let info = CTTelephonyNetworkInfo()
    private let cellularMonitor = NWPathMonitor(requiredInterfaceType: .cellular)
    private let defaultMonitor = NWPathMonitor()
    private let queue = DispatchQueue(label: "receptionmonitor.radio")
    private let cellular = LockedBox<RadioMapping.PathStatus>(.unknown)
    private let defaultPath = LockedBox<RadioMapping.DefaultPath>(.unknown)

    public init() {
        cellularMonitor.pathUpdateHandler = { [cellular] path in
            let status = Self.status(path)
            cellular.update { $0 = status }
        }
        defaultMonitor.pathUpdateHandler = { [defaultPath] path in
            let mapped = RadioMapping.DefaultPath(status: Self.status(path),
                                                  usesWifi: path.usesInterfaceType(.wifi),
                                                  usesCellular: path.usesInterfaceType(.cellular))
            defaultPath.update { $0 = mapped }
        }
        cellularMonitor.start(queue: queue)
        defaultMonitor.start(queue: queue)
    }

    deinit {
        cellularMonitor.cancel()
        defaultMonitor.cancel()
    }

    public func snapshot() async -> RadioSnapshot {
        let service: RadioMapping.DataService
        if let identifier = info.dataServiceIdentifier {
            if let technology = info.serviceCurrentRadioAccessTechnology?[identifier] {
                service = .technology(technology)
            } else {
                service = .noTechnology
            }
        } else {
            service = .noIdentifier
        }
        return RadioMapping.snapshot(dataService: service, cellularPath: cellular.get(), defaultPath: defaultPath.get())
    }

    static func status(_ path: NWPath) -> RadioMapping.PathStatus {
        switch path.status {
        case .satisfied: return .satisfied
        case .unsatisfied: return .unsatisfied
        case .requiresConnection: return .requiresConnection
        @unknown default: return .unknown
        }
    }
}
#endif
