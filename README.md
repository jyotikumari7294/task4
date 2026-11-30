# Web Scraper for Quotes (`InternCircle Project 04`)

A polite, resilient Python web scraper built with `requests` and `beautifulsoup4` to extract paginated quotes into structured JSON (`quotes.json`) and readable plain text (`quotes.txt`), along with summary statistics.

## Target Source & Why Scraping Is Allowed

- **Source:** `https://quotes.toscrape.com`
- **Why it is permitted:** `quotes.toscrape.com` is a public sandbox website created specifically for practicing web scraping. It contains no personal user data, requires no login, and has no `/robots.txt` restrictions (checked programmatically at runtime; `/robots.txt` returns HTTP 404).

## Politeness & Reliability Rules

1. **Descriptive `User-Agent`:** Identifies the educational script (`InternCircle-Project04-QuoteScraper/1.0 (+educational-practice)`).
2. **`robots.txt` Check:** Fetches `/robots.txt` before scraping page 1 and stops if crawling is disallowed (`--skip-robots` can override for custom targets if needed).
3. **Request Timeouts:** Every HTTP request enforces `timeout=10` seconds so the script never hangs indefinitely.
4. **Rate Limiting / Polite Delay:** Waits `1.0` second (`time.sleep(1.0)`) between consecutive HTTP requests to avoid overloading the server.
5. **Defensive Parsing & Error Handling:**
   - Calls `response.raise_for_status()` and handles `requests.exceptions.RequestException` cleanly via `ScraperError`.
   - Checks selector results for `None` before calling `.get_text()`.
   - Centralizes all CSS selectors in `QuoteSelectors` inside `scraper.py` so site layout changes are easy to update in one place.
   - Tracks visited URLs to prevent accidental infinite pagination loops.

## Project Structure

- `scraper.py` — Main scraper module and CLI entry point
- `tests/test_scraper.py` — Unit tests covering parsing, `None`-safety, `robots.txt`, error handling, delays, and output formatting
- `requirements.txt` — Python dependencies (`requests`, `beautifulsoup4`)
- `quotes.json` — Scraped quotes formatted as UTF-8 JSON (`indent=2, ensure_ascii=False`)
- `quotes.txt` — Human-readable plain-text version of the scraped quotes

## Setup & Usage

Create and activate a virtual environment, then install dependencies:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Run the scraper:

```powershell
python scraper.py
```

Optional CLI flags:

```powershell
python scraper.py --delay 1.0 --timeout 10 --max-pages 5 --json-out quotes.json --text-out quotes.txt
```

Run the unit tests:

```powershell
python -m unittest discover -s tests -v
```

## Verified Output Summary

Running `python scraper.py` against `https://quotes.toscrape.com` collected all 10 pages:

```text
Total quotes scraped : 100
Unique authors       : 50
Most quoted author   : Albert Einstein (10 quotes)
Unique tags          : 137
Most common tag      : love (14 occurrences)
```
# task4
