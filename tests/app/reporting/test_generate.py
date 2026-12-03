from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import TestCase

from investing_algorithm_framework.app.reporting.generate import (
    get_time_frame_from_file_name,
)
from investing_algorithm_framework.app.reporting.tables.trades_table import (
    create_html_trades_table,
)
from investing_algorithm_framework.domain import Trade


class TestGetTimeFrameFromFileName(TestCase):

    def test_missing_time_frame_raises_value_error(self):
        with self.assertRaisesRegex(
            ValueError,
            "File name does not contain a valid time frame.",
        ):
            get_time_frame_from_file_name("OHLCV_BTC_BITVAVO")

    def test_invalid_time_frame_error_includes_file_name(self):
        file_name = (
            "OHLCV_BTC_BITVAVO_invalid_2026-01-01_2026-01-02.csv"
        )

        with self.assertRaises(ValueError) as context:
            get_time_frame_from_file_name(file_name)

        self.assertIn(file_name, str(context.exception))
        self.assertIn("got 'invalid'", str(context.exception))


class TestCreateHtmlTradesTable(TestCase):

    def test_net_gain_for_partially_closed_short(self):
        opened_at = datetime(2026, 1, 1, tzinfo=timezone.utc)
        trade = Trade(
            id=1, orders=[], target_symbol="BTC", trading_symbol="EUR",
            opened_at=opened_at, closed_at=None, open_price=100, amount=2,
            available_amount=1, cost=200, remaining=0, filled_amount=2,
            status="OPEN", net_gain=-50, last_reported_price=80,
            updated_at=opened_at + timedelta(days=1), is_short=True,
        )
        report = SimpleNamespace(
            trading_symbol="EUR", get_trades=lambda: [trade]
        )

        html = create_html_trades_table(report)

        self.assertIn(">-30.00 EUR (-15.00%)</td>", html)
