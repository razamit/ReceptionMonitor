import SwiftUI
import ReceptionRecorder

/// Plain list of local recordings, newest first.
struct RidesView: View {
    let model: RidesViewModel

    var body: some View {
        NavigationStack {
            List(model.recordings, id: \.id) { meta in
                VStack(alignment: .leading) {
                    Text(meta.startedWall, style: .date) + Text(" ") + Text(meta.startedWall, style: .time)
                    Text("\(meta.tickCount) ticks, \(meta.state.rawValue)\(meta.endReason.map { ", \($0.rawValue)" } ?? "")")
                        .foregroundStyle(.secondary)
                }
                .swipeActions {
                    // The ride being recorded has no delete; the store refuses it too.
                    if meta.state != .recording {
                        Button("Delete", role: .destructive) { Task { await model.delete(meta.id) } }
                    }
                }
            }
            .navigationTitle("My rides")
            .refreshable { await model.reload() }
        }
    }
}
