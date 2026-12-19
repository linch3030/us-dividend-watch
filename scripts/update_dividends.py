#!/usr/bin/env python3
"""Fetch recent dividend events for the configured US tickers."""

from __future__ import annotations

import json
import re
import time
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
WATCHLIST_PATH = ROOT / "data" / "watchlist.json"
OUTPUT_PATH = ROOT / "data" / "dividends.json"
SOURCE = "Yahoo Finance Chart API (unofficial)"
TIMEOUT_SECONDS = 20
MAX_ATTEMPTS = 3


def fetch_symbol_data(symbol: str, cutoff: date) -> tuple[list[dict[str, object]], float | None]:
    query = urlencode({"range": "5y", "interval": "1d", "events": "div"})
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?{query}"
    request = Request(url, headers={"User-Agent": "dividend-watch/1.0"})
    response_data: dict[str, object] | None = None

    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            with urlopen(request, timeout=TIMEOUT_SECONDS) as response:
                response_data = json.loads(response.read().decode("utf-8"))
            break
        except HTTPError as error:
            retryable = error.code == 429 or 500 <= error.code < 600
            if not retryable or attempt == MAX_ATTEMPTS:
                raise RuntimeError(f"{symbol}: Yahoo Finance returned HTTP {error.code}") from error
        except (TimeoutError, URLError) as error:
            if attempt == MAX_ATTEMPTS:
                raise RuntimeError(f"{symbol}: Yahoo Finance request failed: {error}") from error

        time.sleep(2 ** (attempt - 1))

    if response_data is None:
        raise RuntimeError(f"{symbol}: Yahoo Finance returned no response")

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

    for index, symbol in enumerate(symbols):
        if index:
            time.sleep(1)
        rows, price = fetch_symbol_data(symbol, cutoff)
        all_dividends.extend(rows)
        if price is not None:
            prices[symbol] = price
        print(f"{symbol}: {len(rows)} dividend record(s) in the last five years")

    payload = {
        "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": SOURCE,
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
