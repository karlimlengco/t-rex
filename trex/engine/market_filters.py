"""Block signals during high-volatility windows.

Two filters run together:
  - Session opens: first ~N minutes of London/NY/Tokyo/Sydney are erratic
  - High-impact news: ±N minutes around scheduled releases (NFP, CPI, FOMC, ...)

A pair's "relevant currencies" determine which news events apply.
USD events affect every USD pair; XAU pairs follow USD; BTC ignores news.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from config.settings import (
    NEWS_FILTER_ENABLED,
    NEWS_FILTER_WINDOW_MINUTES,
    SESSION_FILTER_ENABLED,
    SESSION_OPEN_WINDOW_MINUTES,
    SESSION_OPENS_UTC,
)
from trex.data.economic_calendar import CalendarEvent, EconomicCalendar


PAIR_CURRENCIES: dict[str, set[str]] = {
    "EUR/USD": {"EUR", "USD"},
    "GBP/USD": {"GBP", "USD"},
    "XAU/USD": {"USD"},   # gold tracks USD macro
    "BTC/USD": set(),     # crypto — no calendar filter
}


@dataclass
class FilterStatus:
    block: bool = False
    reasons: list[str] = field(default_factory=list)
    session_open: str | None = None         # name of session if inside open window
    session_minutes_in: float | None = None  # minutes since session opened
    news_events: list[CalendarEvent] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "block": self.block,
            "reasons": list(self.reasons),
            "session_open": self.session_open,
            "session_minutes_in": self.session_minutes_in,
            "news_events": [
                {
                    "title": e.title,
                    "currency": e.currency,
                    "impact": e.impact,
                    "when": e.when.isoformat(),
                }
                for e in self.news_events
            ],
        }


_calendar = EconomicCalendar()


def _minutes_into_session(now: datetime, open_hour: int, open_minute: int) -> float:
    """Minutes elapsed since the most recent occurrence of `open_hour:open_minute` UTC."""
    today_open = now.replace(hour=open_hour, minute=open_minute, second=0, microsecond=0)
    if now < today_open:
        today_open -= timedelta(days=1)
    return (now - today_open).total_seconds() / 60


def _check_sessions(now: datetime) -> tuple[str | None, float | None]:
    """Return (session_name, minutes_in) if `now` is inside any session-open window."""
    if not SESSION_FILTER_ENABLED:
        return None, None

    for name, (h, m) in SESSION_OPENS_UTC.items():
        minutes_in = _minutes_into_session(now, h, m)
        # Only the first SESSION_OPEN_WINDOW_MINUTES of the session matter
        if 0 <= minutes_in <= SESSION_OPEN_WINDOW_MINUTES:
            return name, minutes_in
    return None, None


def evaluate(
    pair_display: str,
    now: datetime | None = None,
    calendar: EconomicCalendar | None = None,
) -> FilterStatus:
    """Decide whether to block a signal for `pair_display` at time `now`."""
    now = now or datetime.now(timezone.utc)
    cal = calendar or _calendar
    status = FilterStatus()

    session_name, minutes_in = _check_sessions(now)
    if session_name is not None:
        status.session_open = session_name
        status.session_minutes_in = minutes_in
        status.block = True
        status.reasons.append(
            f"{session_name} session opened {minutes_in:.0f}m ago — wait {SESSION_OPEN_WINDOW_MINUTES - minutes_in:.0f}m"
        )

    if NEWS_FILTER_ENABLED:
        currencies = PAIR_CURRENCIES.get(pair_display, set())
        if currencies:
            try:
                events = cal.upcoming_high_impact(
                    currencies=currencies,
                    window_minutes=NEWS_FILTER_WINDOW_MINUTES,
                    now=now,
                )
            except Exception:
                events = []
            if events:
                status.news_events = events
                status.block = True
                top = events[0]
                delta_min = (top.when - now).total_seconds() / 60
                when_str = (
                    f"in {delta_min:.0f}m" if delta_min >= 0 else f"{-delta_min:.0f}m ago"
                )
                status.reasons.append(
                    f"High-impact {top.currency} event '{top.title}' {when_str}"
                )

    return status
