import SwiftUI

/// Plain settings screen with the upload switch; the approved design comes in W22.
struct SettingsView: View {
    let model: SettingsViewModel

    var body: some View {
        NavigationStack {
            List {
                Section {
                    Toggle("Upload rides", isOn: Binding(
                        get: { model.isOn }, set: { on in Task { await model.setUpload(on) } }
                    ))
                    .disabled(!model.canSwitch)
                    if let error = model.errorText { Text(error).foregroundStyle(.red) }
                } footer: {
                    Text(model.noteText)
                }
            }
            .navigationTitle("Settings")
            .task { await model.refresh() }
        }
    }
}
