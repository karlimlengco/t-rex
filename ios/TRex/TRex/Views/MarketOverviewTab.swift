import SwiftUI

struct MarketOverviewTab: View {
    @EnvironmentObject var vm: TRexViewModel

    var body: some View {
        NavigationStack {
            List {
                // Status bar
                if let time = vm.lastScanTime {
                    HStack {
                        Text(vm.selectedStrategy.uppercased())
                            .font(.caption).bold()
                            .padding(.horizontal, 6).padding(.vertical, 2)
                            .background(.cyan.opacity(0.2))
                            .clipShape(Capsule())

                        Text(vm.selectedTimeframe)
                            .font(.caption).bold()
                            .padding(.horizontal, 6).padding(.vertical, 2)
                            .background(.blue.opacity(0.2))
                            .clipShape(Capsule())

                        Spacer()

                        Text(time, style: .time)
                            .font(.caption)
                            .foregroundStyle(.secondary)

                        if vm.isScanning {
                            ProgressView()
                                .scaleEffect(0.7)
                        }
                    }
                    .listRowBackground(Color.clear)
                }

                // Risk warnings
                ForEach(vm.riskWarnings) { warning in
                    HStack {
                        Image(systemName: "exclamationmark.triangle.fill")
                            .foregroundStyle(.red)
                        Text(warning.message)
                            .font(.caption)
                            .foregroundStyle(.red)
                    }
                }

                // Pair rows
                ForEach(vm.scanResults) { pair in
                    PairRow(pair: pair)
                }
            }
            .listStyle(.plain)
            .navigationTitle("Market")
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) {
                    Button { Task { await vm.scan() } } label: {
                        Label("Scan", systemImage: "arrow.clockwise")
                    }
                    .disabled(vm.isScanning)
                }
                ToolbarItem(placement: .topBarLeading) {
                    NavigationLink {
                        SettingsSheet()
                    } label: {
                        Image(systemName: "gearshape")
                    }
                }
            }
            .refreshable {
                await vm.scan()
            }
        }
    }
}
