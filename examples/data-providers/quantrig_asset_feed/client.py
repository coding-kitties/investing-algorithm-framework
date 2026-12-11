import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime
from typing import List, Tuple

BASE_URL = "https://api.assetfeed.com/api/v2"
CHART_PATH = "/get_chart_data"
KINDS = ("mentions", "index")
HISTORY_DAYS = (7, 30, 90, 365)
MAX_HISTORY_DAYS = 365
MAX_BODY_BYTES = 2_000_000


class AssetFeedError(Exception):
    """Raised when AssetFeed cannot answer a request."""

    def __init__(self, message: str, status: int = None):
        super().__init__(message)
        self.status = status


class AssetFeedClient:
    """
    Minimal client for the AssetFeed chart endpoint. It reads the daily
    mention counts ("mentions") or the Sentiment Index from 0 (very bearish)
    to 100 (very bullish) ("index") of one coin.

    Args:
        api_key (str): Your AssetFeed API key.
        base_url (str): The API root. Only change it for tests.
        timeout (float): Seconds to wait for an answer.
    """

    def __init__(
        self,
        api_key: str,
        base_url: str = BASE_URL,
        timeout: float = 20,
    ):
        if not api_key or not api_key.strip():
            raise AssetFeedError(
                "An AssetFeed API key is required. "
                "See https://assetfeed.com/market-data/api"
            )

        self._api_key = api_key.strip()
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout

    def get_series(
        self, coin: str, kind: str, days: int = MAX_HISTORY_DAYS
    ) -> List[Tuple[date, float]]:
        """
        Returns the daily points of a coin, oldest first, as
        (UTC date, value) pairs. Days without a value are left out.
        The last point can be today, which is not over yet.

        Args:
            coin (str): A symbol like "BTC" or a name like "bitcoin".
            kind (str): "mentions" or "index".
            days (int): How far back to read: 7, 30, 90 or 365.
        """
        if kind not in KINDS:
            raise AssetFeedError(
                f"Unknown feed kind '{kind}'. Use one of: "
                f"{', '.join(KINDS)}."
            )

        if days not in HISTORY_DAYS:
            raise AssetFeedError(
                f"AssetFeed returns {', '.join(map(str, HISTORY_DAYS))} "
                f"days of history, not {days}."
            )

        query = urllib.parse.urlencode(
            {"class": "crypto", "identifier": coin, "kind": kind,
             "days": days}
        )
        request = urllib.request.Request(
            f"{self._base_url}{CHART_PATH}?{query}",
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Accept": "application/json",
            },
        )

        try:
            with urllib.request.urlopen(
                request, timeout=self._timeout
            ) as response:
                body = response.read(MAX_BODY_BYTES)
        except urllib.error.HTTPError as error:
            raise AssetFeedError(
                f"AssetFeed answered HTTP {error.code} for {coin}: "
                f"{self._error_message(error)}",
                status=error.code,
            ) from error
        except urllib.error.URLError as error:
            raise AssetFeedError(
                f"AssetFeed could not be reached: {error.reason}"
            ) from error

        return self._parse_series(body, coin)

    @staticmethod
    def _error_message(error: urllib.error.HTTPError) -> str:
        try:
            payload = json.loads(error.read(MAX_BODY_BYTES))
            message = payload["error"]["message"]
        except (ValueError, KeyError, TypeError):
            return error.reason or "no details"

        return str(message)

    @staticmethod
    def _parse_series(body: bytes, coin: str) -> List[Tuple[date, float]]:
        try:
            payload = json.loads(body)
            series = payload["data"]["series"]
        except (ValueError, KeyError, TypeError) as error:
            raise AssetFeedError(
                f"AssetFeed returned no series for {coin}."
            ) from error

        if not payload.get("success") or not isinstance(series, list):
            raise AssetFeedError(f"AssetFeed returned no series for {coin}.")

        points = {}

        for point in series:
            if not isinstance(point, dict):
                continue

            value = point.get("value")

            if isinstance(value, bool) \
                    or not isinstance(value, (int, float)):
                continue

            try:
                day = datetime.strptime(point["date"], "%Y-%m-%d").date()
            except (KeyError, TypeError, ValueError):
                continue

            points[day] = float(value)

        return sorted(points.items())
