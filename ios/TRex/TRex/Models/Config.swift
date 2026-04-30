import Foundation

// MARK: - Built-in Pairs

let ALL_PAIRS: [PairConfig] = [
    PairConfig(key: "EURUSD", display: "EUR/USD", tdSymbol: "EUR/USD", pipSize: 0.0001),
    PairConfig(key: "GBPUSD", display: "GBP/USD", tdSymbol: "GBP/USD", pipSize: 0.0001),
    PairConfig(key: "BTCUSD", display: "BTC/USD", tdSymbol: "BTC/USD", pipSize: 1.0),
    PairConfig(key: "XAUUSD", display: "XAU/USD", tdSymbol: "XAU/USD", pipSize: 0.01),
]

// MARK: - Built-in Profiles

let SWING_PROFILE = StrategyProfile(
    name: "swing",
    displayName: "Swing / Intraday",
    indicatorWeights: [
        "rsi": 0.10, "macd": 0.20, "bollinger": 0.10,
        "ema_short": 0.10, "ema_long": 0.10, "support_resistance": 0.10,
        "volume": 0.05, "candlestick": 0.10,
    ],
    minConfidence: 50,
    confluenceBonusMin: 5,
    confluenceBonusMultiplier: 1.1,
    opposingPenaltyThreshold: 2,
    opposingPenaltyMultiplier: 0.75,
    atrSlMultiplier: 2.0,
    minSlAtrFraction: 1.0,
    rrRatios: (2.0, 3.0),
    timeframes: ["15m", "1h", "4h", "1d"],
    defaultTimeframe: "1h",
    refreshIntervals: ["15m": 60, "1h": 60, "4h": 120, "1d": 300],
    trendPenaltyMultiplier: 0.80
)

let SCALP_PROFILE = StrategyProfile(
    name: "scalp",
    displayName: "Scalp",
    indicatorWeights: [
        "rsi": 0.15, "macd": 0.15, "bollinger": 0.20,
        "ema_short": 0.20, "ema_long": 0.00, "support_resistance": 0.10,
        "volume": 0.10, "candlestick": 0.10,
    ],
    minConfidence: 40,
    confluenceBonusMin: 3,
    confluenceBonusMultiplier: 1.15,
    opposingPenaltyThreshold: 2,
    opposingPenaltyMultiplier: 0.80,
    atrSlMultiplier: 1.0,
    minSlAtrFraction: 0.5,
    rrRatios: (1.5, 2.0),
    timeframes: ["1m", "5m", "15m"],
    defaultTimeframe: "5m",
    refreshIntervals: ["1m": 60, "5m": 60, "15m": 60],
    trendPenaltyMultiplier: 1.0
)

let ALL_PROFILES: [StrategyProfile] = [SWING_PROFILE, SCALP_PROFILE]

// MARK: - Twelve Data Timeframe Map

let TD_TIMEFRAME_MAP: [String: (interval: String, outputsize: Int)] = [
    "1m": ("1min", 300),
    "5m": ("5min", 300),
    "15m": ("15min", 300),
    "1h": ("1h", 500),
    "4h": ("4h", 300),
    "1d": ("1day", 300),
]
