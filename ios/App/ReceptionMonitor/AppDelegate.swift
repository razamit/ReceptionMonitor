import UIKit

/// Hands background URLSession events to the upload transport, so uploads the system
/// finished while the app was not running are delivered (plan section 2).
final class AppDelegate: NSObject, UIApplicationDelegate {
    /// Set by the coordinator once the transport exists.
    @MainActor static var backgroundEvents: ((String, @escaping () -> Void) -> Void)?

    func application(_ application: UIApplication, handleEventsForBackgroundURLSession identifier: String,
                     completionHandler: @escaping () -> Void) {
        MainActor.assumeIsolated {
            if let handler = Self.backgroundEvents {
                handler(identifier, completionHandler)
            } else {
                completionHandler()
            }
        }
    }
}
