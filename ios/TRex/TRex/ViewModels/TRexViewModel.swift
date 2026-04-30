import Foundation
import SwiftUI

@MainActor
final class TRexViewModel: ObservableObject {
    // MARK: - Config
    @Published var profiles = ALL_PROFILES
    @Published var availablePairs = ALL_PAIRS
    @Published var selectedPairs: Set<String> = Set(ALL_PAIRS.map(\.key))
    @Published var selectedStrategy: String = "swing"
    @Published var selectedTimeframe: String = "1h"

    // MARK: - Scan State
    @Published var scanResults: [PairScanResult] = []
    @Published var isScanning = false
    @Published var lastScanTime: Date?

    // MARK: - History State
    @Published var historyEntries: [HistoryEntry] = []
    @Published var stats = StatsData()
    @Published var isLoadingHistory = false

    // MARK: - Settings
    @Published var apiKey: String = "" {
        didSet { UserDefaults.standard.set(apiKey, forKey: "td_api_key") }
    }
    @Published var autoRefresh = true
    @Published var autoRefreshIntervalSeconds: Int = 300 {
        didSet {
            UserDefaults.standard.set(autoRefreshIntervalSeconds, forKey: "auto_refresh_interval")
            if autoRefresh { startAutoRefresh() }
        }
    }
    @Published var soundEnabled: Bool = true {
        didSet { UserDefaults.standard.set(soundEnabled, forKey: "sound_enabled") }
    }
    @Published var errorMessage: String?

    private let store = HistoryStore()
    private var refreshTask: Task<Void, Never>?
    private var lastAlertedSignalIds: Set<String> = []

    static let autoRefreshOptions: [(label: String, seconds: Int)] = [
        ("1 min", 60),
        ("5 min", 300),
        ("15 min", 900),
        ("30 min", 1800),
    ]

    var activeProfile: StrategyProfile {
        profiles.first { $0.name == selectedStrategy } ?? SWING_PROFILE
    }

    var signalPairs: [PairScanResult] {
        scanResults.filter { $0.signal != nil }
    }

    init() {
        apiKey = UserDefaults.standard.string(forKey: "td_api_key") ?? ""
        let stored = UserDefaults.standard.integer(forKey: "auto_refresh_interval")
        autoRefreshIntervalSeconds = stored > 0 ? stored : 300
        if UserDefaults.standard.object(forKey: "sound_enabled") != nil {
            soundEnabled = UserDefaults.standard.bool(forKey: "sound_enabled")
        }
    }

    // MARK: - Scan (fully local — Twelve Data → indicators → scorer)

    func scan() async {
        guard !isScanning else { return }
        guard !apiKey.isEmpty else {
            errorMessage = "Set your Twelve Data API key in Settings"
            return
        }

        isScanning = true
        errorMessage = nil

        let td = TwelveDataClient(apiKey: apiKey)
        let profile = activeProfile
        let tf = selectedTimeframe
        let pairs = availablePairs.filter { selectedPairs.contains($0.key) }

        guard let tdParams = TD_TIMEFRAME_MAP[tf] else {
            errorMessage = "Unsupported timeframe"
            isScanning = false
            return
        }

        let minBars = profile.name == "scalp" ? 50 : 200
        var results: [PairScanResult] = []

        for pair in pairs {
            var result = PairScanResult(pair: pair)

            do {
                let bars = try await td.fetchTimeSeries(
                    symbol: pair.tdSymbol,
                    interval: tdParams.interval,
                    outputsize: tdParams.outputsize
                )

                guard bars.count >= minBars else {
                    result.dataSource = "TD"
                    results.append(result)
                    continue
                }

                let currPrice = bars.last!.close
                let prevPrice = bars[bars.count - 2].close
                result.price = currPrice
                result.changePct = ((currPrice - prevPrice) / prevPrice) * 100
                result.dataSource = "TD"

                // Fetch quote for bid/ask
                if let price = try? await td.fetchPrice(symbol: pair.tdSymbol) {
                    let spread = pair.pipSize * 2
                    result.bid = price - spread / 2
                    result.ask = price + spread / 2
                    result.spreadPips = 2.0
                }

                // Calculate all indicators
                let indicators = [
                    Indicators.rsi(bars),
                    Indicators.macd(bars),
                    Indicators.bollinger(bars),
                    Indicators.emaShort(bars),
                    Indicators.emaLong(bars),
                    Indicators.supportResistance(bars),
                    Indicators.volume(bars),
                    Indicators.candlestick(bars),
                ]

                result.indicators = indicators

                // Count buy/sell
                var buyW = 0.0, sellW = 0.0
                for ind in indicators {
                    let w = profile.indicatorWeights[ind.name] ?? 0
                    if ind.signal == .buy { result.buyCount += 1; buyW += w * ind.strength }
                    else if ind.signal == .sell { result.sellCount += 1; sellW += w * ind.strength }
                }

                result.bias = buyW > sellW && result.buyCount > result.sellCount ? "BUY"
                    : sellW > buyW && result.sellCount > result.buyCount ? "SELL"
                    : buyW > sellW ? "BUY" : sellW > buyW ? "SELL" : "NEUTRAL"

                // Score for signal
                let srResult = indicators.first { $0.name == "support_resistance" }
                let atr = srResult?.value["atr"] ?? 0
                let support = srResult?.value["support"]
                let resistance = srResult?.value["resistance"]

                if atr > 0 {
                    let signal = SignalScorer.score(
                        pair: pair, timeframe: tf, indicators: indicators,
                        currentPrice: currPrice, atr: atr,
                        support: support != 0 ? support : nil,
                        resistance: resistance != 0 ? resistance : nil,
                        profile: profile
                    )
                    if let sig = signal {
                        result.signal = sig
                        _ = await store.save(sig)
                    }
                }
            } catch {
                // Pair failed but continue scanning others
                result.dataSource = "ERR"
            }

            results.append(result)
        }

        scanResults = results
        lastScanTime = Date()
        isScanning = false

        let currentSignalIds = Set(results.compactMap { r -> String? in
            guard let sig = r.signal else { return nil }
            return "\(sig.pair)|\(sig.direction.rawValue)|\(sig.timeframe)"
        })
        let newSignals = currentSignalIds.subtracting(lastAlertedSignalIds)
        if soundEnabled, !newSignals.isEmpty {
            SignalAlerter.alert()
        }
        lastAlertedSignalIds = currentSignalIds
    }

    // MARK: - History (local storage)

    func loadHistory() async {
        isLoadingHistory = true
        historyEntries = await store.load()
        stats = await store.stats()
        isLoadingHistory = false
    }

    func recordOutcome(signalId: String, outcome: String) async {
        _ = await store.updateOutcome(signalId: signalId, outcome: outcome)
        await loadHistory()
    }

    // MARK: - Auto Refresh

    func startAutoRefresh() {
        stopAutoRefresh()
        guard autoRefresh else { return }

        refreshTask = Task { [weak self] in
            while !Task.isCancelled {
                let interval = self?.autoRefreshIntervalSeconds ?? 300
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

    // MARK: - Settings

    func switchStrategy(_ name: String) {
        selectedStrategy = name
        if let profile = profiles.first(where: { $0.name == name }) {
            if !profile.timeframes.contains(selectedTimeframe) {
                selectedTimeframe = profile.defaultTimeframe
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
}
