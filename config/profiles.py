"""Strategy profiles — different parameter sets for different trading styles."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class StrategyProfile:
    """A complete set of parameters for a trading strategy."""

    name: str
    display_name: str

    # Indicator weights (must sum to 1.0)
    indicator_weights: dict[str, float]

    # Scoring thresholds
    min_confidence: int
    confluence_bonus_min: int
    confluence_bonus_multiplier: float
    opposing_penalty_threshold: int
    opposing_penalty_multiplier: float

    # Risk management
    atr_sl_multiplier: float
    min_sl_atr_fraction: float
    rr_ratios: tuple[float, ...]

    # Timeframes available for this strategy
    timeframes: list[str] = field(default_factory=list)
    default_timeframe: str = "1h"

    # Refresh intervals per timeframe (seconds)
    refresh_intervals: dict[str, int] = field(default_factory=dict)

    # Whether to disable history learning penalty (scalps have many small losses)
    disable_history_penalty: bool = False

    # Trend alignment penalty multiplier (1.0 = no penalty)
    trend_penalty_multiplier: float = 0.80

    # Cooldown: minutes to suppress opposite-direction signal for the same pair
    signal_cooldown_minutes: int = 30

    # Scalp-specific indicator overrides
    rsi_period: int = 14
    rsi_overbought: int = 70
    rsi_oversold: int = 30

    # Market filters: block signals during news / session-open windows
    market_filters_enabled: bool = True


SWING = StrategyProfile(
    name="swing",
    display_name="Swing / Intraday",
    indicator_weights={
        "rsi": 0.10,
        "macd": 0.20,
        "bollinger": 0.10,
        "ema_short": 0.10,
        "ema_long": 0.10,
        "support_resistance": 0.10,
        "volume": 0.05,
        "news": 0.15,
        "candlestick": 0.10,
    },
    min_confidence=50,
    confluence_bonus_min=5,
    confluence_bonus_multiplier=1.1,
    opposing_penalty_threshold=2,
    opposing_penalty_multiplier=0.75,
    atr_sl_multiplier=2.0,
    min_sl_atr_fraction=1.0,
    rr_ratios=(2.0, 3.0),
    timeframes=["15m", "1h", "4h", "1d"],
    default_timeframe="1h",
    refresh_intervals={"15m": 60, "1h": 60, "4h": 120, "1d": 300},
    disable_history_penalty=False,
    trend_penalty_multiplier=0.80,
)

SCALP = StrategyProfile(
    name="scalp",
    display_name="Scalp",
    indicator_weights={
        "rsi": 0.12,               # RSI(7) — fast mean reversion
        "macd": 0.08,              # momentum confirmation
        "bollinger": 0.18,         # primary: BB touch + squeeze
        "stochastic": 0.12,        # %K/%D crossover timing
        "ema_short": 0.08,         # 9/21 trend direction
        "ema_long": 0.05,          # higher-TF trend alignment filter
        "support_resistance": 0.05,
        "volume": 0.10,            # volume spike confirms entry
        "momentum_shift": 0.12,    # V-reversal / momentum shift detection
        "news": 0.00,              # too slow for scalps
        "candlestick": 0.10,
    },
    min_confidence=45,              # raised — wider stops need higher quality signals
    confluence_bonus_min=4,         # need 4+ agreeing indicators
    confluence_bonus_multiplier=1.15,
    opposing_penalty_threshold=2,
    opposing_penalty_multiplier=0.70,  # harsher penalty for conflicting indicators
    atr_sl_multiplier=2.0,         # wider stop: 2x ATR — stops getting hit too often at 1.5x
    min_sl_atr_fraction=1.0,       # minimum 1x ATR stop — never tighter
    rr_ratios=(1.5, 2.0),         # quick TP: 1.5:1 and 2:1
    timeframes=["1m", "5m", "15m"],
    default_timeframe="5m",
    refresh_intervals={"1m": 60, "5m": 60, "15m": 60},
    disable_history_penalty=True,
    trend_penalty_multiplier=0.85,  # re-enabled: penalize counter-trend scalps
    signal_cooldown_minutes=5,
    rsi_period=7,                   # faster RSI for scalp
    rsi_overbought=75,              # tighter bands for faster signals
    rsi_oversold=25,
)

PROFILES: dict[str, StrategyProfile] = {
    "swing": SWING,
    "scalp": SCALP,
}

DEFAULT_PROFILE = SWING


def get_profile(name: str) -> StrategyProfile:
    """Get a strategy profile by name. Raises ValueError if not found."""
    if name not in PROFILES:
        valid = ", ".join(PROFILES.keys())
        raise ValueError(f"Unknown strategy '{name}'. Valid: {valid}")
    return PROFILES[name]
