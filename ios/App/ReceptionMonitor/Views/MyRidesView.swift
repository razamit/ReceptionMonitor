import SwiftUI
import UIKit
import UniformTypeIdentifiers
import ReceptionRecorder
import ReceptionUpload

/// Plain My rides screen: uploaded rides with status, ride ID and deletion code to copy,
/// a Delete button per ride, and the raw recordings kept on this phone for 7 days.
struct MyRidesView: View {
    @Bindable var model: MyRidesViewModel
    @Bindable var recordings: RidesViewModel
    @State private var pendingDelete: QueuedRide?

    var body: some View {
        NavigationStack {
            List {
                Section("Rides") {
                    if model.rides.isEmpty { Text("No rides yet.").foregroundStyle(.secondary) }
                    ForEach(model.rides, id: \.rideId) { ride in
                        VStack(alignment: .leading, spacing: 4) {
                            Text(model.title(ride))
                            if let detail = model.detailText(ride) { Text(detail).foregroundStyle(.secondary) }
                            Text(model.statusText(ride)).foregroundStyle(.secondary)
                            if let code = ride.rideSecret, ride.status != .tooShort {
                                Text("Ride ID: \(ride.rideId)").font(.footnote).textSelection(.enabled)
                                Text("Deletion code: \(code)").font(.footnote).textSelection(.enabled)
                                Button("Copy ID and code") {
                                    // Stays on this phone and goes after ten minutes.
                                    UIPasteboard.general.setItems(
                                        [[UTType.utf8PlainText.identifier: "\(ride.rideId) \(code)"]],
                                        options: [.localOnly: true, .expirationDate: Date().addingTimeInterval(600)])
                                }
                                .font(.footnote)
                            }
                            if model.canDelete(ride) {
                                Button("Delete", role: .destructive) { pendingDelete = ride }
                                    .font(.footnote)
                            }
                        }
                        .buttonStyle(.borderless)
                    }
                }
                Section("Recordings on this phone") {
                    ForEach(recordings.recordings, id: \.id) { meta in
                        VStack(alignment: .leading) {
                            Text(meta.startedWall, style: .date) + Text(" ") + Text(meta.startedWall, style: .time)
                            Text("\(meta.tickCount) ticks, \(meta.state.rawValue)").foregroundStyle(.secondary)
                        }
                        .swipeActions {
                            // The ride being recorded has no delete; the store refuses it too.
                            if meta.state != .recording {
                                Button("Delete", role: .destructive) { Task { await recordings.delete(meta.id) } }
                            }
                        }
                    }
                }
            }
            .navigationTitle("My rides")
            .refreshable {
                await model.refresh()
                await recordings.reload()
            }
            .alert("Not deleted", isPresented: Binding(
                get: { model.errorText != nil || recordings.errorText != nil },
                set: { if !$0 { model.errorText = nil; recordings.errorText = nil } }
            )) {
                Button("OK", role: .cancel) {}
            } message: {
                Text(model.errorText ?? recordings.errorText ?? "")
            }
            .confirmationDialog("Delete this ride from the server?", isPresented: Binding(
                get: { pendingDelete != nil }, set: { if !$0 { pendingDelete = nil } }
            ), titleVisibility: .visible) {
                Button("Delete", role: .destructive) {
                    if let ride = pendingDelete { Task { await model.delete(ride) } }
                    pendingDelete = nil
                }
            }
        }
    }
}
