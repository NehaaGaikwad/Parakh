"""Headline filtering and cache behaviour. No network access."""

from __future__ import annotations

import sys
import unittest
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))

from parakh_api.news import NewsService, categorise, parse_feed  # noqa: E402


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

    def test_tags_headlines_and_ignores_blood_sugar_alone(self) -> None:
        self.assertEqual(categorise("FSSAI tightens food labels")[0], "Labelling")
        self.assertEqual(categorise("Packaged water recalled over bromate")[0], "Recall & safety")
        self.assertEqual(categorise("Thinning hair and your diet")[0], "Diet & nutrition")
        document = feed(("Thinning hair could be linked to blood sugar", "https://example.test/a"))
        self.assertEqual(parse_feed(document, "Test", now=datetime.now(UTC)), [])

    def test_regulation_ranks_above_slightly_newer_general_health(self) -> None:
        def entry(title: str, days: int, link: str) -> str:
            date = format_datetime(datetime.now(UTC) - timedelta(days=days))
            return f"<item><title>{title}</title><link>{link}</link><pubDate>{date}</pubDate></item>"

        document = f"<rss><channel>{entry('Obesity on the rise', 1, 'https://example.test/a')}{entry('FSSAI issues new rules', 5, 'https://example.test/b')}</channel></rss>".encode()
        service = NewsService((("Test", "https://example.test/rss"),), lambda _: document)
        items = service.latest()["items"]
        self.assertEqual([item["category"] for item in items], ["Regulation", "Health"])


if __name__ == "__main__":
    unittest.main()
