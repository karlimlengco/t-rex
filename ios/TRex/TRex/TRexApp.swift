import SwiftUI

@main
struct TRexApp: App {
    @StateObject private var vm = TRexViewModel()

    var body: some Scene {
        WindowGroup {
            ContentView()
                .environmentObject(vm)
        }
    }
}

struct ContentView: View {
    @EnvironmentObject var vm: TRexViewModel
    @State private var showSettings = false

    var body: some View {
        TabView {
            MarketOverviewTab()
                .tabItem {
                    Label("Market", systemImage: "chart.bar.fill")
                }

            ActiveSignalsTab()
                .tabItem {
                    Label("Signals", systemImage: "bolt.fill")
                }
                .badge(vm.signalPairs.count)

            SignalHistoryTab()
                .tabItem {
                    Label("History", systemImage: "clock.fill")
                }
        }
        .tint(.cyan)
        .toolbar {
            ToolbarItem(placement: .navigationBarTrailing) {
                Button { showSettings = true } label: {
                    Image(systemName: "gearshape")
                }
            }
        }
        .sheet(isPresented: $showSettings) {
            SettingsSheet()
        }
        .task {
            await vm.loadConfig()
            await vm.scan()
            vm.startAutoRefresh()
        }
    }
}
