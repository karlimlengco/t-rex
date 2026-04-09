"""Tests for currency pair configuration and metadata."""

from config.settings import PAIRS
from trex.data.pairs import PairInfo, get_all_pairs, get_pair


class TestPairConfig:
    def test_btcusd_exists(self):
        assert "BTCUSD" in PAIRS

    def test_btcusd_symbols(self):
        btc = PAIRS["BTCUSD"]
        assert btc["td_symbol"] == "BTC/USD"
        assert btc["yf_symbol"] == "BTC-USD"
        assert btc["display"] == "BTC/USD"
        assert btc["pip_size"] == 1.0

    def test_btcusd_not_default_checked(self):
        assert PAIRS["BTCUSD"]["default_checked"] is False

    def test_forex_pairs_default_checked(self):
        assert PAIRS["EURUSD"]["default_checked"] is True
        assert PAIRS["GBPUSD"]["default_checked"] is True

    def test_get_pair_btcusd(self):
        pair = get_pair("BTCUSD")
        assert isinstance(pair, PairInfo)
        assert pair.key == "BTCUSD"
        assert pair.pip_size == 1.0
        assert pair.pip_multiplier == 1.0

    def test_get_all_pairs_includes_btcusd(self):
        pairs = get_all_pairs()
        keys = [p.key for p in pairs]
        assert "BTCUSD" in keys
