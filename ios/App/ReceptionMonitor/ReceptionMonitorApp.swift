import SwiftUI

/// Entry point. Plain screens only (W18); the approved design and consent flow come in W22.
@main
struct ReceptionMonitorApp: App {
    @UIApplicationDelegateAdaptor(AppDelegate.self) private var appDelegate
    @Environment(\.scenePhase) private var scenePhase
    @State private var coordinator = AppCoordinator()

    var body: some Scene {
        WindowGroup {
            RootView(coordinator: coordinator)
                .task { await coordinator.launch() }
                .onChange(of: scenePhase) { _, phase in
                    if phase == .active { coordinator.uploads.kick() }
                }
        }
        .backgroundTask(.appRefresh(UploadCoordinator.refreshTaskID)) {
            await coordinator.uploads.backgroundRefresh()
        }
    }
}
