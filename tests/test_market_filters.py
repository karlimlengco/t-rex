"""Tests for session-open and high-impact news filters."""

import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from trex.data.economic_calendar import CalendarEvent, EconomicCalendar
from trex.engine import market_filters


class _StubCalendar(EconomicCalendar):
    """Calendar that returns a fixed list — no network."""

    def __init__(self, events: list[CalendarEvent]):
        super().__init__()
        self._events = events

    def fetch(self):  # type: ignore[override]
        return self._events


def _utc(year: int, month: int, day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=timezone.utc)


class TestSessionFilter:
    def test_inside_london_open_window_blocks(self):
        # London opens 08:00 UTC; check at 08:05 (inside default 15-min window)
        now = _utc(2026, 4, 30, 8, 5)
        cal = _StubCalendar([])
        status = market_filters.evaluate("EUR/USD", now=now, calendar=cal)
        assert status.block is True
        assert status.session_open == "London"
        assert any("London" in r for r in status.reasons)

    def test_outside_session_window_does_not_block(self):
        # 10:00 UTC — well past London open; no other session opens nearby
        now = _utc(2026, 4, 30, 10, 0)
        cal = _StubCalendar([])
        status = market_filters.evaluate("EUR/USD", now=now, calendar=cal)
        assert status.block is False
        assert status.session_open is None

    def test_ny_open_blocks(self):
        # NY opens 13:00 UTC; check at 13:10
        now = _utc(2026, 4, 30, 13, 10)
        cal = _StubCalendar([])
        status = market_filters.evaluate("XAU/USD", now=now, calendar=cal)
        assert status.block is True
        assert status.session_open == "New York"

    def test_session_with_no_news_still_blocks(self):
        # Sydney opens 22:00 UTC — verify pre-midnight session works
        now = _utc(2026, 4, 30, 22, 5)
        cal = _StubCalendar([])
        status = market_filters.evaluate("EUR/USD", now=now, calendar=cal)
        assert status.block is True
        assert status.session_open == "Sydney"


class TestNewsFilter:
    def test_high_impact_usd_event_blocks_eurusd(self):
        now = _utc(2026, 4, 30, 10, 0)  # outside any session window
        events = [
            CalendarEvent(
                title="Non-Farm Payrolls",
                currency="USD",
                impact="High",
                when=now + timedelta(minutes=15),
            )
        ]
        cal = _StubCalendar(events)
        status = market_filters.evaluate("EUR/USD", now=now, calendar=cal)
        assert status.block is True
        assert status.news_events
        assert "USD" in status.reasons[0]
        assert "Non-Farm Payrolls" in status.reasons[0]

    def test_low_impact_event_does_not_block(self):
        now = _utc(2026, 4, 30, 10, 0)
        events = [
            CalendarEvent(
                title="Trade Balance",
                currency="USD",
                impact="Low",
                when=now + timedelta(minutes=10),
            )
        ]
        cal = _StubCalendar(events)
        status = market_filters.evaluate("EUR/USD", now=now, calendar=cal)
        assert status.block is False

    def test_event_outside_window_does_not_block(self):
        now = _utc(2026, 4, 30, 10, 0)
        # Default window is 30 min; event is 90 min away
        events = [
            CalendarEvent(
                title="CPI",
                currency="USD",
                impact="High",
                when=now + timedelta(minutes=90),
            )
        ]
        cal = _StubCalendar(events)
        status = market_filters.evaluate("EUR/USD", now=now, calendar=cal)
        assert status.block is False

    def test_btc_ignores_news_events(self):
        # BTC has no relevant currencies in PAIR_CURRENCIES → news filter is a no-op
        now = _utc(2026, 4, 30, 10, 0)
        events = [
            CalendarEvent(
                title="FOMC Statement",
                currency="USD",
                impact="High",
                when=now,
            )
        ]
        cal = _StubCalendar(events)
        status = market_filters.evaluate("BTC/USD", now=now, calendar=cal)
        assert status.block is False

    def test_eur_event_blocks_eurusd_only(self):
        now = _utc(2026, 4, 30, 10, 0)
        events = [
            CalendarEvent(
                title="ECB Rate Decision",
                currency="EUR",
                impact="High",
                when=now + timedelta(minutes=20),
            )
        ]
        cal = _StubCalendar(events)
        eur_status = market_filters.evaluate("EUR/USD", now=now, calendar=cal)
        gbp_status = market_filters.evaluate("GBP/USD", now=now, calendar=cal)
        assert eur_status.block is True
        assert gbp_status.block is False


class TestStatusSerialization:
    def test_to_dict_roundtrip(self):
        now = _utc(2026, 4, 30, 8, 5)
        events = [
            CalendarEvent(
                title="NFP",
                currency="USD",
                impact="High",
                when=now + timedelta(minutes=10),
            )
        ]
        cal = _StubCalendar(events)
        status = market_filters.evaluate("EUR/USD", now=now, calendar=cal)
        data = status.to_dict()
        assert data["block"] is True
        assert data["session_open"] == "London"
        assert data["news_events"][0]["currency"] == "USD"
        assert isinstance(data["reasons"], list)
