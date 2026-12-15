"""Standalone rolling risk chart helpers."""

import numpy as np
from finterion_charts import ChartSpec

from .._chart_data import require_runs
from ._common import ChartTheme, _daily_returns, _line_chart


def create_rolling_risk_chart(
    backtests, *, metric="sharpe", window=30, periods_per_year=365,
    risk_free_rate=0.0, theme: ChartTheme = "finterion-light",
) -> ChartSpec:
    """Daily rolling Sharpe, Sortino or annualized volatility.

    ``window`` is the number of daily observations (at least two), not bars.
    Full-window warmup, absent days and zero denominators remain gaps.
    Snapshot returns use the framework's cash-flow adjustment; equity-only
    runs use account-value returns. No rate or market data is downloaded.
    """
    if metric not in ("sharpe", "sortino", "volatility"):
        raise ValueError("metric must be sharpe, sortino or volatility.")
    if isinstance(window, bool) or not isinstance(window, int) or window < 2:
        raise ValueError("window must be an integer of at least two days.")
    if isinstance(periods_per_year, bool) or not np.isfinite(
        periods_per_year,
    ) or periods_per_year <= 0:
        raise ValueError("periods_per_year must be finite and positive.")
    if not np.isfinite(risk_free_rate):
        raise ValueError("risk_free_rate must be finite.")
    curves = {}
    for label, _, _, _, run in require_runs(backtests):
        returns = _daily_returns(run).resample("1D").asfreq()
        rolling = returns.rolling(window, min_periods=window)
        if metric == "volatility":
            result = rolling.std() * np.sqrt(periods_per_year)
        else:
            excess = returns - risk_free_rate / periods_per_year
            average = excess.rolling(window, min_periods=window).mean()
            if metric == "sharpe":
                denominator = rolling.std()
            else:
                denominator = excess.clip(upper=0).pow(2).rolling(
                    window, min_periods=window,
                ).mean().pow(.5)
            result = average / denominator.where(
                denominator > 0,
            ) * np.sqrt(periods_per_year)
        curves[label] = result.replace([np.inf, -np.inf], np.nan)
    return _line_chart(
        curves, f"Rolling {metric} ({window} daily observations)",
        theme=theme,
    )


rolling_risk_chart = create_rolling_risk_chart
