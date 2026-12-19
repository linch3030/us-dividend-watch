#!/usr/bin/env python3
"""Fetch recent dividend events for the configured US tickers."""

from __future__ import annotations

import json
import math
import re
import time
from datetime import date, datetime, timezone
from html.parser import HTMLParser
from http.cookiejar import CookieJar
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urljoin
from urllib.request import (
    HTTPCookieProcessor,
    OpenerDirector,
    Request,
    build_opener,
    urlopen,
)
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
WATCHLIST_PATH = ROOT / "data" / "watchlist.json"
OUTPUT_PATH = ROOT / "data" / "dividends.json"
YAHOO_SOURCE = "Yahoo Finance Chart API (unofficial)"
OFFICIAL_DIVIDEND_SOURCES = {
    "GOOY": (
        "YieldMax",
        "https://yieldmaxetfs.com/our-etfs/gooy/",
        "distribution per share",
    ),
    "NVDY": (
        "YieldMax",
        "https://yieldmaxetfs.com/our-etfs/nvdy/",
        "distribution per share",
    ),
    "YMAX": (
        "YieldMax",
        "https://yieldmaxetfs.com/our-etfs/ymax/",
        "distribution per share",
    ),
    "YQQQ": (
        "YieldMax",
        "https://yieldmaxetfs.com/our-etfs/yqqq/",
        "distribution per share",
    ),
    "USOY": (
        "Defiance",
        "https://www.defianceetfs.com/usoy/",
        "amount ($)",
    ),
    "IWMY": (
        "Defiance",
        "https://www.defianceetfs.com/iwmy/",
        "amount ($)",
    ),
    "PFF": (
        "iShares",
        "https://www.ishares.com/us/products/239826/ishares-preferred-and-income-securities-etf",
        "total distribution",
    ),
}
ROUNDHILL_DISTRIBUTION_SOURCES = {
    "QDTE": "https://www.roundhillinvestments.com/etf/qdte/",
}
TIMEOUT_SECONDS = 20
MAX_ATTEMPTS = 3


def fetch_url(
    url: str,
    symbol: str,
    source: str,
    user_agent: str,
    *,
    data: bytes | None = None,
    headers: dict[str, str] | None = None,
    opener: OpenerDirector | None = None,
) -> bytes:
    request_headers = {"User-Agent": user_agent}
    if headers:
        request_headers.update(headers)
    request = Request(url, data=data, headers=request_headers)
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            response_context = (
                urlopen(request, timeout=TIMEOUT_SECONDS)
                if opener is None
                else opener.open(request, timeout=TIMEOUT_SECONDS)
            )
            with response_context as response:
                return response.read()
        except HTTPError as error:
            retryable = error.code == 429 or 500 <= error.code < 600
            if not retryable or attempt == MAX_ATTEMPTS:
                raise RuntimeError(
                    f"{symbol}: {source} returned HTTP {error.code}"
                ) from error
        except (TimeoutError, URLError) as error:
            if attempt == MAX_ATTEMPTS:
                raise RuntimeError(
                    f"{symbol}: {source} request failed: {error}"
                ) from error

        time.sleep(2 ** (attempt - 1))

    raise RuntimeError(f"{symbol}: {source} returned no response")


class HTMLTableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tables: list[list[list[str]]] = []
        self._table_depth = 0
        self._rows: list[list[str]] = []
        self._row: list[str] | None = None
        self._cell: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        _ = attrs
        if tag == "table":
            self._table_depth += 1
            if self._table_depth == 1:
                self._rows = []
        elif self._table_depth == 1 and tag == "tr":
            self._row = []
        elif self._table_depth == 1 and tag in ("td", "th") and self._row is not None:
            self._cell = []

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.append(data)

    def handle_endtag(self, tag: str) -> None:
        if self._table_depth == 1 and tag in ("td", "th") and self._cell is not None:
            if self._row is not None:
                self._row.append(" ".join("".join(self._cell).split()))
            self._cell = None
        elif self._table_depth == 1 and tag == "tr" and self._row is not None:
            if self._row:
                self._rows.append(self._row)
            self._row = None
        elif tag == "table":
            if self._table_depth == 1:
                self.tables.append(self._rows)
            self._table_depth = max(0, self._table_depth - 1)


def parse_official_dividends(
    html: str,
    symbol: str,
    provider: str,
    amount_header: str,
    cutoff: date,
    today: date,
) -> list[dict[str, object]]:
    parser = HTMLTableParser()
    parser.feed(html)
    normalized_amount_header = re.sub(
        r"[^a-z0-9]+", " ", amount_header.lower()
    ).strip()

    for table in parser.tables:
        for header_index, header in enumerate(table):
            normalized_headers = [
                re.sub(r"[^a-z0-9]+", " ", cell.lower()).strip()
                for cell in header
            ]
            try:
                date_index = normalized_headers.index("ex date")
            except ValueError:
                try:
                    date_index = normalized_headers.index("ex div date")
                except ValueError:
                    continue
            try:
                amount_index = normalized_headers.index(normalized_amount_header)
            except ValueError:
                continue

            rows: list[dict[str, object]] = []
            for cells in table[header_index + 1:]:
                if max(date_index, amount_index) >= len(cells):
                    continue
                try:
                    event_date = parse_provider_date(cells[date_index])
                    amount_text = re.sub(r"[^0-9.eE+-]", "", cells[amount_index])
                    amount = float(amount_text)
                except (ValueError, OverflowError):
                    continue

                if cutoff <= event_date <= today and math.isfinite(amount) and amount > 0:
                    rows.append(
                        {
                            "symbol": symbol,
                            "date": event_date.isoformat(),
                            "amount_usd": amount,
                        }
                    )

            if rows:
                return sorted(rows, key=lambda row: str(row["date"]))

    raise RuntimeError(f"{symbol}: {provider} distribution table was not found or had no records")


