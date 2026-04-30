import Foundation

// MARK: - Direction

enum Direction: String, Codable {
    case buy = "BUY"
    case sell = "SELL"
    case neutral = "NEUTRAL"
}

// MARK: - Indicator Result

struct IndicatorResult: Identifiable {
    var id: String { name }
    let name: String
    let signal: Direction
    let strength: Double
    let value: [String: Double]
}

// MARK: - Signal

struct Signal: Identifiable {
    let id = UUID()
    let pair: String
    let direction: Direction
    let entryPrice: Double
    let stopLoss: Double
    let takeProfit2r: Double
    let takeProfit3r: Double
    let confidence: Double
    let timeframe: String
    let timestamp: Date
    let indicators: [IndicatorResult]
}

// MARK: - OHLCV Bar

struct OHLCVBar {
    let open: Double
    let high: Double
    let low: Double
    let close: Double
    let volume: Double
}

// MARK: - Twelve Data API Response

struct TDTimeSeriesResponse: Codable {
    let values: [TDBar]?
    let status: String?
    let code: Int?
    let message: String?
}

struct TDBar: Codable {
    let datetime: String
    let open: String
    let high: String
    let low: String
    let close: String
    let volume: String?
}

struct TDPriceResponse: Codable {
    let price: String?
    let code: Int?
}

// MARK: - Pair Config

struct PairConfig: Identifiable {
    var id: String { key }
    let key: String
    let display: String
    let tdSymbol: String
    let pipSize: Double
}

// MARK: - Strategy Profile

struct StrategyProfile: Identifiable {
    var id: String { name }
    let name: String
    let displayName: String
    let indicatorWeights: [String: Double]
    let minConfidence: Double
    let confluenceBonusMin: Int
    let confluenceBonusMultiplier: Double
    let opposingPenaltyThreshold: Int
    let opposingPenaltyMultiplier: Double
    let atrSlMultiplier: Double
    let minSlAtrFraction: Double
    let rrRatios: (Double, Double)
    let timeframes: [String]
    let defaultTimeframe: String
    let refreshIntervals: [String: Int]
    let trendPenaltyMultiplier: Double
}

// MARK: - Scan Result (for UI)

struct PairScanResult: Identifiable {
    var id: String { pair.key }
    let pair: PairConfig
    var price: Double = 0
    var changePct: Double = 0
    var bid: Double = 0
    var ask: Double = 0
    var spreadPips: Double = 0
    var dataSource: String = "TD"
    var priceTime: String = ""
    var indicators: [IndicatorResult] = []
    var signal: Signal? = nil
    var buyCount: Int = 0
    var sellCount: Int = 0
    var bias: String = "NEUTRAL"
}

// MARK: - History Entry

struct HistoryEntry: Identifiable, Codable {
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
    var outcome: String?
    var outcomeNotes: String?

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

// MARK: - Stats

struct StatsData {
    var total: Int = 0
    var wins: Int = 0
    var losses: Int = 0
    var winRate: Double = 0
    var pending: Int = 0
}
