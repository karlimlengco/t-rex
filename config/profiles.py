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
        "rsi": 0.15,
        "macd": 0.15,
        "bollinger": 0.20,
        "ema_short": 0.20,
        "ema_long": 0.00,          # ignore long-term trend for scalps
        "support_resistance": 0.10,
        "volume": 0.10,            # volume spikes are key for scalps
        "news": 0.00,              # too slow for scalps
        "candlestick": 0.10,
    },
    min_confidence=40,              # lower threshold — more signals
    confluence_bonus_min=3,         # fewer indicators needed for confluence
    confluence_bonus_multiplier=1.15,
    opposing_penalty_threshold=2,
    opposing_penalty_multiplier=0.80,
    atr_sl_multiplier=1.0,         # tight stop: 1x ATR
    min_sl_atr_fraction=0.5,       # allow very tight stops
    rr_ratios=(1.5, 2.0),         # quick TP: 1.5:1 and 2:1
    timeframes=["1m", "5m", "15m"],
    default_timeframe="5m",
    refresh_intervals={"1m": 60, "5m": 60, "15m": 60},
    disable_history_penalty=True,   # scalps have many small losses — don't penalize
    trend_penalty_multiplier=1.0,   # no trend penalty — scalps trade both ways
    signal_cooldown_minutes=5,      # shorter cooldown for scalps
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
