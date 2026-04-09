"""Fetch forex news headlines from RSS feeds and social media for sentiment analysis."""

import time
from dataclasses import dataclass, field

import feedparser
import requests

from config.settings import (
    NEWS_CACHE_SECONDS,
    NEWS_FEEDS,
    NEWS_MAX_HEADLINES,
    NEWS_USD_KEYWORDS,
    SOCIAL_CACHE_SECONDS,
    SOCIAL_FEEDS,
)


@dataclass
class NewsItem:
    title: str
    source: str
    published: str = ""
    link: str = ""


class NewsFetcher:
    def __init__(self):
        self._cache: list[NewsItem] = []
        self._cache_time: float = 0
        self._social_cache: list[NewsItem] = []
        self._social_cache_time: float = 0

    def fetch(self) -> list[NewsItem]:
        """Fetch recent forex news headlines. Results are cached."""
        now = time.time()
        if self._cache and (now - self._cache_time) < NEWS_CACHE_SECONDS:
            return self._cache

        items: list[NewsItem] = []

        for feed_url in NEWS_FEEDS:
            try:
                feed = feedparser.parse(feed_url)
                source = feed.feed.get("title", feed_url)[:30]

                for entry in feed.entries[:NEWS_MAX_HEADLINES]:
                    title = entry.get("title", "").strip()
                    if not title:
                        continue

                    items.append(NewsItem(
                        title=title,
                        source=source,
                        published=entry.get("published", ""),
                        link=entry.get("link", ""),
                    ))
            except Exception:
                continue

        self._cache = items[:NEWS_MAX_HEADLINES * 2]
        self._cache_time = now
        return self._cache

    def fetch_social(self) -> list[NewsItem]:
        """Fetch social media sentiment from Reddit. Cached separately."""
        now = time.time()
        if self._social_cache and (now - self._social_cache_time) < SOCIAL_CACHE_SECONDS:
            return self._social_cache

        items: list[NewsItem] = []

        for url in SOCIAL_FEEDS:
            try:
                resp = requests.get(url, headers={"User-Agent": "T-Rex/1.0"}, timeout=5)
                if resp.status_code != 200:
                    continue

                data = resp.json()
                posts = data.get("data", {}).get("children", [])

                for post in posts:
                    post_data = post.get("data", {})
                    title = post_data.get("title", "").strip()
                    if not title:
                        continue

                    subreddit = post_data.get("subreddit", "reddit")
                    items.append(NewsItem(
                        title=title,
                        source=f"r/{subreddit}",
                        published="",
                        link=f"https://reddit.com{post_data.get('permalink', '')}",
                    ))
            except Exception:
                continue

        self._social_cache = items[:30]
        self._social_cache_time = now
        return self._social_cache

    def fetch_relevant(self, pair: str | None = None) -> list[NewsItem]:
        """Fetch headlines relevant to forex/USD/trade policy from all sources."""
        all_items = self.fetch()
        keywords = [k.lower() for k in NEWS_USD_KEYWORDS]

        # Add pair-specific keywords
        if pair:
            pair_lower = pair.lower().replace("/", "")
            keywords.extend([pair_lower, pair.lower()])

        relevant = []
        for item in all_items:
            title_lower = item.title.lower()
            if any(kw in title_lower for kw in keywords):
                relevant.append(item)

        return relevant[:NEWS_MAX_HEADLINES]

    def fetch_social_relevant(self) -> list[NewsItem]:
        """Fetch social posts relevant to forex/USD."""
        all_items = self.fetch_social()
        keywords = [k.lower() for k in NEWS_USD_KEYWORDS]

        relevant = []
        for item in all_items:
            title_lower = item.title.lower()
            if any(kw in title_lower for kw in keywords):
                relevant.append(item)

        return relevant[:15]

    def fetch_all_relevant(self, pair: str | None = None) -> tuple[list[NewsItem], list[NewsItem]]:
        """Fetch both news and social headlines. Returns (news, social)."""
        return self.fetch_relevant(pair), self.fetch_social_relevant()
