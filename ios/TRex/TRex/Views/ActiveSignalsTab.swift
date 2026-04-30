import SwiftUI

struct ActiveSignalsTab: View {
    @EnvironmentObject var vm: TRexViewModel

    var body: some View {
        NavigationStack {
            Group {
                if vm.signalPairs.isEmpty {
                    ContentUnavailableView(
                        "No Active Signals",
                        systemImage: "bolt.slash",
                        description: Text("No signals above confidence threshold.\nPull to refresh or tap Scan.")
                    )
                } else {
                    ScrollView {
                        LazyVStack(spacing: 12) {
                            ForEach(vm.signalPairs) { result in
                                SignalCard(result: result)
                            }
                        }
                        .padding()
                    }
                }
            }
            .navigationTitle("Signals")
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) {
                    Button { Task { await vm.scan() } } label: {
                        Label("Scan", systemImage: "arrow.clockwise")
                    }
                    .disabled(vm.isScanning)
                }
            }
            .refreshable {
                await vm.scan()
            }
        }
    }
}
