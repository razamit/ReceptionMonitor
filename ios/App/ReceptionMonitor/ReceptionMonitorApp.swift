import SwiftUI

/// Entry point. Plain screens only (W18); the approved design and consent flow come in W22.
@main
struct ReceptionMonitorApp: App {
    @State private var coordinator = AppCoordinator()

    var body: some Scene {
        WindowGroup {
            RootView(coordinator: coordinator)
                .task { await coordinator.launch() }
        }
    }
}
