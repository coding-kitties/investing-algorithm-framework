"""Daily, split-adjusted US stock and ETF candles for backtesting."""

import json
import math
import os
import re
from datetime import date, datetime, time, timezone
from http.client import HTTPException, HTTPSConnection
from urllib.parse import urlencode

import polars as pl

from investing_algorithm_framework.domain import OperationalException
from .ohlcv_base import OHLCVDataProviderBase

_US_SYMBOL = re.compile(r"[A-Z][A-Z0-9]*(?:[.-][A-Z])?(?:\.US)?")
_FIELDS = ("open", "high", "low", "close", "volume")
_SCHEMA = {
    "Datetime": pl.Datetime("us", "UTC"),
    **{name.title(): pl.Float64 for name in _FIELDS},
}


def _fetch_page(ref, start, end, key):
    params = urlencode({
        "interval": "1d", "order": "asc", "limit": 2000,
        "from": start, "to": end, "price_type": "official_close",
        "adjust": "back", "adjust_scope": "split",
    })
    # Keep the private header on the fixed API host. Never follow redirects.
    conn = HTTPSConnection("openapi.sosovalue.com", timeout=15)
    try:
        conn.request(
            "GET", f"/openapi/v3/instruments/{ref}/candles?{params}",
            headers={"x-soso-api-key": key},
        )
        response = conn.getresponse()
        if response.status != 200:
            raise OperationalException(
                f"SoSoValue HTTP {response.status} for {ref}"
            )
        page = json.load(response)
    except (HTTPException, OSError, ValueError):
        raise OperationalException(
            f"Could not read SoSoValue candles for {ref}"
        ) from None
    finally:
        conn.close()

    if not isinstance(page, dict) or str(page.get("code")) != "0":
        raise OperationalException(
            f"SoSoValue rejected {ref}. Check access, dates and quota."
        )
    if page.get("warnings"):
        # A warning may indicate a missing split factor or truncated range.
        raise OperationalException(
            f"SoSoValue reported warnings for {ref}. "
            "Check coverage and adjustments."
        )
    return page


def _parse_day(value):
    day = date.fromisoformat(value)
    if day.isoformat() != value:
        raise ValueError
    return day


def _parse_values(bar):
    if any(isinstance(bar[k], bool) for k in _FIELDS):
        raise ValueError
    values = tuple(float(bar[k]) for k in _FIELDS)
    opening, high, low, close, volume = values
    if not all(map(math.isfinite, values)) or volume < 0:
        raise ValueError
    if not (0 < low <= min(opening, close) <= max(opening, close) <= high):
        raise ValueError
    return values


class SoSoValueOHLCVDataProvider(OHLCVDataProviderBase):
    """Opt-in US daily bars. Set SOSO_API_KEY for network requests."""

    market_name = "SOSOVALUE"
    timeframe_map = {"1d": "1d"}
    data_provider_identifier = "sosovalue_ohlcv_data_provider"

    def _validate_symbol(self, data_source):
        # Selection should work offline, including when using cached data.
        return bool(_US_SYMBOL.fullmatch(data_source.symbol or ""))

    def _download_ohlcv(
        self, symbol: str, time_frame, start_date: datetime, end_date: datetime
    ) -> pl.DataFrame:
        if getattr(time_frame, "value", time_frame) != "1d":
            raise OperationalException("SoSoValue requires a 1d time frame.")
        if not _US_SYMBOL.fullmatch(symbol):
            raise OperationalException("Use a US ticker like AAPL or AAPL.US.")
        if start_date is None or end_date is None or start_date > end_date:
            raise OperationalException("Provide a valid daily date range.")
        ref = symbol.removesuffix(".US") + ".US"
        key = os.environ.get("SOSO_API_KEY", "").strip()
        if not key or not key.isascii() or not key.isprintable():
            raise OperationalException("Set SOSO_API_KEY to download candles.")

        start, end = start_date.date(), end_date.date()
        rows = {}
        while start <= end:
            page = _fetch_page(ref, start, end, key)
            try:
                bars = page["data"]["candles"]
                if not isinstance(bars, list):
                    raise ValueError
                for bar in bars:
                    if bar.get("provisional") is True:
                        continue
                    if bar.get("provisional", False) is not False:
                        raise ValueError
                    day = _parse_day(bar["trade_date"])
                    if not start <= day <= end or day in rows:
                        raise ValueError
                    # Use the exchange session as the daily bar label.
                    stamp = datetime.combine(day, time.min, timezone.utc)
                    rows[day] = (stamp, *_parse_values(bar))

                pagination = page.get("pagination") or {}
                cursor = pagination.get("next_cursor")
                if not cursor:
                    if pagination.get("has_more"):
                        raise ValueError
                    break
                # The cursor already denotes the next inclusive start.
                next_day = _parse_day(cursor)
                if next_day <= start:
                    raise ValueError
                start = next_day
            except (AttributeError, KeyError, TypeError, ValueError,
                    OverflowError):
                raise OperationalException(
                    f"Invalid SoSoValue candles or pagination for {ref}"
                ) from None

        return pl.DataFrame(
            list(rows.values()), schema=_SCHEMA, orient="row"
        ).sort("Datetime")
