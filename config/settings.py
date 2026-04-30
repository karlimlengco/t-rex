"""T-Rex Forex Signal Engine - Configuration"""

import os

from dotenv import load_dotenv

load_dotenv()

# Twelve Data API (real-time, 800 calls/day free)
TWELVE_DATA_API_KEY = os.environ.get("TWELVE_DATA_API_KEY", "")

# Currency pairs
# td_symbol = Twelve Data format, yf_symbol = Yahoo Finance fallback format
PAIRS = {
    "EURUSD": {"td_symbol": "EUR/USD", "yf_symbol": "EURUSD=X", "display": "EUR/USD", "pip_size": 0.0001, "default_checked": False},
    "GBPUSD": {"td_symbol": "GBP/USD", "yf_symbol": "GBPUSD=X", "display": "GBP/USD", "pip_size": 0.0001, "default_checked": False},
    "BTCUSD": {"td_symbol": "BTC/USD", "yf_symbol": "BTC-USD", "display": "BTC/USD", "pip_size": 1.0, "default_checked": False},
    "XAUUSD": {"td_symbol": "XAU/USD", "yf_symbol": "GC=F", "display": "XAU/USD", "pip_size": 0.01, "default_checked": False},
}

TIMEFRAMES = ["1m", "5m", "15m", "1h", "4h", "1d"]
DEFAULT_TIMEFRAME = "1h"

# Indicator parameters
RSI_PERIOD = 14
RSI_OVERBOUGHT = 70
RSI_OVERSOLD = 30

MACD_FAST = 12
MACD_SLOW = 26
MACD_SIGNAL = 9

BB_PERIOD = 20
BB_STD_DEV = 2.0

EMA_FAST_SHORT = 9
EMA_SLOW_SHORT = 21
EMA_FAST_LONG = 50
EMA_SLOW_LONG = 200

SR_LOOKBACK = 100
SR_TOLERANCE_ATR_MULT = 0.3
SR_MIN_TOUCHES = 2

VOLUME_MA_PERIOD = 20

ATR_PERIOD = 14
ATR_SL_MULTIPLIER = 2.0

# Scoring weights (must sum to 1.0)
INDICATOR_WEIGHTS = {
    "rsi": 0.10,
    "macd": 0.20,
    "bollinger": 0.10,
    "ema_short": 0.10,
    "ema_long": 0.10,
    "support_resistance": 0.10,
    "volume": 0.05,
    "news": 0.15,
    "candlestick": 0.10,
}

# Signal thresholds
MIN_CONFIDENCE = 50  # minimum confidence % to emit a signal
CONFLUENCE_BONUS_MIN_INDICATORS = 5  # indicators needed for confluence bonus
CONFLUENCE_BONUS_MULTIPLIER = 1.1

# Opposing signal penalty — applied when strong indicators disagree with the dominant direction
OPPOSING_PENALTY_THRESHOLD = 2  # number of opposing indicators to trigger penalty
OPPOSING_PENALTY_MULTIPLIER = 0.75  # confidence multiplier when penalty triggers

# Risk-reward ratios
RR_RATIOS = [2.0, 3.0]

# yfinance timeframe mapping
YF_TIMEFRAME_MAP = {
    "1m": {"interval": "1m", "period": "7d"},
    "5m": {"interval": "5m", "period": "60d"},
    "15m": {"interval": "15m", "period": "5d"},
    "1h": {"interval": "1h", "period": "30d"},
    "4h": {"interval": "1h", "period": "60d"},  # resample from 1h
    "1d": {"interval": "1d", "period": "1y"},
}

# AI Analyst settings (Ollama local LLM)
AI_MODEL = "qwen2.5:3b"  # Fast, fits 4GB RAM
AI_MODEL_DEEP = "qwen2.5:3b"  # Same model for deep analysis
OLLAMA_HOST = "http://localhost:11434"  # Ollama server address

# News sentiment settings
NEWS_FEEDS = [
    "https://www.forexlive.com/feed",
    "https://www.fxstreet.com/rss",
]

# Social/community sentiment feeds (Reddit RSS — no API key needed)
SOCIAL_FEEDS = [
    "https://www.reddit.com/r/Forex/hot.json?limit=15",
    "https://www.reddit.com/r/wallstreetbets/search.json?q=forex+OR+dollar+OR+usd+OR+eurusd+OR+gbpusd&sort=new&limit=10&t=day",
]
SOCIAL_CACHE_SECONDS = 600  # cache social for 10 minutes
NEWS_CACHE_SECONDS = 300  # cache news for 5 minutes
NEWS_MAX_HEADLINES = 20  # max headlines to analyze
NEWS_USD_KEYWORDS = [
    "dollar", "usd", "fed", "fomc", "powell", "rates", "inflation", "cpi", "ppi",
    "nfp", "payrolls", "gdp", "treasury", "tariff", "trade war", "trump",
    "sanctions", "trade deal", "trade deficit", "import", "export", "duty",
    "eur/usd", "eurusd", "gbp/usd", "gbpusd", "forex",
    "bitcoin", "btc", "btcusd", "btc/usd", "crypto", "halving", "satoshi",
]

# Economic calendar (high-impact news filter) — ForexFactory weekly XML feed
ECONOMIC_CALENDAR_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.xml"
ECONOMIC_CALENDAR_CACHE_SECONDS = 1800  # 30 minutes — calendar data changes slowly
HIGH_IMPACT_LEVELS = {"high"}            # impact strings (lower-cased) treated as blocking

# Block trades around scheduled high-impact releases (NFP, CPI, FOMC, ECB, BoE, ...)
NEWS_FILTER_ENABLED = True
NEWS_FILTER_WINDOW_MINUTES = 30  # ± minutes around event time

# Block trades during session-open volatility (first N minutes of each session)
SESSION_FILTER_ENABLED = True
SESSION_OPEN_WINDOW_MINUTES = 15
# Session opens in UTC (winter / standard time — adjust if you trade through DST shifts)
SESSION_OPENS_UTC = {
    "Sydney":   (22, 0),
    "Tokyo":    (0, 0),
    "London":   (8, 0),
    "New York": (13, 0),
}

# Signal history (journal for AI learning)
SIGNAL_HISTORY_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "signal_history.json")
SIGNAL_HISTORY_MAX = 200  # max entries to keep
SIGNAL_HISTORY_AI_LIMIT = 10  # recent signals to include in AI prompts

# Notifications — macOS native alerts on new signals
NOTIFICATIONS_ENABLED = True

# Dashboard refresh intervals (seconds)
REFRESH_INTERVALS = {
    "1m": 60,
    "5m": 60,
    "15m": 60,
    "1h": 60,
    "4h": 120,
    "1d": 300,
}
