import SwiftUI

struct SettingsSheet: View {
    @EnvironmentObject var vm: TRexViewModel

    var body: some View {
        Form {
            // API Key
            Section("Twelve Data API") {
                SecureField("API Key", text: $vm.apiKey)
                    .textInputAutocapitalization(.never)
                    .autocorrectionDisabled()

                if vm.apiKey.isEmpty {
                    Text("Get a free key at twelvedata.com (800 calls/day)")
                        .font(.caption)
                        .foregroundStyle(.orange)
                }

                if let error = vm.errorMessage {
                    Text(error)
                        .font(.caption)
                        .foregroundStyle(.red)
                }
            }

            // Strategy
            Section("Strategy") {
                Picker("Profile", selection: $vm.selectedStrategy) {
                    ForEach(vm.profiles) { profile in
                        Text(profile.displayName).tag(profile.name)
                    }
                }
                .onChange(of: vm.selectedStrategy) { _, newVal in
                    vm.switchStrategy(newVal)
                }

                Picker("Timeframe", selection: $vm.selectedTimeframe) {
                    ForEach(vm.activeProfile.timeframes, id: \.self) { tf in
                        Text(tf).tag(tf)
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

            // Notifications
            Section("Notifications") {
                Toggle("Signal Alert Sound", isOn: $vm.soundEnabled)
                Text("Plays a sound + haptic when a new signal appears in a scan.")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }

            // Refresh
            Section("Auto Refresh") {
                Toggle("Enabled", isOn: $vm.autoRefresh)
                    .onChange(of: vm.autoRefresh) { _, on in
                        if on { vm.startAutoRefresh() } else { vm.stopAutoRefresh() }
                    }

                if vm.autoRefresh {
                    Picker("Interval", selection: $vm.autoRefreshIntervalSeconds) {
                        ForEach(TRexViewModel.autoRefreshOptions, id: \.seconds) { opt in
                            Text(opt.label).tag(opt.seconds)
                        }
                    }

                    if vm.autoRefreshIntervalSeconds <= 60 {
                        Text("1-min refresh burns ~480 TD calls/hr — free tier is 800/day.")
                            .font(.caption)
                            .foregroundStyle(.orange)
                    }
                }
            }

            // Info
            Section("About") {
                HStack {
                    Text("Engine")
                    Spacer()
                    Text("8 indicators, local scoring")
                        .foregroundStyle(.secondary)
                }
                HStack {
                    Text("Data")
                    Spacer()
                    Text("Twelve Data API (direct)")
                        .foregroundStyle(.secondary)
                }
                HStack {
                    Text("Storage")
                    Spacer()
                    Text("On-device")
                        .foregroundStyle(.secondary)
                }
            }
        }
        .navigationTitle("Settings")
        .navigationBarTitleDisplayMode(.inline)
    }
}
