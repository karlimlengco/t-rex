"""Tests for DataFetcher."""

from trex.data.fetcher import DataFetcher


class TestDataFetcherYahooOnly:
    def test_yahoo_only_skips_twelve_data(self):
        fetcher = DataFetcher(yahoo_only=True)
        assert fetcher._yahoo_only is True
        assert fetcher._get_td_client() is None

    def test_default_allows_twelve_data(self):
        fetcher = DataFetcher()
        assert fetcher._yahoo_only is False

    def test_yahoo_only_source(self):
        fetcher = DataFetcher(yahoo_only=True)
        # TD client should always be None when yahoo_only
        client = fetcher._get_td_client()
        assert client is None