def parse_provider_date(value: str) -> date:
    for date_format in (
        "%m/%d/%Y",
        "%b %d, %Y",
        "%B %d, %Y",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d",
    ):
        try:
            return datetime.strptime(value.strip(), date_format).date()
        except ValueError:
            continue
    raise ValueError(f"Unrecognized distribution date: {value!r}")


def fetch_official_dividends(
    symbol: str,
    cutoff: date,
    today: date,
) -> tuple[list[dict[str, object]], str]:
    if symbol in ROUNDHILL_DISTRIBUTION_SOURCES:
        return fetch_roundhill_dividends(symbol, cutoff, today)

    provider, url, amount_header = OFFICIAL_DIVIDEND_SOURCES[symbol]
    html = fetch_url(url, symbol, provider, "Mozilla/5.0").decode("utf-8", "replace")
    rows = parse_official_dividends(
        html, symbol, provider, amount_header, cutoff, today
    )
    return rows, f"{provider} official website"


def parse_roundhill_dividends(
    payload: object,
    symbol: str,
    cutoff: date,
    today: date,
) -> list[dict[str, object]]:
    if not isinstance(payload, list):
        raise RuntimeError(
            f"{symbol}: Roundhill returned an invalid distribution payload"
        )

    rows: list[dict[str, object]] = []
    for record in payload:
        if not isinstance(record, list) or len(record) < 5:
            raise RuntimeError(
                f"{symbol}: Roundhill returned a malformed distribution row"
            )
        if record[0] == "Declaration":
            continue
        if not isinstance(record[1], str):
            raise RuntimeError(f"{symbol}: Roundhill returned an invalid ex-date")

        try:
            event_date = parse_provider_date(record[1])
        except ValueError as error:
            raise RuntimeError(
                f"{symbol}: Roundhill returned an invalid ex-date"
            ) from error
        if not cutoff <= event_date <= today:
            continue

        amount_value = record[4]
        if isinstance(amount_value, bool) or not isinstance(amount_value, (int, float, str)):
            raise RuntimeError(
                f"{symbol}: Roundhill returned an invalid distribution amount"
            )
        try:
            amount = float(amount_value)
        except (ValueError, OverflowError) as error:
            raise RuntimeError(
                f"{symbol}: Roundhill returned an invalid distribution amount"
            ) from error
        if not math.isfinite(amount) or amount <= 0:
            raise RuntimeError(
                f"{symbol}: Roundhill returned an invalid distribution amount"
            )

        rows.append(
            {
                "symbol": symbol,
                "date": event_date.isoformat(),
                "amount_usd": amount,
            }
        )

    if not rows:
        raise RuntimeError(f"{symbol}: Roundhill returned no valid distribution records")
    return sorted(rows, key=lambda row: str(row["date"]))


