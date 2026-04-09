"""Signal and indicator result data structures."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum


class Direction(Enum):
    BUY = "BUY"
    SELL = "SELL"
    NEUTRAL = "NEUTRAL"


@dataclass
class IndicatorResult:
    name: str
    signal: Direction
    strength: float  # 0.0 to 1.0
    value: dict = field(default_factory=dict)

    def __str__(self):
        arrow = {"BUY": "▲", "SELL": "▼", "NEUTRAL": "—"}[self.signal.value]
        return f"{self.name}({arrow}{self.strength:.1f})"


@dataclass
class Signal:
    pair: str
    direction: Direction
    entry_price: float
    stop_loss: float
    take_profit_2r: float
    take_profit_3r: float
    confidence: float  # 0-100
    timeframe: str
    timestamp: datetime
    indicator_details: list[IndicatorResult] = field(default_factory=list)

    @property
    def risk_pips(self) -> float:
        return abs(self.entry_price - self.stop_loss)

    @property
    def direction_str(self) -> str:
        return self.direction.value
