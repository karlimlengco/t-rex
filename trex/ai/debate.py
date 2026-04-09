"""Bull/Bear debate engine — structured argument for/against a signal.

Inspired by TradingAgents' researcher debate pattern. Three LLM calls:
  1. Bull researcher argues FOR the trade
  2. Bear researcher argues AGAINST the trade
  3. Judge reviews both arguments and decides on confidence adjustment
"""

from __future__ import annotations

import json
import re

from config.settings import AI_MODEL, OLLAMA_HOST
from trex.ai.prompts import (
    BEAR_TEMPLATE,
    BULL_TEMPLATE,
    JUDGE_TEMPLATE,
    SYSTEM_PROMPT,
)
from trex.data.signal_store import SignalStore
from trex.engine.signal import Signal


def _format_indicators(signal: Signal) -> str:
    lines = []
    for ind in signal.indicator_details:
        if ind.value.get("available") is False:
            lines.append(f"- {ind.name}: unavailable")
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
        lines.append(f"- {ind.name}: {ind.signal.value} (str: {ind.strength:.2f}) — {detail_str}")
    return "\n".join(lines)


def _chat_fast(prompt: str, model: str) -> str:
    """Quick LLM call for debate participants."""
    import ollama

    client = ollama.Client(host=OLLAMA_HOST)
    response = client.chat(
        model=model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        options={"temperature": 0.4, "num_predict": 300},
    )
    return response.message.content.strip()


def _parse_judge_json(text: str) -> dict:
    """Extract JSON from judge response, handling markdown wrapping."""
    if "```" in text:
        text = text.split("```")[1]
        if text.startswith("json"):
            text = text[4:]
    match = re.search(r'\{[^{}]+\}', text)
    if match:
        text = match.group()
    return json.loads(text)


def debate_signal(signal: Signal, model: str | None = None) -> dict:
    """Run bull/bear/judge debate on a signal.

    Returns:
        {
            "adjustment": int (-20 to +10),
            "reason": str,
            "winner": str ("bull" | "bear" | "neutral"),
            "bull_case": str,
            "bear_case": str,
            "new_confidence": float,
        }
    """
    m = model or AI_MODEL
    decimals = 3 if "JPY" in signal.pair else 5
    indicator_breakdown = _format_indicators(signal)

    store = SignalStore()
    history = store.format_for_ai(pair=signal.pair)

    context = {
        "pair": signal.pair,
        "direction": signal.direction_str,
        "timeframe": signal.timeframe,
        "confidence": f"{signal.confidence:.0f}",
        "entry": f"{signal.entry_price:.{decimals}f}",
        "stop_loss": f"{signal.stop_loss:.{decimals}f}",
        "indicator_breakdown": indicator_breakdown,
        "signal_history": history,
    }

    try:
        # Round 1: Bull argues FOR
        bull_case = _chat_fast(BULL_TEMPLATE.format(**context), m)

        # Round 2: Bear argues AGAINST
        bear_case = _chat_fast(BEAR_TEMPLATE.format(**context), m)

        # Round 3: Judge decides
        judge_prompt = JUDGE_TEMPLATE.format(
            pair=signal.pair,
            direction=signal.direction_str,
            entry=context["entry"],
            stop_loss=context["stop_loss"],
            confidence=context["confidence"],
            bull_case=bull_case,
            bear_case=bear_case,
        )
        judge_text = _chat_fast(judge_prompt, m)
        result = _parse_judge_json(judge_text)

        adj = int(result.get("adjustment", 0))
        adj = max(-20, min(10, adj))

        return {
            "adjustment": adj,
            "reason": str(result.get("reason", "")),
            "winner": str(result.get("winner", "neutral")),
            "bull_case": bull_case,
            "bear_case": bear_case,
            "new_confidence": round(signal.confidence + adj, 1),
        }
    except Exception as e:
        return {
            "adjustment": 0,
            "reason": f"Debate unavailable: {e}",
            "winner": "neutral",
            "bull_case": "",
            "bear_case": "",
            "new_confidence": signal.confidence,
        }