def fetch_roundhill_dividends(
    symbol: str,
    cutoff: date,
    today: date,
) -> tuple[list[dict[str, object]], str]:
    page_url = ROUNDHILL_DISTRIBUTION_SOURCES[symbol]
    server_url = urljoin(page_url, "../../assets/php/server.php")
    distribution_url = urljoin(page_url, "../../assets/php/distribution-call.php")
    opener = build_opener(HTTPCookieProcessor(CookieJar()))
    user_agent = "Mozilla/5.0"

    fetch_url(page_url, symbol, "Roundhill", user_agent, opener=opener)
    token = fetch_url(
        server_url,
        symbol,
        "Roundhill token endpoint",
        user_agent,
        headers={"Referer": page_url},
        opener=opener,
    ).decode("utf-8", "replace").strip()
    if not token:
        raise RuntimeError(f"{symbol}: Roundhill returned an empty request token")

    request_data = urlencode(
        {
            "upperetf": symbol,
            "loweretf": f"{symbol.lower()}/",
            "token": token,
            "is_ajax": "1",
        }
    ).encode("utf-8")
    response = fetch_url(
        distribution_url,
        symbol,
        "Roundhill distribution endpoint",
        user_agent,
        data=request_data,
        headers={
            "Accept": "*/*",
            "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
            "Origin": "https://www.roundhillinvestments.com",
            "Referer": page_url,
            "X-Requested-With": "XMLHttpRequest",
        },
        opener=opener,
    )
    try:
        payload = json.loads(response.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise RuntimeError(f"{symbol}: Roundhill returned invalid JSON") from error
    rows = parse_roundhill_dividends(payload, symbol, cutoff, today)
    return rows, "Roundhill official website"


def fetch_symbol_data(symbol: str, cutoff: date) -> tuple[list[dict[str, object]], float | None]:
    query = urlencode({"range": "5y", "interval": "1d", "events": "div"})
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?{query}"
    response_data = json.loads(
        fetch_url(url, symbol, YAHOO_SOURCE, "dividend-watch/1.0").decode("utf-8")
    )

    chart = response_data.get("chart")
    if not isinstance(chart, dict):
        raise RuntimeError(f"{symbol}: response is missing chart data")
    chart_error = chart.get("error")
    if chart_error:
        raise RuntimeError(f"{symbol}: Yahoo Finance error: {chart_error}")
    results = chart.get("result")
    if not isinstance(results, list) or not results:
        raise RuntimeError(f"{symbol}: no chart data was returned")
    result = results[0]
    if not isinstance(result, dict):
        raise RuntimeError(f"{symbol}: invalid chart result")

    price: float | None = None
    meta = result.get("meta")
    if isinstance(meta, dict):
        try:
            price = float(meta["regularMarketPrice"])
        except (KeyError, TypeError, ValueError, OverflowError):
            price = None

    events = result.get("events") or {}
    if not isinstance(events, dict):
        raise RuntimeError(f"{symbol}: invalid dividend event data")
    dividends = events.get("dividends") or {}
    if not isinstance(dividends, dict):
        raise RuntimeError(f"{symbol}: invalid dividend records")

    rows: list[dict[str, object]] = []
    for event in dividends.values():
        if not isinstance(event, dict):
            raise RuntimeError(f"{symbol}: invalid dividend event")
        try:
            event_date = datetime.fromtimestamp(
                int(event["date"]), tz=timezone.utc
            ).astimezone(ZoneInfo("America/New_York")).date()
            amount = float(event["amount"])
        except (KeyError, TypeError, ValueError, OverflowError) as error:
            raise RuntimeError(f"{symbol}: malformed dividend event: {event}") from error

        if event_date >= cutoff:
            rows.append(
                {
                    "symbol": symbol,
                    "date": event_date.isoformat(),
                    "amount_usd": amount,
                }
            )

    return sorted(rows, key=lambda row: (str(row["date"]), str(row["symbol"]))), price


def load_symbols() -> list[str]:
    try:
        config = json.loads(WATCHLIST_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise RuntimeError(f"Cannot read {WATCHLIST_PATH}: {error}") from error

    symbols = config.get("symbols") if isinstance(config, dict) else None
    if not isinstance(symbols, list) or not symbols:
        raise RuntimeError("data/watchlist.json must contain a non-empty symbols array")

    normalized: list[str] = []
    for value in symbols:
        if not isinstance(value, str):
            raise RuntimeError(f"Invalid ticker in data/watchlist.json: {value!r}")
        symbol = value.strip().upper()
        if not re.fullmatch(r"[A-Z][A-Z0-9.-]{0,11}", symbol):
            raise RuntimeError(f"Invalid ticker in data/watchlist.json: {value!r}")
        if symbol not in normalized:
            normalized.append(symbol)
    return normalized


def main() -> None:
    symbols = load_symbols()
    today = datetime.now(ZoneInfo("America/New_York")).date()
    cutoff = date(today.year - 5, today.month, today.day)
    all_dividends: list[dict[str, object]] = []
    prices: dict[str, float] = {}
    dividend_sources: dict[str, str] = {}

    for index, symbol in enumerate(symbols):
        if index:
            time.sleep(1)
        rows, price = fetch_symbol_data(symbol, cutoff)
        dividend_sources[symbol] = YAHOO_SOURCE
        if (
            symbol in OFFICIAL_DIVIDEND_SOURCES
            or symbol in ROUNDHILL_DISTRIBUTION_SOURCES
        ):
            try:
                official_rows, source = fetch_official_dividends(symbol, cutoff, today)
            except (RuntimeError, ValueError) as error:
                print(f"{symbol}: {error}; using Yahoo Finance dividend data")
            else:
                rows = official_rows
                dividend_sources[symbol] = source
        all_dividends.extend(rows)
        if price is not None:
            prices[symbol] = price
        print(
            f"{symbol}: {len(rows)} dividend record(s) in the last five years "
            f"({dividend_sources[symbol]})"
        )

    payload = {
        "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": "Issuer dividend data where available; Yahoo Finance fallback and prices",
        "dividend_sources": dividend_sources,
        "price_source": YAHOO_SOURCE,
        "range": "latest 5 years",
        "symbols": symbols,
        "prices": prices,
        "dividends": sorted(
            all_dividends, key=lambda row: (str(row["date"]), str(row["symbol"])), reverse=True
        ),
    }

    temporary_path = OUTPUT_PATH.with_suffix(".json.tmp")
    temporary_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    temporary_path.replace(OUTPUT_PATH)
    print(f"Wrote {len(all_dividends)} record(s) to {OUTPUT_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
