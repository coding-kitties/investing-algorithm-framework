from datetime import datetime, timezone
import tempfile
from unittest import TestCase

import pandas as pd

from investing_algorithm_framework import (
    CSVOHLCVDataProvider,
    CSVTickerDataProvider,
    DataSource,
    PandasOHLCVDataProvider,
)


def _sample_rows():
    return [
        ("2024-01-01 00:00:00", 100.0, 105.0, 95.0, 102.0, 1000.0),
        ("2024-01-02 00:00:00", 102.0, 107.0, 97.0, 104.0, 1100.0),
        ("2024-01-03 00:00:00", 104.0, 109.0, 99.0, 106.0, 1200.0),
        ("2024-01-04 00:00:00", 106.0, 111.0, 101.0, 108.0, 1300.0),
        ("2024-01-05 00:00:00", 108.0, 113.0, 103.0, 110.0, 1400.0),
    ]


def _write_csv(path, rows):
    with open(path, "w") as handle:
        handle.write("Datetime,Open,High,Low,Close,Volume\n")
        for row in rows:
            dt, o, h, l, c, v = row
            handle.write(f"{dt},{o},{h},{l},{c},{v}\n")


def _make_pandas_df(rows):
    return pd.DataFrame(
        rows,
        columns=["Datetime", "Open", "High", "Low", "Close", "Volume"],
    )


class TestOfflineOHLCVReads(TestCase):

    def test_unsorted_csv_and_pandas_providers_sort_and_bound_correctly(self):
        descending = list(reversed(_sample_rows()))
        source = DataSource(
            symbol="BTC/EUR",
            time_frame="1d",
            market="BINANCE",
            data_type="OHLCV",
        )
        start = datetime(2024, 1, 2, tzinfo=timezone.utc)
        end = datetime(2024, 1, 4, tzinfo=timezone.utc)

        with tempfile.TemporaryDirectory() as tmp_dir:
            csv_file = f"{tmp_dir}/btc_desc.csv"
            _write_csv(csv_file, descending)

            csv_provider = CSVOHLCVDataProvider(
                storage_path=csv_file,
                symbol="BTC/EUR",
                time_frame="1d",
                market="BINANCE",
            )
            self.assertEqual(
                csv_provider._start_date_data_source,
                datetime(2024, 1, 1, tzinfo=timezone.utc),
            )
            self.assertEqual(
                csv_provider._end_date_data_source,
                datetime(2024, 1, 5, tzinfo=timezone.utc),
            )
            self.assertTrue(
                csv_provider.has_data(source, start_date=start, end_date=end)
            )
            self.assertTrue(csv_provider.data["Datetime"].is_sorted())

            ticker_provider = CSVTickerDataProvider(
                storage_path=csv_file,
                symbol="BTC/EUR",
                market="BINANCE",
            )
            self.assertTrue(
                ticker_provider.has_data(
                    DataSource(
                        symbol="BTC/EUR",
                        market="BINANCE",
                        data_type="TICKER",
                    ),
                    start_date=start,
                    end_date=end,
                )
            )
            quote = ticker_provider.get_data(
                date=datetime(2024, 1, 3, tzinfo=timezone.utc)
            )
            self.assertEqual(quote["close"], 106.0)

        pd_provider = PandasOHLCVDataProvider(
            dataframe=_make_pandas_df(descending),
            symbol="BTC/EUR",
            time_frame="1d",
            market="BINANCE",
        )
        self.assertEqual(
            pd_provider._start_date_data_source,
            datetime(2024, 1, 1, tzinfo=timezone.utc),
        )
        self.assertEqual(
            pd_provider._end_date_data_source,
            datetime(2024, 1, 5, tzinfo=timezone.utc),
        )
        self.assertTrue(
            pd_provider.has_data(source, start_date=start, end_date=end)
        )
        self.assertTrue(pd_provider.data["Datetime"].is_sorted())

    def test_equal_timestamps_keep_input_order_and_null_is_not_a_bound(self):
        first, second, third = _sample_rows()[:3]
        duplicate = (first[0], *second[1:])
        missing = (None, *second[1:])
        rows = [third, first, missing, duplicate]
        provider = PandasOHLCVDataProvider(
            dataframe=_make_pandas_df(rows),
            symbol="BTC/EUR",
            time_frame="1d",
            market="BINANCE",
        )
        self.assertEqual(
            provider._start_date_data_source,
            datetime(2024, 1, 1, tzinfo=timezone.utc),
        )
        self.assertEqual(
            provider._end_date_data_source,
            datetime(2024, 1, 3, tzinfo=timezone.utc),
        )
        valid = provider.data.drop_nulls("Datetime")
        self.assertEqual(valid["Close"].to_list(), [102.0, 104.0, 106.0])
