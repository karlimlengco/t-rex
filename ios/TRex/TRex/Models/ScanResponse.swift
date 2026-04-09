import Foundation

// MARK: - Scan API Response

struct ScanResponse: Codable {
    let strategy: String
    let timeframe: String
    let pairs: [PairScanResult]
    let signalCount: Int
    let riskWarnings: [RiskWarning]?

    enum CodingKeys: String, CodingKey {
        case strategy, timeframe, pairs
        case signalCount = "signal_count"
        case riskWarnings = "risk_warnings"
    }
}

struct PairScanResult: Codable, Identifiable {
    var id: String { pairKey }

    let pair: String
    let pairKey: String
    let price: Double
    let priceTime: String
    let dataSource: String
    let bid: Double
    let ask: Double
    let spreadPips: Double
    let changePct: Double
    let bias: String
    let buyCount: Int
    let sellCount: Int
    let indicators: [IndicatorData]
    let signal: SignalData?

    enum CodingKeys: String, CodingKey {
        case pair
        case pairKey = "pair_key"
        case price
        case priceTime = "price_time"
        case dataSource = "data_source"
        case bid, ask
        case spreadPips = "spread_pips"
        case changePct = "change_pct"
        case bias
        case buyCount = "buy_count"
        case sellCount = "sell_count"
        case indicators, signal
    }
}

struct IndicatorData: Codable, Identifiable {
    var id: String { name }

    let name: String
    let signal: String
    let strength: Double
    let available: Bool
}

struct SignalData: Codable {
    let direction: String
    let confidence: Double
    let entryPrice: Double
    let stopLoss: Double
    let takeProfit2r: Double
    let takeProfit3r: Double

    enum CodingKeys: String, CodingKey {
        case direction, confidence
        case entryPrice = "entry_price"
        case stopLoss = "stop_loss"
        case takeProfit2r = "take_profit_2r"
        case takeProfit3r = "take_profit_3r"
    }
}

struct RiskWarning: Codable, Identifiable {
    var id: String { message }
    let message: String
}

// MARK: - History API Response

struct HistoryResponse: Codable {
    let entries: [HistoryEntry]
}

struct HistoryEntry: Codable, Identifiable {
    let id: String
    let pair: String
    let direction: String
    let timeframe: String
    let confidence: Double
    let entryPrice: Double
    let stopLoss: Double
    let takeProfit2r: Double
    let takeProfit3r: Double
    let timestamp: String
    let outcome: String?
    let outcomeNotes: String?

    enum CodingKeys: String, CodingKey {
        case id, pair, direction, timeframe, confidence
        case entryPrice = "entry_price"
        case stopLoss = "stop_loss"
        case takeProfit2r = "take_profit_2r"
        case takeProfit3r = "take_profit_3r"
        case timestamp, outcome
        case outcomeNotes = "outcome_notes"
    }
}

// MARK: - Stats API Response

struct StatsResponse: Codable {
    let total: Int
    let wins: Int
    let losses: Int
    let winRate: Double
    let pending: Int

    enum CodingKeys: String, CodingKey {
        case total, wins, losses
        case winRate = "win_rate"
        case pending
    }
}

// MARK: - Outcome Request

struct OutcomeRequest: Codable {
    let id: String
    let outcome: String
    let notes: String?
}
