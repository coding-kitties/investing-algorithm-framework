"""Standalone portfolio chart helpers."""

import numpy as np
from finterion_charts import ChartSpec, HBar

from .._chart_data import history_series, individual_run
from ._common import ChartTheme, _line_chart, _resolve_theme


def create_portfolio_chart(
    backtests, *, view="cash", theme: ChartTheme = "finterion-light",
) -> ChartSpec:
    """Cash/value, cost allocation, cost exposure or realized contribution.

    Position snapshots store cost, not per-symbol market value. Allocation
    and exposure therefore explicitly use recorded cost. Contribution uses
    closed-trade net gain, never an invented attribution of portfolio returns.
    Missing cash stays a gap; net noncash value includes pending value.
    """
    if view not in ("cash", "allocation", "exposure", "contribution"):
        raise ValueError(
            "view must be cash, allocation, exposure or contribution."
        )
    label, _, _, _, run = individual_run(backtests)
    if view == "contribution":
        gains = {}
        for trade in run.trades:
            if trade.closed_at is None or trade.net_gain is None:
                continue
            if not np.isfinite(trade.net_gain):
                raise ValueError("Realized net gain must be finite.")
            gains[trade.target_symbol] = gains.get(
                trade.target_symbol, 0,
            ) + trade.net_gain
        if not gains:
            raise ValueError("Closed-trade contribution is unavailable.")
        return ChartSpec(theme=_resolve_theme(theme)).add_panel(HBar(
            id="contribution", weight=1,
            title=f"{label}: realized net gain (quote currency)",
            categories=list(gains), values=list(gains.values()),
        )).validate()
    snapshots = sorted(run.portfolio_snapshots, key=lambda s: s.created_at)
    if not snapshots:
        raise ValueError("Portfolio snapshot history is unavailable.")
    if view == "allocation":
        symbols = sorted({
            position.symbol for snap in snapshots
            for position in snap.position_snapshots
        })
        if not symbols:
            raise ValueError("Position cost allocation is unavailable.")
        curves = {
            symbol: history_series([
                (sum(p.gross_cost for p in snap.position_snapshots
                     if p.symbol == symbol), snap.created_at)
                for snap in snapshots
            ], symbol, finite=True) for symbol in symbols
        }
        title = "Position allocation (gross cost, quote currency)"
    else:
        attributes = (
            ("Cash", lambda s: s.unallocated),
            ("Noncash value", lambda s: (
                s.total_value - s.unallocated
                if s.unallocated is not None else None
            )),
        ) if view == "cash" else (
            ("Long cost", lambda s: s.long_exposure),
            ("Short cost", lambda s: s.short_exposure),
            ("Net cost", lambda s: s.net_exposure),
        )
        curves = {
            name: history_series(
                [(getter(snap), snap.created_at) for snap in snapshots], name,
            ) for name, getter in attributes
        }
        title = "Cash vs noncash value" if view == "cash" \
            else "Exposure (cost)"
    return _line_chart(curves, f"{label}: {title}", theme=theme)


portfolio_chart = create_portfolio_chart
