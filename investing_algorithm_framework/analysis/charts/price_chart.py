"""Standalone price chart helpers."""

from typing import Iterable

import numpy as np
import pandas as pd
from finterion_charts import ChartSpec, Indicator, Marker, Price

from .._chart_data import individual_run
from ._common import ChartTheme, _EQUITY_COLORS, _resolve_theme


def create_price_chart(
    backtests, ohlcv: pd.DataFrame, *, symbol: str,
    indicators: Iterable[str] = (),
    theme: ChartTheme = "finterion-light",
) -> ChartSpec:
    """Candles, volume, supplied indicator columns and recorded activity.

    Select exactly one run. Pass UTC-indexed OHLCV explicitly: this helper
    never downloads candles. Markers distinguish order submissions, recorded
    fills, trade entries/exits and triggered protective rules. Order updates
    are not claimed to be an execution ledger. A missing exit price is not
    replaced with the last mark. Indicator NaNs stay gaps.
    """
    label, _, _, _, run = individual_run(backtests)
    if not isinstance(ohlcv.index, pd.DatetimeIndex):
        raise TypeError("ohlcv must have a DatetimeIndex.")
    if not isinstance(symbol, str) or not symbol.strip():
        raise ValueError("symbol must be a nonempty string.")
    indicators = tuple(indicators)
    columns = ["Open", "High", "Low", "Close", "Volume"]
    missing = set(columns + list(indicators)) - set(ohlcv.columns)
    if missing:
        raise ValueError(f"OHLCV columns unavailable: {sorted(missing)}")
    frame = ohlcv.copy()
    frame.index = pd.to_datetime(frame.index, utc=True)
    frame = frame.loc[
        (frame.index >= run.backtest_start_date)
        & (frame.index <= run.backtest_end_date)
    ].sort_index()
    if frame.empty:
        raise ValueError("No candles overlap the selected run.")
    if frame.index.hasnans or frame.index.as_unit("ms").has_duplicates:
        raise ValueError("Candles need unique finite millisecond timestamps.")
    if not np.isfinite(frame[columns].to_numpy(dtype=float)).all():
        raise ValueError("OHLCV values must be finite.")
    spec = ChartSpec(
        theme=_resolve_theme(theme), grid="horizontal", initial_zoom={"x": 100},
    )
    spec.with_bars(
        time=frame.index.as_unit("ms").asi8,
        **{column.lower(): frame[column].to_numpy() for column in columns},
    )
    overlays = []
    for index, column in enumerate(indicators):
        values = pd.to_numeric(frame[column], errors="raise").to_numpy(
            dtype=float,
        )
        values[~np.isfinite(values)] = np.nan
        name = f"indicator_{index}"
        spec.with_column(name, values)
        overlays.append(Indicator(
            values=name, label=column, kind="line",
            color=_EQUITY_COLORS[index % len(_EQUITY_COLORS)],
        ))
    spec.add_panel(Price(
        id="price", weight=3, title=f"{label}: {symbol}", type="candles",
        overlays=overlays,
    ))
    spec.with_column("volume", frame["Volume"].to_numpy())
    spec.add_panel(Indicator.panel(
        id="volume", weight=1, title="Volume", values="volume", kind="bar",
    ))

    def marker(timestamp, price, side, text):
        if timestamp is None or price is None:
            return
        time = pd.to_datetime(timestamp, utc=True)
        if not frame.index[0] <= time <= frame.index[-1]:
            return
        if not np.isfinite(price):
            raise ValueError(f"{text}: marker price must be finite.")
        spec.add_marker(Marker(
            time=int(time.value // 1_000_000), price=float(price),
            side=side, label=text, panel_id="price",
        ))

    for order in run.orders:
        if order.target_symbol != symbol:
            continue
        side = str(order.order_side).lower()
        marker(order.created_at, order.price, side, "Order submitted")
        if order.filled is not None and order.filled > 0:
            marker(order.updated_at, order.price, side, "Recorded fill")
    for trade in run.trades:
        if trade.target_symbol != symbol:
            continue
        entry_side = "sell" if trade.is_short else "buy"
        exit_side = "buy" if trade.is_short else "sell"
        marker(trade.opened_at, trade.open_price, entry_side, "Entry")
        # Closing order prices are execution evidence; last_reported_price
        # may be an unrelated mark and is not an exit-price substitute.
        for order in trade.orders or ():
            if str(order.order_side).lower() == exit_side \
                    and order.filled is not None and order.filled > 0:
                marker(order.updated_at, order.price, exit_side, "Exit fill")
        for kind, rules, attribute in (
            ("Stop loss", trade.stop_losses, "stop_loss_price"),
            ("Take profit", trade.take_profits, "take_profit_price"),
        ):
            for rule in rules or ():
                if rule.triggered:
                    marker(
                        rule.triggered_at, getattr(rule, attribute),
                        exit_side, f"{kind} triggered (threshold)",
                    )
    return spec.validate()


price_chart = create_price_chart
