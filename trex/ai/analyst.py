"""AI-powered forex trade analyst using Ollama (local LLM)."""

import ollama

from config.settings import AI_MODEL, AI_MODEL_DEEP, OLLAMA_HOST
from trex.ai.prompts import (
    DEEP_ANALYSIS_TEMPLATE,
    GATE_SIGNAL_TEMPLATE,
    NO_SIGNAL_TEMPLATE,
    SIGNAL_ANALYSIS_TEMPLATE,
    SYSTEM_PROMPT,
)
from trex.data.signal_store import SignalStore
from trex.engine.signal import IndicatorResult, Signal


def _get_client() -> ollama.Client:
    """Get Ollama client, verify server is running."""
    client = ollama.Client(host=OLLAMA_HOST)
    try:
        client.list()
    except Exception:
        raise ConnectionError(
            f"Ollama is not running. Start it first:\n"
            f"  1. Install: https://ollama.com/download\n"
            f"  2. Run: ollama serve\n"
            f"  3. Pull model: ollama pull {AI_MODEL}"
        )
    return client


def _ensure_model(client: ollama.Client, model: str):
    """Pull model if not already downloaded."""
    models = client.list()
    installed = [m.model for m in models.models]
    # Check both exact name and with :latest suffix
    if model not in installed and f"{model}:latest" not in installed:
        raise ConnectionError(
            f"Model '{model}' not found. Pull it first:\n"
            f"  ollama pull {model}"
        )


def _chat(prompt: str, model: str) -> str:
    """Send a prompt to Ollama and return the response."""
    client = _get_client()
    _ensure_model(client, model)

    response = client.chat(
        model=model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        options={
            "temperature": 0.3,
            "num_predict": 800,
        },
    )

    return response.message.content


def _format_indicator_breakdown(indicators: list[IndicatorResult]) -> str:
    lines = []
    for ind in indicators:
        direction = ind.signal.value
        if ind.value.get("available") is False:
            lines.append(f"- **{ind.name}**: unavailable (no data)")
            continue

        details = []
        for k, v in ind.value.items():
            if k == "available":
                continue
            if isinstance(v, float):
                details.append(f"{k}={v:.5f}")
            else:
                details.append(f"{k}={v}")

        detail_str = ", ".join(details) if details else ""
        lines.append(
            f"- **{ind.name}**: {direction} (strength: {ind.strength:.2f}) — {detail_str}"
        )

    return "\n".join(lines)


def analyze_signal(signal: Signal, model: str | None = None) -> str:
    """Generate AI analysis for a specific trade signal."""
    indicator_breakdown = _format_indicator_breakdown(signal.indicator_details)
    sl_pips = abs(signal.entry_price - signal.stop_loss)

    if "JPY" in signal.pair:
        sl_pips *= 100
    else:
        sl_pips *= 10000

    decimals = 3 if "JPY" in signal.pair else 5

    store = SignalStore()
    history = store.format_for_ai(pair=signal.pair)

    prompt = SIGNAL_ANALYSIS_TEMPLATE.format(
        pair=signal.pair,
        direction=signal.direction_str,
        timeframe=signal.timeframe,
        confidence=f"{signal.confidence:.0f}",
        entry=f"{signal.entry_price:.{decimals}f}",
        stop_loss=f"{signal.stop_loss:.{decimals}f}",
        sl_pips=sl_pips,
        tp_2r=f"{signal.take_profit_2r:.{decimals}f}",
        tp_3r=f"{signal.take_profit_3r:.{decimals}f}",
        indicator_breakdown=indicator_breakdown,
        signal_history=history,
    )

    return _chat(prompt, model or AI_MODEL)


