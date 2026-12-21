#if canImport(CoreLocation) && os(iOS)
import CoreLocation
import ReceptionModel

/// Location for a ride (plan section 3): best accuracy, no automatic pauses, updates in
/// the background through a `CLBackgroundActivitySession` with When In Use permission
/// and the `location` background mode. Created on the main actor; the delegate is
/// called on the main thread because the manager was made there.
///
/// Not built or run yet: Linux cannot compile CoreLocation. To check on the Mac.
@MainActor
public final class CoreLocationSource: NSObject, LocationSource, CLLocationManagerDelegate {
    public enum Authorization: Sendable, Equatable {
        case notDetermined
        case denied
        case whenInUse
        case always
    }

    private let manager = CLLocationManager()
    private var sink: LatestFixBox?
    private var backgroundSession: CLBackgroundActivitySession?
    /// Called on the main actor when the permission changes.
    public var onAuthorizationChange: (@MainActor (Authorization) -> Void)?

    public override init() {
        super.init()
        manager.delegate = self
        manager.desiredAccuracy = kCLLocationAccuracyBest
        manager.distanceFilter = kCLDistanceFilterNone
        manager.pausesLocationUpdatesAutomatically = false
        manager.activityType = .otherNavigation
    }

    public var authorization: Authorization { Self.map(manager.authorizationStatus) }

    /// False when the rider allowed approximate location only. F1 needs precise fixes.
    public var hasPreciseLocation: Bool { manager.accuracyAuthorization == .fullAccuracy }

    public func requestWhenInUse() { manager.requestWhenInUseAuthorization() }

    public func start(sink: LatestFixBox) async {
        self.sink = sink
        // The session must be created while the app is in the foreground (Start ride).
        backgroundSession = CLBackgroundActivitySession()
        manager.allowsBackgroundLocationUpdates = true
        manager.showsBackgroundLocationIndicator = true
        manager.startUpdatingLocation()
    }

    public func stop() async {
        manager.stopUpdatingLocation()
        manager.allowsBackgroundLocationUpdates = false
        backgroundSession?.invalidate()
        backgroundSession = nil
        sink = nil
    }

    // MARK: CLLocationManagerDelegate

    nonisolated public func locationManager(_ manager: CLLocationManager, didUpdateLocations locations: [CLLocation]) {
        let readings = locations.compactMap(Self.reading)
        MainActor.assumeIsolated {
            for reading in readings { sink?.receive(reading) }
        }
    }

    nonisolated public func locationManagerDidChangeAuthorization(_ manager: CLLocationManager) {
        let status = Self.map(manager.authorizationStatus)
        MainActor.assumeIsolated { onAuthorizationChange?(status) }
    }

    nonisolated public func locationManager(_ manager: CLLocationManager, didFailWithError error: Error) {
        // kCLErrorLocationUnknown is temporary (tunnels); the end rules handle long gaps.
    }

    nonisolated static func reading(_ location: CLLocation) -> LocationReading? {
        guard location.horizontalAccuracy >= 0 else { return nil }  // negative: invalid fix
        return LocationReading(
            lat: location.coordinate.latitude,
            lon: location.coordinate.longitude,
            accuracyM: location.horizontalAccuracy,
            speedMps: location.speed >= 0 ? location.speed : nil,
            timestamp: location.timestamp,
            isSimulated: location.sourceInformation?.isSimulatedBySoftware ?? false
        )
    }

    nonisolated static func map(_ status: CLAuthorizationStatus) -> Authorization {
        switch status {
        case .notDetermined: return .notDetermined
        case .authorizedWhenInUse: return .whenInUse
        case .authorizedAlways: return .always
        default: return .denied
        }
    }
}
#endif
