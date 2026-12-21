import SwiftUI

/// Plain recording screen: permission, Start ride, live status, Stop.
struct RecordingView: View {
    let model: RecordingViewModel

    var body: some View {
        NavigationStack {
            List {
                if !model.hasPermission {
                    Section {
                        Text("Location permission is needed to place each measurement on the rail line.")
                        Button("Allow location") { model.requestPermission() }
                    }
                } else if model.needsPreciseLocation {
                    Section { Text("Turn on Precise Location for ReceptionMonitor in Settings.") }
                }
                Section("Status") {
                    LabeledContent("Elapsed", value: model.elapsedText)
                    LabeledContent("Ticks", value: "\(model.status.tickCount)")
                    LabeledContent("Missed ticks", value: "\(model.status.missedTicks)")
                    LabeledContent("Location", value: model.fixText)
                    LabeledContent("Network", value: model.radioText)
                }
                Section {
                    if model.isRecording {
                        Button("Stop", role: .destructive) { Task { await model.stop() } }
                        Text("Press Stop after you get off the train.")
                    } else {
                        Button("Start ride") { Task { await model.start() } }
                            .disabled(!model.canStart)
                    }
                    if let error = model.errorText { Text(error) }
                }
            }
            .navigationTitle("ReceptionMonitor")
        }
    }
}
