"""News sentiment indicator — analyzes forex headlines for USD bias.

Uses Ollama local LLM for sentiment analysis. Falls back to keyword-based
scoring if Ollama is unavailable. Headlines come from RSS feeds configured
in settings (ForexLive, FXStreet, etc.).
"""

from config.settings import AI_MODEL, OLLAMA_HOST
from trex.data.news_fetcher import NewsFetcher, NewsItem
from trex.engine.signal import Direction, IndicatorResult

_fetcher = NewsFetcher()

# Keyword-based fallback sentiment scoring
_BULLISH_USD = [
    "rate hike", "hawkish", "strong dollar", "dollar rally", "dollar surge",
    "usd rises", "usd gains", "dollar climbs", "fed tightening",
    "higher rates", "inflation hot", "cpi beats", "nfp beats",
    "tariff", "tariffs", "trade war", "import duty", "sanctions",
    "trump tariff", "reciprocal tariff", "trade deficit narrows",
]

_BEARISH_USD = [
    "rate cut", "dovish", "weak dollar", "dollar falls", "dollar drops",
    "usd falls", "usd drops", "dollar slips", "fed easing",
    "lower rates", "inflation cools", "cpi misses", "nfp misses",
    "recession", "slowdown", "trade deal", "tariff pause", "tariff delay",
    "tariff exemption", "trade agreement", "de-escalation",
]


def _keyword_sentiment(headlines: list[NewsItem]) -> tuple[float, float, list[str]]:
    """Simple keyword-based sentiment. Returns (bullish_score, bearish_score, matched_headlines)."""
    bullish = 0.0
    bearish = 0.0
    matched = []

    for item in headlines:
        title_lower = item.title.lower()
        b = sum(1 for kw in _BULLISH_USD if kw in title_lower)
        s = sum(1 for kw in _BEARISH_USD if kw in title_lower)

        if b > 0 or s > 0:
            matched.append(item.title)

        bullish += b
        bearish += s

    return bullish, bearish, matched


def _ollama_sentiment(headlines: list[NewsItem]) -> dict | None:
    """Use Ollama LLM for sentiment analysis. Returns None if unavailable."""
    try:
        import ollama

        client = ollama.Client(host=OLLAMA_HOST)
        client.list()  # verify running
    except Exception:
        return None

    titles = "\n".join(f"- {h.title}" for h in headlines[:15])

    prompt = f"""Analyze these forex/economic news headlines and determine their impact on the US Dollar (USD).

Headlines:
{titles}

Respond with ONLY a JSON object (no markdown, no explanation):
{{"usd_sentiment": "BULLISH" or "BEARISH" or "NEUTRAL", "strength": 0.0 to 1.0, "reason": "one sentence summary"}}

Rules:
- Tariffs/trade wars are BULLISH for USD (safe haven + retaliation fear)
- Rate hikes/hawkish Fed are BULLISH for USD
- Rate cuts/dovish Fed are BEARISH for USD
- Trade deals/tariff pauses are BEARISH for USD (risk-on = USD sells off)
- If mixed or unclear, say NEUTRAL with low strength"""

    try:
        import json
        import re

        response = ollama.Client(host=OLLAMA_HOST).chat(
            model=AI_MODEL,
            messages=[{"role": "user", "content": prompt}],
            options={"temperature": 0.1, "num_predict": 200},
        )

        text = response.message.content.strip()
        # Handle potential markdown wrapping
        if "```" in text:
            text = text.split("```")[1]
            if text.startswith("json"):
                text = text[4:]
        # Try to find JSON object in response
        match = re.search(r'\{[^{}]+\}', text)
        if match:
            text = match.group()
        result = json.loads(text)

        # Validate required fields
        if "usd_sentiment" not in result:
            return None
        return result
    except Exception:
        return None


def calculate() -> IndicatorResult:
    """Calculate news sentiment indicator for USD pairs (news + social)."""
    headlines = _fetcher.fetch_relevant()
    social = _fetcher.fetch_social_relevant()

    # Merge social posts into headlines (tagged with source)
    all_headlines = headlines + social

    if not all_headlines:
        return IndicatorResult(
            name="news",
            signal=Direction.NEUTRAL,
            strength=0.0,
            value={"available": False, "reason": "no relevant headlines found"},
        )

    # Try Ollama first, fall back to keyword analysis
    llm_result = _ollama_sentiment(all_headlines)

    if llm_result:
        sentiment = llm_result.get("usd_sentiment", "NEUTRAL").upper()
        strength = min(1.0, max(0.0, float(llm_result.get("strength", 0.0))))
        reason = llm_result.get("reason", "")
        method = "llm"
    else:
        # Keyword fallback
        bullish, bearish, matched = _keyword_sentiment(all_headlines)
        total = bullish + bearish

        if total == 0:
            return IndicatorResult(
                name="news",
                signal=Direction.NEUTRAL,
                strength=0.0,
                value={
                    "available": True,
                    "headline_count": len(headlines),
                    "relevant_count": 0,
                    "method": "keyword",
                    "reason": "No sentiment-bearing headlines found",
                },
            )

        if bullish > bearish:
            sentiment = "BULLISH"
            strength = min(1.0, (bullish - bearish) / max(total, 1) * 1.5)
        elif bearish > bullish:
            sentiment = "BEARISH"
            strength = min(1.0, (bearish - bullish) / max(total, 1) * 1.5)
        else:
            sentiment = "NEUTRAL"
            strength = 0.0

        reason = f"{int(bullish)} bullish vs {int(bearish)} bearish keyword matches"
        method = "keyword"

    # USD bullish → SELL EUR/USD, SELL GBP/USD (USD strengthens, pairs fall)
    # USD bearish → BUY EUR/USD, BUY GBP/USD (USD weakens, pairs rise)
    # This is because EUR/USD and GBP/USD are quoted as foreign/USD
    if sentiment == "BULLISH":
        signal = Direction.SELL  # Strong USD = pairs go down
    elif sentiment == "BEARISH":
        signal = Direction.BUY  # Weak USD = pairs go up
    else:
        signal = Direction.NEUTRAL

    return IndicatorResult(
        name="news",
        signal=signal,
        strength=strength,
        value={
            "available": True,
            "headline_count": len(headlines),
            "social_count": len(social),
            "usd_sentiment": sentiment,
            "method": method,
            "reason": reason,
            "top_headlines": [h.title for h in all_headlines[:5]],
        },
    )
