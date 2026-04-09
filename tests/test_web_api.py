"""Tests for the Flask web API endpoints."""

import json
import unittest

from trex.web.app import app


class TestConfigEndpoint(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_config_returns_pairs(self):
        resp = self.client.get("/api/config")
        assert resp.status_code == 200
        data = json.loads(resp.data)
        assert "pairs" in data
        assert isinstance(data["pairs"], list)
        assert len(data["pairs"]) > 0
        # Each pair has key, display, default_checked
        pair = data["pairs"][0]
        assert "key" in pair
        assert "display" in pair
        assert "default_checked" in pair

    def test_config_returns_profiles(self):
        resp = self.client.get("/api/config")
        data = json.loads(resp.data)
        assert "profiles" in data
        assert len(data["profiles"]) >= 2  # swing + scalp
        profile = data["profiles"][0]
        assert "name" in profile
        assert "display" in profile
        assert "timeframes" in profile
        assert "default_tf" in profile
        assert "refresh" in profile

    def test_config_returns_timeframes(self):
        resp = self.client.get("/api/config")
        data = json.loads(resp.data)
        assert "timeframes" in data
        assert "1h" in data["timeframes"]
        assert "5m" in data["timeframes"]


class TestCORSHeaders(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_cors_headers_present(self):
        resp = self.client.get("/api/config")
        assert resp.headers.get("Access-Control-Allow-Origin") == "*"
        assert "GET" in resp.headers.get("Access-Control-Allow-Methods", "")

    def test_cors_on_history_stats(self):
        resp = self.client.get("/api/history/stats")
        assert resp.headers.get("Access-Control-Allow-Origin") == "*"


class TestHistoryStatsEndpoint(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_stats_returns_expected_fields(self):
        resp = self.client.get("/api/history/stats")
        assert resp.status_code == 200
        data = json.loads(resp.data)
        assert "total" in data
        assert "wins" in data
        assert "losses" in data
        assert "win_rate" in data
        assert "pending" in data


class TestOutcomeEndpoint(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_invalid_outcome_returns_400(self):
        resp = self.client.post(
            "/api/outcome",
            data=json.dumps({"id": "fake123", "outcome": "INVALID"}),
            content_type="application/json",
        )
        assert resp.status_code == 400

    def test_missing_signal_returns_404(self):
        resp = self.client.post(
            "/api/outcome",
            data=json.dumps({"id": "nonexistent", "outcome": "WIN_2R"}),
            content_type="application/json",
        )
        assert resp.status_code == 404
