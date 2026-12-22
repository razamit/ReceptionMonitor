import SwiftUI

struct RootView: View {
    @Bindable var coordinator: AppCoordinator

    var body: some View {
        TabView(selection: $coordinator.tab) {
            RecordingView(model: coordinator.recording)
                .tabItem { Label("Record", systemImage: "dot.radiowaves.left.and.right") }
                .tag(AppCoordinator.Tab.record)
            MyRidesView(model: coordinator.myRides, recordings: coordinator.rides)
                .tabItem { Label("My rides", systemImage: "list.bullet") }
                .tag(AppCoordinator.Tab.rides)
            SettingsView(model: coordinator.settings)
                .tabItem { Label("Settings", systemImage: "gearshape") }
                .tag(AppCoordinator.Tab.settings)
        }
    }
}
