"""Polite web scraper for quotes.toscrape.com (InternCircle Project 04)."""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
import json
from pathlib import Path
import sys
import time
from typing import Any
from urllib.parse import urljoin
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup

DEFAULT_BASE_URL = "https://quotes.toscrape.com"
DEFAULT_USER_AGENT = "InternCircle-Project04-QuoteScraper/1.0 (+educational-practice)"
DEFAULT_TIMEOUT_SECONDS = 10.0
DEFAULT_DELAY_SECONDS = 1.0
DEFAULT_JSON_PATH = Path("quotes.json")
DEFAULT_TEXT_PATH = Path("quotes.txt")


class ScraperError(RuntimeError):
    """Raised when fetching or validating scraped web content fails."""


@dataclass(frozen=True)
class QuoteSelectors:
    """Centralized CSS selectors so layout changes are fixed in one place."""

    quote_block: str = "div.quote"
    text: str = "span.text"
    author: str = "small.author"
    tag: str = "a.tag"
    next_page: str = "li.next a"


@dataclass(frozen=True)
class ScraperSummary:
    """Aggregate statistics computed from scraped quote records."""

    total_quotes: int
    unique_authors: int
    top_authors: list[str]
    top_author_count: int
    unique_tags: int
    top_tags: list[str]
    top_tag_count: int


def create_session(user_agent: str = DEFAULT_USER_AGENT) -> requests.Session:
    """Create an HTTP session configured with a descriptive User-Agent header."""
    session = requests.Session()
    session.headers.update({"User-Agent": user_agent})
    return session


def fetch_response(
    session: requests.Session,
    url: str,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
) -> requests.Response:
    """Fetch a URL and validate that the HTTP response succeeded."""
    try:
        response = session.get(url, timeout=timeout)
        if response.status_code >= 400:
            response.raise_for_status()
        return response
    except requests.exceptions.RequestException as exc:
        raise ScraperError(f"Failed to fetch {url}: {exc}") from exc


def check_robots_allowed(
    session: requests.Session,
    base_url: str,
    target_url: str,
    user_agent: str = DEFAULT_USER_AGENT,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
) -> tuple[bool, str]:
    """Check robots.txt rules for the target URL before scraping."""
    robots_url = urljoin(base_url.rstrip("/") + "/", "robots.txt")
    try:
        response = session.get(robots_url, timeout=timeout)
    except requests.exceptions.RequestException as exc:
        raise ScraperError(f"Failed to inspect {robots_url}: {exc}") from exc

    if response.status_code == 404:
        return True, f"No robots.txt restrictions found at {robots_url} (HTTP 404)."
    if response.status_code >= 400:
        raise ScraperError(
            f"Unexpected status HTTP {response.status_code} when reading {robots_url}."
        )

    parser = RobotFileParser()
    parser.set_url(robots_url)
    parser.parse(response.text.splitlines())
    allowed = parser.can_fetch(user_agent, target_url)
    detail = (
        f"Allowed by {robots_url} (HTTP {response.status_code})."
        if allowed
        else f"Disallowed by {robots_url} for User-Agent {user_agent!r}."
    )
    return allowed, detail


def parse_quotes_and_next_url(
    html: str | bytes,
    current_url: str,
    selectors: QuoteSelectors = QuoteSelectors(),
) -> tuple[list[dict[str, Any]], str | None]:
    """Parse quote dictionaries and the next pagination URL from one HTML page."""
    soup = BeautifulSoup(html, "html.parser")
    quotes: list[dict[str, Any]] = []

    for block in soup.select(selectors.quote_block):
        text_el = block.select_one(selectors.text)
        author_el = block.select_one(selectors.author)
        if text_el is None or author_el is None:
            continue

        text = text_el.get_text(strip=True)
        author = author_el.get_text(strip=True)
        if not text or not author:
            continue

        tags = [
            tag_text
            for tag_el in block.select(selectors.tag)
            if (tag_text := tag_el.get_text(strip=True))
        ]
        quotes.append({"text": text, "author": author, "tags": tags})

    next_el = soup.select_one(selectors.next_page)
    if next_el is None:
        return quotes, None

    href = next_el.get("href")
    if not isinstance(href, str) or not href.strip():
        return quotes, None

    return quotes, urljoin(current_url, href.strip())


def scrape_quotes(
    base_url: str = DEFAULT_BASE_URL,
    user_agent: str = DEFAULT_USER_AGENT,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    delay_seconds: float = DEFAULT_DELAY_SECONDS,
    max_pages: int | None = None,
    check_robots: bool = True,
    selectors: QuoteSelectors = QuoteSelectors(),
    session: requests.Session | None = None,
) -> list[dict[str, Any]]:
    """Scrape quotes across paginated pages politely and return all records."""
    if max_pages is not None and max_pages < 1:
        raise ValueError("max_pages must be at least 1 when provided.")
    if delay_seconds < 0:
        raise ValueError("delay_seconds must be non-negative.")

    owns_session = session is None
    active_session = session or create_session(user_agent)
    start_url = base_url.rstrip("/") + "/"

    try:
        if check_robots:
            allowed, detail = check_robots_allowed(
                active_session,
                base_url=base_url,
                target_url=start_url,
                user_agent=user_agent,
                timeout=timeout,
            )
            print(f"[robots.txt] {detail}")
            if not allowed:
                raise ScraperError(detail)
            if delay_seconds > 0:
                time.sleep(delay_seconds)

        all_quotes: list[dict[str, Any]] = []
        visited_urls: set[str] = set()
        current_url: str | None = start_url
        page_number = 0

        while current_url and current_url not in visited_urls:
            if max_pages is not None and page_number >= max_pages:
                break

            visited_urls.add(current_url)
            page_number += 1
            response = fetch_response(active_session, current_url, timeout=timeout)
            page_quotes, next_url = parse_quotes_and_next_url(
                response.content,
                current_url=current_url,
                selectors=selectors,
            )
            all_quotes.extend(page_quotes)
            print(f"[page {page_number}] Collected {len(page_quotes)} quotes from {current_url}")

            if next_url and next_url not in visited_urls:
                if (max_pages is None or page_number < max_pages) and delay_seconds > 0:
                    time.sleep(delay_seconds)
                current_url = next_url
            else:
                current_url = None

        return all_quotes
    finally:
        if owns_session:
            active_session.close()


