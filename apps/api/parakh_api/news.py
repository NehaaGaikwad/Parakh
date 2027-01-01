"""Food-related headlines from publisher feeds, refreshed automatically.

Only the headline, publisher, date and link are kept; article text and images are
never copied. Headlines are the publishers' own and are not reviewed by Parakh.
"""

from __future__ import annotations

import html
import logging
import re
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from xml.etree import ElementTree

logger = logging.getLogger("parakh.news")

FEEDS: tuple[tuple[str, str], ...] = (
    ("World Health Organization", "https://www.who.int/rss-feeds/news-english.xml"),
    ("The Indian Express", "https://indianexpress.com/section/health-wellness/feed/"),
    ("The Hindu", "https://www.thehindu.com/sci-tech/health/feeder/default.rss"),
    ("Mint", "https://www.livemint.com/rss/science"),
)
RELEVANT = re.compile(
    r"\b(fssai|foods?|nutrition\w*|diets?|dietary|sugar\w*|salt|sodium|trans[- ]?fats?|palm oil|labels?|labelling|additives?|"
    r"adulterat\w+|foodborne|food poisoning|pesticide residue\w*|bromate|packaged|beverages?|soft drinks?|obesity|allerg\w+|protein|contaminat\w+|sweeteners?|preservatives?|junk)\b",
    re.IGNORECASE,
)
# Commodity-market stories mention food words but say nothing about what people eat.
MARKET = re.compile(r"\b(prices?|exports?|imports?|tonnes?|futures|stocks|shares|output|harvest|mandi)\b", re.IGNORECASE)
# "Blood sugar" is a clinical measure, not something in food, so it does not make a story relevant.
CLINICAL = re.compile(r"\bblood[- ]sugar\b", re.IGNORECASE)

# First match wins. The number is how many days older a story is treated as when ordering,
# so that regulation and safety news stays above general health advice without hiding fresh items.
CATEGORIES: tuple[tuple[str, int, re.Pattern[str]], ...] = tuple(
    (label, penalty, re.compile(pattern, re.IGNORECASE))
    for label, penalty, pattern in (
        ("Recall & safety", 0, r"\b(recall\w*|seiz\w+|banned|unsafe|food safety|scare|bromate|excess chemicals)\b"),
        ("Adulteration", 0, r"\b(adulterat\w+|contaminat\w+|pesticide residue\w*|fake (food|paneer|milk|ghee))\b"),
        ("Labelling", 0, r"\b(labels?|labelling|front[- ]of[- ]pack)\b"),
        ("Regulation", 0, r"\b(fssai|regulat\w+|food (law|rules?)|pesticide bill)\b"),
        ("Foodborne illness", 3, r"\b(food[- ]?borne|food poisoning|water[- ]?borne)\b"),
        ("Industry", 5, r"\b(packaged|ultra[- ]processed|soft drinks?|sodas?|brands?|industry)\b"),
        ("Environment", 14, r"\b(effluents?|plastic|pollut\w+|climate)\b"),
        ("Nutrition research", 5, r"\b(stud(y|ies)|research\w*|lancet|trial)\b"),
        ("Diet & nutrition", 12, r"\b(nutrition\w*|diets?|dietary)\b"),
    )
)
GENERAL = ("Health", 21)


def categorise(title: str) -> tuple[str, int]:
    """A short topic tag and ordering penalty, judged from the headline alone."""
    return next(((label, penalty) for label, penalty, pattern in CATEGORIES if pattern.search(title)), GENERAL)


REFRESH_SECONDS = 3 * 3600
RETRY_SECONDS = 10 * 60
MAX_AGE = timedelta(days=45)
MAX_ITEMS = 24
MAX_BYTES = 3 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class Headline:
    title: str
    url: str
    source: str
    published: datetime

    def payload(self) -> dict[str, str]:
        return {"title": self.title, "url": self.url, "source": self.source, "published": self.published.isoformat(), "category": categorise(self.title)[0]}


def parse_feed(document: bytes, source: str, *, now: datetime) -> list[Headline]:
    """Relevant, recent, safely linkable entries of one RSS document."""
    if b"<!DOCTYPE" in document[:2000].upper():
        raise ValueError("Feeds with a document type declaration are not accepted.")
    headlines: list[Headline] = []
    for item in ElementTree.fromstring(document.strip()).iter("item"):
        title = " ".join(html.unescape(item.findtext("title") or "").split())
        url = (item.findtext("link") or "").strip()
        try:
            published = parsedate_to_datetime((item.findtext("pubDate") or "").strip())
        except (TypeError, ValueError):
            continue
        if published.tzinfo is None:
            published = published.replace(tzinfo=UTC)
        if not title or urlparse(url).scheme not in {"http", "https"} or not RELEVANT.search(CLINICAL.sub(" ", title)) or MARKET.search(title):
            continue
        if now - published > MAX_AGE:
            continue
        headlines.append(Headline(title, url, source, min(published, now)))
    return headlines


def _download(url: str) -> bytes:
    request = Request(url, headers={"User-Agent": "Parakh/0.1 (news reader)", "Accept": "application/rss+xml, application/xml"})
    with urlopen(request, timeout=10) as response:  # noqa: S310 - fixed HTTPS publisher feeds
        return response.read(MAX_BYTES)


class NewsService:
    """Keeps the latest headlines in memory; a stale cache is refreshed without blocking readers."""

    def __init__(self, feeds: tuple[tuple[str, str], ...] = FEEDS, download: Callable[[str], bytes] = _download) -> None:
        self.feeds = feeds
        self.download = download
        self.items: tuple[Headline, ...] = ()
        self.updated_at: datetime | None = None
        self._next_refresh = 0.0
        self._lock = threading.Lock()

    def _read(self, feed: tuple[str, str]) -> list[Headline] | None:
        source, url = feed
        try:
            return parse_feed(self.download(url), source, now=datetime.now(UTC))
        except (OSError, ValueError, ElementTree.ParseError) as exc:
            logger.warning("news.feed_failed source=%s type=%s", source, type(exc).__name__)
            return None

    def refresh(self) -> None:
        with ThreadPoolExecutor(max_workers=len(self.feeds)) as pool:
            results = list(pool.map(self._read, self.feeds))
        if all(result is None for result in results):
            self._next_refresh = time.monotonic() + RETRY_SECONDS  # keep what we already have
            return
        unique = {item.title.casefold(): item for result in results if result for item in result}
        self.items = tuple(sorted(unique.values(), key=lambda item: item.published - timedelta(days=categorise(item.title)[1]), reverse=True)[:MAX_ITEMS])
        self.updated_at = datetime.now(UTC)
        self._next_refresh = time.monotonic() + REFRESH_SECONDS

    def _refresh_once(self) -> None:
        if self._lock.acquire(blocking=False):
            try:
                self.refresh()
            finally:
                self._lock.release()

    def latest(self) -> dict[str, object]:
        if time.monotonic() >= self._next_refresh:
            if self.updated_at is None:
                with self._lock:  # first visitor waits; others queue behind the same fetch
                    if self.updated_at is None and time.monotonic() >= self._next_refresh:
                        self.refresh()
            else:
                threading.Thread(target=self._refresh_once, daemon=True).start()
        return {"updated_at": self.updated_at.isoformat() if self.updated_at else None, "items": [item.payload() for item in self.items]}
