"""Currency pair definitions and metadata."""

from dataclasses import dataclass

from config.settings import PAIRS


@dataclass
class PairInfo:
    key: str
    td_symbol: str  # Twelve Data symbol (e.g., "EUR/USD")
    yf_symbol: str  # Yahoo Finance symbol (e.g., "EURUSD=X")
    display: str
    pip_size: float

    @property
    def pip_multiplier(self) -> float:
        return 1.0 / self.pip_size


def get_pair(key: str) -> PairInfo:
    key = key.upper()
    if key not in PAIRS:
        raise ValueError(f"Unknown pair: {key}. Available: {list(PAIRS.keys())}")
    p = PAIRS[key]
    return PairInfo(
        key=key,
        td_symbol=p["td_symbol"],
        yf_symbol=p["yf_symbol"],
        display=p["display"],
        pip_size=p["pip_size"],
    )


def get_all_pairs() -> list[PairInfo]:
    return [get_pair(k) for k in PAIRS]
