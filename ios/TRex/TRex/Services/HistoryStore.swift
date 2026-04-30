import Foundation

/// Local JSON file storage for signal history — persists to app Documents directory.
actor HistoryStore {
    private let fileURL: URL
    private let maxEntries = 200

    init() {
        let docs = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0]
        fileURL = docs.appendingPathComponent("signal_history.json")
    }

    func load() -> [HistoryEntry] {
        guard let data = try? Data(contentsOf: fileURL),
              let entries = try? JSONDecoder().decode([HistoryEntry].self, from: data) else {
            return []
        }
        return entries
    }

    func save(_ signal: Signal) -> String {
        var entries = load()
        let id = String(UUID().uuidString.prefix(8)).lowercased()

        let entry = HistoryEntry(
            id: id,
            pair: signal.pair,
            direction: signal.direction.rawValue,
            timeframe: signal.timeframe,
            confidence: signal.confidence,
            entryPrice: signal.entryPrice,
            stopLoss: signal.stopLoss,
            takeProfit2r: signal.takeProfit2r,
            takeProfit3r: signal.takeProfit3r,
            timestamp: ISO8601DateFormatter().string(from: signal.timestamp),
            outcome: nil,
            outcomeNotes: nil
        )

        // Dedup check
        for existing in entries.prefix(5) {
            if existing.pair == signal.pair
                && existing.direction == signal.direction.rawValue
                && existing.timeframe == signal.timeframe
                && abs(existing.entryPrice - signal.entryPrice) < signal.entryPrice * 0.001 {
                return existing.id
            }
        }

        entries.insert(entry, at: 0)
        if entries.count > maxEntries {
            entries = Array(entries.prefix(maxEntries))
        }

        write(entries)
        return id
    }

    func updateOutcome(signalId: String, outcome: String) -> Bool {
        var entries = load()
        guard let idx = entries.firstIndex(where: { $0.id == signalId }) else { return false }
        entries[idx].outcome = outcome
        write(entries)
        return true
    }

    func stats() -> StatsData {
        let entries = load()
        let completed = entries.filter { $0.outcome != nil }
        let wins = completed.filter { ["WIN_2R", "WIN_3R", "BREAKEVEN"].contains($0.outcome) }.count
        let losses = completed.filter { ["STOPPED_OUT", "EXPIRED"].contains($0.outcome) }.count
        let pending = entries.filter { $0.outcome == nil }.count
        let total = completed.count
        let winRate = total > 0 ? Double(wins) / Double(total) * 100 : 0

        return StatsData(total: total, wins: wins, losses: losses, winRate: winRate, pending: pending)
    }

    private func write(_ entries: [HistoryEntry]) {
        guard let data = try? JSONEncoder().encode(entries) else { return }
        try? data.write(to: fileURL)
    }
}
