import Foundation
import SwiftUI

@MainActor
final class TRexViewModel: ObservableObject {
    // MARK: - Config
    @Published var profiles: [ProfileConfig] = []
    @Published var availablePairs: [PairConfig] = []
    @Published var selectedPairs: Set<String> = []
    @Published var selectedStrategy: String = "swing"
    @Published var selectedTimeframe: String = "1h"

    // MARK: - Scan State
    @Published var scanResults: [PairScanResult] = []
    @Published var riskWarnings: [RiskWarning] = []
    @Published var isScanning = false
    @Published var lastScanTime: Date?

    // MARK: - History State
    @Published var historyEntries: [HistoryEntry] = []
    @Published var stats: StatsResponse?
    @Published var isLoadingHistory = false

    // MARK: - Settings
    @Published var serverURL: String = "http://localhost:5000" {
        didSet { UserDefaults.standard.set(serverURL, forKey: "server_url") }
    }
    @Published var autoRefresh = true
    @Published var errorMessage: String?

    private var api: APIClient
    private var refreshTask: Task<Void, Never>?

    // Computed
    var activeProfile: ProfileConfig? {
        profiles.first { $0.name == selectedStrategy }
    }

    var signalPairs: [PairScanResult] {
        scanResults.filter { $0.signal != nil }
    }

    var refreshInterval: Int {
        activeProfile?.refresh[selectedTimeframe] ?? 60
    }

    init() {
        let saved = UserDefaults.standard.string(forKey: "server_url") ?? "http://localhost:5000"
        self.serverURL = saved
        self.api = APIClient(baseURL: URL(string: saved) ?? URL(string: "http://localhost:5000")!)
    }

    // MARK: - Config

    func loadConfig() async {
        updateClient()
        do {
            let config = try await api.fetchConfig()
            profiles = config.profiles
            availablePairs = config.pairs

            if selectedPairs.isEmpty {
                selectedPairs = Set(config.pairs.map(\.key))
            }
            if let profile = profiles.first(where: { $0.name == selectedStrategy }) {
                if !profile.timeframes.contains(selectedTimeframe) {
                    selectedTimeframe = profile.defaultTf
                }
            }
        } catch {
            errorMessage = "Cannot connect to server: \(error.localizedDescription)"
        }
    }

    // MARK: - Scan

    func scan() async {
        guard !isScanning else { return }
        updateClient()
        isScanning = true
        errorMessage = nil

        do {
            let response = try await api.scan(
                strategy: selectedStrategy,
                timeframe: selectedTimeframe,
                pairs: Array(selectedPairs)
            )
            scanResults = response.pairs
            riskWarnings = response.riskWarnings ?? []
            lastScanTime = Date()
        } catch {
            errorMessage = "Scan failed: \(error.localizedDescription)"
        }

        isScanning = false
    }

    // MARK: - History

    func loadHistory(pair: String? = nil) async {
        updateClient()
        isLoadingHistory = true
        do {
            async let entries = api.fetchHistory(limit: 50, pair: pair)
            async let statsData = api.fetchStats()
            historyEntries = try await entries
            stats = try await statsData
        } catch {
            errorMessage = "History failed: \(error.localizedDescription)"
        }
        isLoadingHistory = false
    }

    func recordOutcome(signalId: String, outcome: String) async {
        do {
            try await api.recordOutcome(signalId: signalId, outcome: outcome)
            await loadHistory()
        } catch {
            errorMessage = "Failed to record outcome: \(error.localizedDescription)"
        }
    }

    // MARK: - Auto Refresh

    func startAutoRefresh() {
        stopAutoRefresh()
        guard autoRefresh else { return }

        refreshTask = Task { [weak self] in
            while !Task.isCancelled {
                let interval = self?.refreshInterval ?? 60
                try? await Task.sleep(for: .seconds(interval))
                guard !Task.isCancelled else { break }
                await self?.scan()
            }
        }
    }

    func stopAutoRefresh() {
        refreshTask?.cancel()
        refreshTask = nil
    }

    // MARK: - Settings Helpers

    func switchStrategy(_ name: String) {
        selectedStrategy = name
        if let profile = profiles.first(where: { $0.name == name }) {
            if !profile.timeframes.contains(selectedTimeframe) {
                selectedTimeframe = profile.defaultTf
            }
        }
    }

    func togglePair(_ key: String) {
        if selectedPairs.contains(key) {
            selectedPairs.remove(key)
        } else {
            selectedPairs.insert(key)
        }
    }

    private func updateClient() {
        api = APIClient(baseURL: URL(string: serverURL) ?? URL(string: "http://localhost:5000")!)
    }
}
