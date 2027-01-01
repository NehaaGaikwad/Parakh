"""Headline filtering and cache behaviour. No network access."""

from __future__ import annotations

import sys
import unittest
from datetime import UTC, datetime
from email.utils import format_datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))

from parakh_api.news import NewsService, parse_feed  # noqa: E402


def feed(*entries: tuple[str, str]) -> bytes:
    date = format_datetime(datetime.now(UTC))
    items = "".join(f"<item><title>{title}</title><link>{link}</link><pubDate>{date}</pubDate></item>" for title, link in entries)
    return f"<?xml version='1.0'?><rss><channel>{items}</channel></rss>".encode()


class NewsTests(unittest.TestCase):
    def test_keeps_only_relevant_safely_linked_headlines(self) -> None:
        document = feed(("FSSAI tightens food labels", "https://example.test/a"), ("Cricket final tonight", "https://example.test/b"), ("Sugar rules", "javascript:alert(1)"))
        self.assertEqual([item.title for item in parse_feed(document, "Test", now=datetime.now(UTC))], ["FSSAI tightens food labels"])

    def test_outage_keeps_the_previous_headlines(self) -> None:
        documents = [feed(("New salt limits", "https://example.test/a"))]

        def download(_: str) -> bytes:
            if not documents:
                raise OSError("offline")
            return documents.pop()

        service = NewsService((("Test", "https://example.test/rss"),), download)
        self.assertEqual(len(service.latest()["items"]), 1)
        service.refresh()
        self.assertEqual(len(service.latest()["items"]), 1)


if __name__ == "__main__":
    unittest.main()
