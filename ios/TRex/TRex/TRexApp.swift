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
        .task {
            await vm.scan()
            vm.startAutoRefresh()
        }
    }
}
