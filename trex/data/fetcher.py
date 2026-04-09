"""Data acquisition — Twelve Data (real-time) with Yahoo Finance fallback."""

import time

import pandas as pd
import yfinance as yf
from twelvedata import TDClient

from config.settings import TWELVE_DATA_API_KEY, YF_TIMEFRAME_MAP
from trex.data.pairs import PairInfo


# Twelve Data timeframe mapping
TD_TIMEFRAME_MAP = {
    "1m": {"interval": "1min", "outputsize": 300},
    "5m": {"interval": "5min", "outputsize": 300},
    "15m": {"interval": "15min", "outputsize": 300},
    "1h": {"interval": "1h", "outputsize": 500},
    "4h": {"interval": "4h", "outputsize": 300},
    "1d": {"interval": "1day", "outputsize": 300},
}

# Retry TD after 60s instead of giving up for the whole session
_TD_BACKOFF_SECS = 60


class DataFetcher:
    def __init__(self, yahoo_only: bool = False):
        self._cache: dict[str, pd.DataFrame] = {}
        self._td_client: TDClient | None = None
        self._td_backoff_until: float = 0  # timestamp when TD becomes available again
        self._yahoo_only: bool = yahoo_only  # Skip Twelve Data entirely (e.g. paper trading)
        self._sources: dict[str, str] = {}  # per-pair source tracking

    def _get_td_client(self) -> TDClient | None:
        """Get Twelve Data client if API key is set."""
        if self._yahoo_only:
            return None
        if self._td_backoff_until and time.monotonic() < self._td_backoff_until:
            return None
        if not TWELVE_DATA_API_KEY:
            return None
        if self._td_client is None:
            self._td_client = TDClient(apikey=TWELVE_DATA_API_KEY)
        return self._td_client

    def _fetch_twelve_data(self, pair: PairInfo, timeframe: str) -> pd.DataFrame | None:
        """Try fetching from Twelve Data. Returns None on failure."""
        client = self._get_td_client()
        if not client:
            return None

        if timeframe not in TD_TIMEFRAME_MAP:
            return None

        td_params = TD_TIMEFRAME_MAP[timeframe]

        try:
            ts = client.time_series(
                symbol=pair.td_symbol,
                interval=td_params["interval"],
                outputsize=td_params["outputsize"],
                timezone="UTC",
            )
            df = ts.as_pandas()

            if df is None or df.empty:
                return None

            # Check for API error (Twelve Data returns error in data sometimes)
            if "code" in df.columns or len(df) < 10:
                return None

            # Standardize column names (TD uses lowercase)
            col_map = {}
            for col in df.columns:
                lower = col.lower()
                if lower == "open":
                    col_map[col] = "Open"
                elif lower == "high":
                    col_map[col] = "High"
                elif lower == "low":
                    col_map[col] = "Low"
                elif lower == "close":
                    col_map[col] = "Close"
                elif lower == "volume":
                    col_map[col] = "Volume"

            df = df.rename(columns=col_map)

            # Ensure required columns exist
            required = ["Open", "High", "Low", "Close"]
            if not all(c in df.columns for c in required):
                return None

            if "Volume" not in df.columns:
                df["Volume"] = 0

            df = df[["Open", "High", "Low", "Close", "Volume"]].copy()

            # TD returns newest first — reverse to chronological
            df = df.sort_index()

            # Convert to float
            for col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce")

            df.dropna(inplace=True)

            self._sources[pair.key] = "TD"
            return df

        except Exception as e:
            err_str = str(e).lower()
            if "429" in err_str or "limit" in err_str or "quota" in err_str:
                self._td_backoff_until = time.monotonic() + _TD_BACKOFF_SECS
                print(f"[info] Twelve Data rate-limited, retrying in {_TD_BACKOFF_SECS}s")
            return None

    def _fetch_yahoo(self, pair: PairInfo, timeframe: str) -> pd.DataFrame:
        """Fetch from Yahoo Finance (fallback)."""
        if timeframe not in YF_TIMEFRAME_MAP:
            raise ValueError(f"Unsupported timeframe: {timeframe}")

        yf_params = YF_TIMEFRAME_MAP[timeframe]
        ticker = yf.Ticker(pair.yf_symbol)
        df = ticker.history(interval=yf_params["interval"], period=yf_params["period"])

        if df.empty:
            raise ValueError(f"No data returned for {pair.display} ({timeframe})")

        df = df[["Open", "High", "Low", "Close", "Volume"]].copy()
        df.dropna(inplace=True)

        # Resample for 4h timeframe (Yahoo doesn't support 4h natively)
        if timeframe == "4h":
            df = df.resample("4h").agg({
                "Open": "first",
                "High": "max",
                "Low": "min",
                "Close": "last",
                "Volume": "sum",
            }).dropna()

        self._sources[pair.key] = "YF"
        return df

    def fetch(self, pair: PairInfo, timeframe: str) -> pd.DataFrame:
        """Fetch data — tries Twelve Data first, falls back to Yahoo."""
        cache_key = f"{pair.key}_{timeframe}"
        if cache_key in self._cache:
            return self._cache[cache_key]

        # Try Twelve Data first
        df = self._fetch_twelve_data(pair, timeframe)

        # Fall back to Yahoo Finance
        if df is None or df.empty:
            df = self._fetch_yahoo(pair, timeframe)

        self._cache[cache_key] = df
        return df

    def fetch_multi(self, pairs: list[PairInfo], timeframe: str) -> dict[str, pd.DataFrame]:
        results = {}
        for pair in pairs:
            try:
                results[pair.key] = self.fetch(pair, timeframe)
            except ValueError as e:
                print(f"[warning] {e}")
        return results

    def fetch_quote(self, pair: PairInfo) -> dict:
        """Fetch real-time bid/ask quote. Returns {"bid": float, "ask": float} or empty."""
        # Try Twelve Data first
        quote = self._fetch_quote_twelve_data(pair)
        if quote:
            return quote

        # Fall back to Yahoo
        return self._fetch_quote_yahoo(pair)

    def _fetch_quote_twelve_data(self, pair: PairInfo) -> dict:
        client = self._get_td_client()
        if not client:
            return {}
        try:
            price = client.price(symbol=pair.td_symbol)
            data = price.as_json()
            if data and "price" in data:
                p = float(data["price"])
                # TD free tier doesn't have bid/ask — estimate from price + typical spread
                spread = pair.pip_size * 2  # ~2 pip spread estimate
                self._sources[pair.key] = "TD"
                return {"bid": round(p - spread / 2, 6), "ask": round(p + spread / 2, 6)}
        except Exception:
            pass
        return {}

    def _fetch_quote_yahoo(self, pair: PairInfo) -> dict:
        try:
            ticker = yf.Ticker(pair.yf_symbol)
            info = ticker.info
            bid = info.get("bid", 0)
            ask = info.get("ask", 0)
            if bid and ask and bid > 0 and ask > 0:
                self._sources[pair.key] = "YF"
                return {"bid": float(bid), "ask": float(ask)}
            # Fallback: use last close with estimated spread
            price = info.get("regularMarketPrice") or info.get("previousClose", 0)
            if price:
                spread = pair.pip_size * 2
                self._sources[pair.key] = "YF"
                return {"bid": round(float(price) - spread / 2, 6), "ask": round(float(price) + spread / 2, 6)}
        except Exception:
            pass
        return {}

    def fetch_quotes_multi(self, pairs: list[PairInfo]) -> dict[str, dict]:
        results = {}
        for pair in pairs:
            results[pair.key] = self.fetch_quote(pair)
        return results

    def clear_cache(self):
        self._cache.clear()

    def source_for(self, pair_key: str) -> str:
        """Return which data source was used for a specific pair."""
        return self._sources.get(pair_key, "TD")

    @property
    def data_source(self) -> str:
        """Return last used source (backward compat). Prefer source_for()."""
        if self._sources:
            return next(reversed(self._sources.values()))
        return "unknown"
