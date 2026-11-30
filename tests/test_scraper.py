"""Unit tests for scraper.py."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import requests

import scraper


SAMPLE_PAGE_1 = """
<html>
  <body>
    <div class="quote">
      <span class="text">“Be yourself.”</span>
      <small class="author">Oscar Wilde</small>
      <div class="tags">
        <a class="tag" href="/tag/be-yourself/">be-yourself</a>
        <a class="tag" href="/tag/inspirational/">inspirational</a>
      </div>
    </div>
    <div class="quote">
      <span class="text">Missing author should be skipped</span>
    </div>
    <ul class="pager">
      <li class="next"><a href="/page/2/">Next →</a></li>
    </ul>
  </body>
</html>
"""

SAMPLE_PAGE_2 = """
<html>
  <body>
    <div class="quote">
      <span class="text">“Stay curious.”</span>
      <small class="author">Albert Einstein</small>
      <div class="tags">
        <a class="tag" href="/tag/inspirational/">inspirational</a>
      </div>
    </div>
    <div class="quote">
      <span class="text">“Imagination is key.”</span>
      <small class="author">Albert Einstein</small>
      <div class="tags"></div>
    </div>
  </body>
</html>
"""


def _mock_response(status_code: int, text: str) -> MagicMock:
    response = MagicMock(spec=requests.Response)
    response.status_code = status_code
    response.text = text
    response.content = text.encode("utf-8")
    if status_code >= 400:
        response.raise_for_status.side_effect = requests.exceptions.HTTPError(
            f"HTTP {status_code}"
        )
    return response


class ScraperTests(unittest.TestCase):
    def test_parse_quotes_handles_missing_elements_and_pagination(self) -> None:
        quotes, next_url = scraper.parse_quotes_and_next_url(
            SAMPLE_PAGE_1,
            current_url="https://quotes.toscrape.com/",
        )
        self.assertEqual(
            quotes,
            [
                {
                    "text": "“Be yourself.”",
                    "author": "Oscar Wilde",
                    "tags": ["be-yourself", "inspirational"],
                }
            ],
        )
        self.assertEqual(next_url, "https://quotes.toscrape.com/page/2/")

    def test_parse_quotes_handles_last_page_without_next_link(self) -> None:
        quotes, next_url = scraper.parse_quotes_and_next_url(
            SAMPLE_PAGE_2,
            current_url="https://quotes.toscrape.com/page/2/",
        )
        self.assertEqual(len(quotes), 2)
        self.assertIsNone(next_url)

    def test_scrape_quotes_paginates_with_polite_delay_and_robots_check(self) -> None:
        session = MagicMock(spec=requests.Session)
        session.get.side_effect = [
            _mock_response(404, ""),
            _mock_response(200, SAMPLE_PAGE_1),
            _mock_response(200, SAMPLE_PAGE_2),
        ]

        with patch("scraper.time.sleep") as mock_sleep:
            quotes = scraper.scrape_quotes(
                base_url="https://quotes.toscrape.com",
                delay_seconds=1.0,
                timeout=10.0,
                check_robots=True,
                session=session,
            )

        self.assertEqual(len(quotes), 3)
        self.assertEqual(mock_sleep.call_count, 2)
        mock_sleep.assert_called_with(1.0)
        self.assertEqual(
            [call.args[0] for call in session.get.call_args_list],
            [
                "https://quotes.toscrape.com/robots.txt",
                "https://quotes.toscrape.com/",
                "https://quotes.toscrape.com/page/2/",
            ],
        )
        for call in session.get.call_args_list:
            self.assertEqual(call.kwargs["timeout"], 10.0)

    def test_scrape_quotes_respects_robots_disallow(self) -> None:
        session = MagicMock(spec=requests.Session)
        session.get.return_value = _mock_response(200, "User-agent: *\nDisallow: /\n")

        with self.assertRaises(scraper.ScraperError):
            scraper.scrape_quotes(check_robots=True, delay_seconds=0, session=session)

    def test_fetch_response_wraps_request_errors(self) -> None:
        session = MagicMock(spec=requests.Session)
        session.get.side_effect = requests.exceptions.Timeout("timed out")

        with self.assertRaises(scraper.ScraperError):
            scraper.fetch_response(session, "https://quotes.toscrape.com/")

    def test_summarize_quotes_counts_top_author_and_tag(self) -> None:
        quotes = [
            {"text": "Q1", "author": "Oscar Wilde", "tags": ["be-yourself", "inspirational"]},
            {"text": "Q2", "author": "Albert Einstein", "tags": ["inspirational"]},
            {"text": "Q3", "author": "Albert Einstein", "tags": []},
        ]
        summary = scraper.summarize_quotes(quotes)
        self.assertEqual(summary.total_quotes, 3)
        self.assertEqual(summary.unique_authors, 2)
        self.assertEqual(summary.top_authors, ["Albert Einstein"])
        self.assertEqual(summary.top_author_count, 2)
        self.assertEqual(summary.unique_tags, 2)
        self.assertEqual(summary.top_tags, ["inspirational"])
        self.assertEqual(summary.top_tag_count, 2)

    def test_save_json_and_text_preserve_utf8(self) -> None:
        quotes = [
            {"text": "“Be yourself.”", "author": "Oscar Wilde", "tags": ["humor"]}
        ]
        with tempfile.TemporaryDirectory() as tmpdir:
            json_path = Path(tmpdir) / "quotes.json"
            text_path = Path(tmpdir) / "quotes.txt"
            scraper.save_json(quotes, json_path)
            scraper.save_text(quotes, text_path, source_url="https://quotes.toscrape.com")

            loaded = json.loads(json_path.read_text(encoding="utf-8"))
            self.assertEqual(loaded, quotes)
            raw_json = json_path.read_text(encoding="utf-8")
            self.assertIn("“Be yourself.”", raw_json)

            txt = text_path.read_text(encoding="utf-8")
            self.assertIn("Total Quotes: 1", txt)
            self.assertIn("Oscar Wilde", txt)
            self.assertIn("Tags:   humor", txt)


if __name__ == "__main__":
    unittest.main()