def gate_signal(signal: Signal, model: str | None = None) -> dict:
    """AI confidence gate — reviews a signal and returns an adjustment.

    Returns {"adjustment": int, "reason": str, "new_confidence": float}.
    adjustment is clamped to -20..+10, applied to signal.confidence.
    Returns {"adjustment": 0, "reason": "AI unavailable"} on failure.
    """
    indicator_breakdown = _format_indicator_breakdown(signal.indicator_details)
    decimals = 3 if "JPY" in signal.pair else 5

    store = SignalStore()
    history = store.format_for_ai(pair=signal.pair)

    prompt = GATE_SIGNAL_TEMPLATE.format(
        pair=signal.pair,
        direction=signal.direction_str,
        timeframe=signal.timeframe,
        confidence=f"{signal.confidence:.0f}",
        entry=f"{signal.entry_price:.{decimals}f}",
        stop_loss=f"{signal.stop_loss:.{decimals}f}",
        indicator_breakdown=indicator_breakdown,
        signal_history=history,
    )

    try:
        import json as _json

        client = _get_client()
        _ensure_model(client, model or AI_MODEL)

        response = client.chat(
            model=model or AI_MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            options={"temperature": 0.1, "num_predict": 150},
        )

        text = response.message.content.strip()
        # Handle markdown wrapping
        if "```" in text:
            text = text.split("```")[1]
            if text.startswith("json"):
                text = text[4:]

        result = _json.loads(text)
        adj = int(result.get("adjustment", 0))
        adj = max(-20, min(10, adj))  # clamp
        reason = str(result.get("reason", ""))

        return {
            "adjustment": adj,
            "reason": reason,
            "new_confidence": round(signal.confidence + adj, 1),
        }
    except Exception:
        return {"adjustment": 0, "reason": "AI unavailable", "new_confidence": signal.confidence}


def deep_analysis(
    pair_display: str,
    timeframe: str,
    current_price: float,
    indicators: list[IndicatorResult],
    recent_closes: list[float],
    atr: float,
    sr_levels: list[tuple[float, int]],
    ema_200_value: float | None = None,
    model: str | None = None,
) -> str:
    """Generate comprehensive AI analysis for a currency pair."""
    indicator_breakdown = _format_indicator_breakdown(indicators)
    decimals = 3 if "JPY" in pair_display else 5

    sr_text = "None found"
    if sr_levels:
        sr_lines = [f"  {level:.{decimals}f} ({touches} touches)" for level, touches in sr_levels]
        sr_text = "\n".join(sr_lines)

    closes_text = ", ".join(f"{c:.{decimals}f}" for c in recent_closes[-5:])

    if ema_200_value:
        spread_pct = ((current_price - ema_200_value) / ema_200_value) * 100
        ema_spread = f"{spread_pct:+.2f}% ({current_price:.{decimals}f} vs {ema_200_value:.{decimals}f})"
    else:
        ema_spread = "N/A"

    store = SignalStore()
    history = store.format_for_ai(pair=pair_display)

    prompt = DEEP_ANALYSIS_TEMPLATE.format(
        pair=pair_display,
        timeframe=timeframe,
        current_price=f"{current_price:.{decimals}f}",
        indicator_breakdown=indicator_breakdown,
        sr_levels=sr_text,
        recent_closes=closes_text,
        atr=f"{atr:.{decimals}f}",
        ema_200_spread=ema_spread,
        signal_history=history,
    )

    return _chat(prompt, model or AI_MODEL_DEEP)


def analyze_no_signals(
    pairs_scanned: list[str],
    timeframe: str,
    market_data: dict[str, dict] | None = None,
    model: str | None = None,
) -> str:
    """Generate AI analysis when no signals are found."""
    summary_lines = []
    if market_data:
        for pair, data in market_data.items():
            price = data.get("price", 0)
            change = data.get("change_pct", 0)
            decimals = 3 if "JPY" in pair else 5
            summary_lines.append(f"- {pair}: {price:.{decimals}f} ({change:+.2f}%)")
    else:
        summary_lines.append("- No detailed market data available")

    store = SignalStore()
    history = store.format_for_ai()

    prompt = NO_SIGNAL_TEMPLATE.format(
        pairs=", ".join(pairs_scanned),
        timeframe=timeframe,
        market_summary="\n".join(summary_lines),
        signal_history=history,
    )

    return _chat(prompt, model or AI_MODEL)
