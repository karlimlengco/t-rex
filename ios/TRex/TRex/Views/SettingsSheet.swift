import SwiftUI

struct SettingsSheet: View {
    @EnvironmentObject var vm: TRexViewModel

    var body: some View {
        Form {
            // Server
            Section("Server") {
                TextField("URL", text: $vm.serverURL)
                    .textInputAutocapitalization(.never)
                    .autocorrectionDisabled()
                    .keyboardType(.URL)

                if let error = vm.errorMessage {
                    Text(error)
                        .font(.caption)
                        .foregroundStyle(.red)
                }

                Button("Test Connection") {
                    Task { await vm.loadConfig() }
                }
            }

            // Strategy
            Section("Strategy") {
                Picker("Profile", selection: $vm.selectedStrategy) {
                    ForEach(vm.profiles) { profile in
                        Text(profile.display).tag(profile.name)
                    }
                }
                .onChange(of: vm.selectedStrategy) { _, newVal in
                    vm.switchStrategy(newVal)
                }

                if let profile = vm.activeProfile {
                    Picker("Timeframe", selection: $vm.selectedTimeframe) {
                        ForEach(profile.timeframes, id: \.self) { tf in
                            Text(tf).tag(tf)
                        }
                    }
                }
            }

            // Pairs
            Section("Pairs") {
                ForEach(vm.availablePairs) { pair in
                    Toggle(pair.display, isOn: Binding(
                        get: { vm.selectedPairs.contains(pair.key) },
                        set: { _ in vm.togglePair(pair.key) }
                    ))
                }
            }

            // Refresh
            Section("Auto Refresh") {
                Toggle("Enabled", isOn: $vm.autoRefresh)
                    .onChange(of: vm.autoRefresh) { _, on in
                        if on { vm.startAutoRefresh() } else { vm.stopAutoRefresh() }
                    }

                if vm.autoRefresh {
                    HStack {
                        Text("Interval")
                        Spacer()
                        Text("\(vm.refreshInterval)s")
                            .foregroundStyle(.secondary)
                    }
                }
            }
        }
        .navigationTitle("Settings")
        .navigationBarTitleDisplayMode(.inline)
    }
}
