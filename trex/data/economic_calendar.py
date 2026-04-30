"""Fetch high-impact economic calendar events.

Source: ForexFactory weekly XML feed at faireconomy.media (public, no API key).
The JSON variant is aggressively rate-limited, so we use the XML feed and parse
times from US Eastern → UTC.

Network failures leave the calendar empty and re-cache the empty result —
the news filter never blocks trades when offline.
"""

from __future__ import annotations

import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import requests

from config.settings import (
    ECONOMIC_CALENDAR_CACHE_SECONDS,
    ECONOMIC_CALENDAR_URL,
    HIGH_IMPACT_LEVELS,
)

_EASTERN = ZoneInfo("America/New_York")  # ForexFactory publishes in US Eastern


@dataclass
class CalendarEvent:
    title: str
    currency: str          # ISO code: USD, EUR, GBP, JPY, AUD, CNY, ...
    impact: str            # "High" | "Medium" | "Low" | "Holiday"
    when: datetime         # timezone-aware UTC
    forecast: str = ""
    previous: str = ""

    @property
    def is_high_impact(self) -> bool:
        return self.impact.lower() in HIGH_IMPACT_LEVELS


def _parse_ff_datetime(date_str: str, time_str: str) -> datetime | None:
    """Parse ForexFactory XML date/time pair (US Eastern) into a UTC datetime.

    date_str format: 'MM-DD-YYYY' (e.g. '04-30-2026')
    time_str format: '8:30am', '11:00pm', or 'All Day' / 'Tentative'
    """
    if not date_str:
        return None

    time_clean = (time_str or "").strip().lower()
    if not time_clean or time_clean in {"all day", "tentative"}:
        return None  # no precise time → can't apply ±N min window

    try:
        # Time: '8:30am' or '11:00pm'
        for fmt in ("%I:%M%p", "%I%p"):
            try:
                t = datetime.strptime(time_clean, fmt).time()
                break
            except ValueError:
                t = None
        if t is None:
            return None

        d = datetime.strptime(date_str.strip(), "%m-%d-%Y").date()
        local = datetime.combine(d, t).replace(tzinfo=_EASTERN)
        return local.astimezone(timezone.utc)
    except (ValueError, TypeError):
        return None


def _parse_xml(content: bytes) -> list[CalendarEvent]:
    """Parse ForexFactory weekly XML feed into CalendarEvents."""
    try:
        root = ET.fromstring(content)
    except ET.ParseError:
        return []

    events: list[CalendarEvent] = []
    for ev in root.findall("event"):
        title = (ev.findtext("title") or "").strip()
        currency = (ev.findtext("country") or "").upper().strip()
        impact = (ev.findtext("impact") or "").strip()
        date_str = (ev.findtext("date") or "").strip()
        time_str = (ev.findtext("time") or "").strip()
        forecast = (ev.findtext("forecast") or "").strip()
        previous = (ev.findtext("previous") or "").strip()

        when = _parse_ff_datetime(date_str, time_str)
        if when is None:
            continue

        events.append(CalendarEvent(
            title=title,
            currency=currency,
            impact=impact,
            when=when,
            forecast=forecast,
            previous=previous,
        ))
    return events


class EconomicCalendar:
    def __init__(self):
        self._cache: list[CalendarEvent] = []
        self._cache_time: float = 0
        self._last_error: str | None = None

    def fetch(self) -> list[CalendarEvent]:
        """Return cached calendar events. Network errors leave the calendar empty."""
        now = time.time()
        if self._cache and (now - self._cache_time) < ECONOMIC_CALENDAR_CACHE_SECONDS:
            return self._cache

        try:
            resp = requests.get(
                ECONOMIC_CALENDAR_URL,
                headers={"User-Agent": "Mozilla/5.0 (T-Rex Forex Engine)"},
                timeout=10,
            )
            resp.raise_for_status()
            events = _parse_xml(resp.content)
        except Exception as e:
            self._last_error = str(e)
            self._cache_time = now  # cache the empty result so we don't hammer
            return self._cache

        self._cache = events
        self._cache_time = now
        self._last_error = None
        return events

    def upcoming_high_impact(
        self,
        currencies: set[str],
        window_minutes: int,
        now: datetime | None = None,
    ) -> list[CalendarEvent]:
        """Events for given currencies that fall within ±window_minutes of now."""
        now = now or datetime.now(timezone.utc)
        events = self.fetch()
        if not events:
            return []

        currencies_upper = {c.upper() for c in currencies}
        hits: list[CalendarEvent] = []

        for ev in events:
            if not ev.is_high_impact:
                continue
            if ev.currency not in currencies_upper:
                continue
            delta_min = abs((ev.when - now).total_seconds()) / 60
            if delta_min <= window_minutes:
                hits.append(ev)

        hits.sort(key=lambda e: abs((e.when - now).total_seconds()))
        return hits