def _top_items(counts: Counter[str]) -> tuple[list[str], int]:
    """Return all keys tied for the maximum count and the maximum count itself."""
    if not counts:
        return [], 0
    max_count = max(counts.values())
    winners = sorted(item for item, count in counts.items() if count == max_count)
    return winners, max_count


def summarize_quotes(quotes: list[dict[str, Any]]) -> ScraperSummary:
    """Calculate total quotes, top author(s), and top tag(s)."""
    author_counts = Counter(q["author"] for q in quotes if q.get("author"))
    tag_counts = Counter(
        tag for q in quotes for tag in q.get("tags", []) if tag
    )
    top_authors, top_author_count = _top_items(author_counts)
    top_tags, top_tag_count = _top_items(tag_counts)

    return ScraperSummary(
        total_quotes=len(quotes),
        unique_authors=len(author_counts),
        top_authors=top_authors,
        top_author_count=top_author_count,
        unique_tags=len(tag_counts),
        top_tags=top_tags,
        top_tag_count=top_tag_count,
    )


def save_json(quotes: list[dict[str, Any]], output_path: Path) -> None:
    """Save scraped quote records as UTF-8 formatted JSON."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as handle:
        json.dump(quotes, handle, indent=2, ensure_ascii=False)


def save_text(
    quotes: list[dict[str, Any]],
    output_path: Path,
    source_url: str = DEFAULT_BASE_URL,
) -> None:
    """Save scraped quote records in a human-readable plain-text layout."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        f"Quotes Scraped from {source_url}",
        f"Total Quotes: {len(quotes)}",
        "=" * 72,
        "",
    ]

    for index, quote in enumerate(quotes, start=1):
        tags_display = ", ".join(quote.get("tags", [])) or "(none)"
        lines.extend(
            [
                f"{index}. {quote['text']}",
                f"   Author: {quote['author']}",
                f"   Tags:   {tags_display}",
                "",
            ]
        )

    output_path.write_text("\n".join(lines), encoding="utf-8")


def format_summary(summary: ScraperSummary) -> str:
    """Format the summary metrics for terminal output."""
    authors_display = (
        f"{', '.join(summary.top_authors)} ({summary.top_author_count} quotes)"
        if summary.top_authors
        else "N/A"
    )
    tags_display = (
        f"{', '.join(summary.top_tags)} ({summary.top_tag_count} occurrences)"
        if summary.top_tags
        else "N/A"
    )
    return "\n".join(
        [
            "",
            "--- Scrape Summary ---",
            f"Total quotes scraped : {summary.total_quotes}",
            f"Unique authors       : {summary.unique_authors}",
            f"Most quoted author   : {authors_display}",
            f"Unique tags          : {summary.unique_tags}",
            f"Most common tag      : {tags_display}",
        ]
    )


def build_arg_parser() -> argparse.ArgumentParser:
    """Build the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description="Polite web scraper for quotes.toscrape.com."
    )
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL, help="Target site URL.")
    parser.add_argument(
        "--delay",
        type=float,
        default=DEFAULT_DELAY_SECONDS,
        help="Seconds to wait between HTTP requests (default: 1.0).",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT_SECONDS,
        help="Request timeout in seconds (default: 10.0).",
    )
    parser.add_argument(
        "--max-pages",
        type=int,
        default=None,
        help="Optional cap on the number of pages to fetch.",
    )
    parser.add_argument(
        "--json-out",
        type=Path,
        default=DEFAULT_JSON_PATH,
        help="Output path for JSON data (default: quotes.json).",
    )
    parser.add_argument(
        "--text-out",
        type=Path,
        default=DEFAULT_TEXT_PATH,
        help="Output path for readable text data (default: quotes.txt).",
    )
    parser.add_argument(
        "--skip-robots",
        action="store_true",
        help="Skip checking /robots.txt before scraping.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the scraper CLI workflow."""
    args = build_arg_parser().parse_args(argv)
    try:
        quotes = scrape_quotes(
            base_url=args.base_url,
            timeout=args.timeout,
            delay_seconds=args.delay,
            max_pages=args.max_pages,
            check_robots=not args.skip_robots,
        )
    except (ScraperError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if not quotes:
        print("Warning: No quotes were found on the target pages.", file=sys.stderr)

    save_json(quotes, args.json_out)
    save_text(quotes, args.text_out, source_url=args.base_url)
    summary = summarize_quotes(quotes)
    print(format_summary(summary))
    print(f"Saved JSON output    : {args.json_out}")
    print(f"Saved text output    : {args.text_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
