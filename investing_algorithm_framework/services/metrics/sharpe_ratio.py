"""
The Sharpe Ratio is a widely used risk-adjusted performance metric. It
measures the excess return per unit of risk (volatility), where risk is
represented by the standard deviation of returns.

| Sharpe Ratio   | Interpretation                              |
| -------------- | ------------------------------------------- |
| **< 0**        | Bad: Underperforms risk-free asset          |
| **0.0 – 1.0**  | Suboptimal: Returns do not justify risk     |
| **1.0 – 1.99** | Acceptable: Reasonable risk-adjusted return |
| **2.0 – 2.99** | Good: Strong risk-adjusted performance      |
| **3.0+**       | Excellent: Exceptional risk-adjusted return |

Sharpe Ratio is highly sensitive to the volatility estimate: Inconsistent sampling frequency, short backtests, or low trade frequency can distort it.

Different strategies have different risk profiles:

High-frequency strategies may have high Sharpe Ratios (>3).

Trend-following strategies might have lower Sharpe (1–2) but strong CAGR and Calmar.

Use risk-free rate (~4–5% annual currently) if your backtest spans long periods.

### 📌 Practical Notes about the implementation:

- Use **daily returns** for consistent Sharpe Ratio calculation and **annualize** the result using this formula:


Sharpe Ratio Formula:
    Sharpe Ratio = (Mean Daily Return × Periods Per Year - Risk-Free Rate) /
                   (Standard Deviation of Daily Returns × sqrt(Periods Per Year))

- You can also calculate a **rolling Sharpe Ratio** (e.g., over a 90-day window) to detect changes in performance stability over time.

Mean daily return is either based on the real returns from the backtest or the CAGR, depending on the data duration.

When do we use actual returns vs CAGR?

| Data Duration | Use This Approach                                               | Reason                                                            |
| ------------- | --------------------------------------------------------------- | ----------------------------------------------------------------- |
| **< 1 year**  | Use **CAGR** directly and avoid Sharpe Ratio                    | Not enough data to estimate volatility robustly                   |
| **1–2 years** | Use **CAGR + conservative vol estimate** OR Sharpe with caution | Sharpe may be unstable, consider adding error bars or disclaimers |
| **> 2 years** | Use **Sharpe Ratio** based on periodic returns                  | Adequate data to reliably estimate risk-adjusted return           |

"""

import math
from datetime import datetime
from typing import List, Tuple

import numpy as np
import pandas as pd

from investing_algorithm_framework.domain import PortfolioSnapshot
from .mean_daily_return import get_mean_daily_return
from .standard_deviation import get_daily_returns_std


def get_sharpe_ratio(
    snapshots: List[PortfolioSnapshot], risk_free_rate: float,
) -> float:
    """
    Calculate the Sharpe Ratio from a backtest report using daily or
    weekly returns.

    The Sharpe Ratio is calculated as:
        (Annualized Return - Risk-Free Rate) / Annualized Std Dev of Returns

    Args:
        snapshots (List[PortfolioSnapshot]): List of portfolio snapshots
        risk_free_rate (float, optional): Annual risk-free rate as a
            decimal (e.g., 0.047 for 4.7%).

    Returns:
        float: The Sharpe Ratio.
    """
    snapshots = sorted(snapshots, key=lambda s: s.created_at)
    mean_daily_return = get_mean_daily_return(snapshots)
    std_daily_return = get_daily_returns_std(snapshots)

    if std_daily_return == 0:
        return float('nan')  # Avoid division by zero

    # Formula: Sharpe Ratio = (Mean Daily Return × Periods Per Year - Risk-Free Rate) /
    # (Standard Deviation of Daily Returns × sqrt(Periods Per Year))
    return (mean_daily_return * 365 - risk_free_rate) / \
              (std_daily_return * math.sqrt(365))


def get_rolling_sharpe_ratio(
    snapshots: List[PortfolioSnapshot], risk_free_rate: float
) -> List[Tuple[float, datetime]]:
    """
    Calculate the rolling Sharpe Ratio over a 365-day window.

    Args:
        snapshots (List[PortfolioSnapshot]): Time-sorted list of snapshots.
        risk_free_rate (float): Annualized risk-free rate (e.g., 0.03 for 3%).

    Returns:
        List[Tuple[float, datetime]]: List of (sharpe_ratio, snapshot_date).
        Computed ratios use the time of the day's last snapshot.
    """
    return rolling_risk_histories(
        snapshots, risk_free_rate, {"rolling_sharpe_ratio"},
    )["rolling_sharpe_ratio"]


def rolling_risk_histories(
    snapshots: List[PortfolioSnapshot], risk_free_rate: float,
    fields: set[str],
) -> dict[str, List[Tuple[float, datetime]]]:
    """Compute requested rolling metrics on one daily, cash-adjusted axis."""
    from ._returns_helper import daily_twr_returns

    returns = daily_twr_returns(snapshots)
    window = dict(window=365, min_periods=30)
    rolling = returns.rolling(**window)
    annualizer = np.sqrt(365)
    series = {}
    std = rolling.std()
    if "rolling_volatility" in fields:
        series["rolling_volatility"] = std * annualizer
    if fields & {"rolling_sharpe_ratio", "rolling_sortino_ratio"}:
        daily_rate = risk_free_rate / 365
        excess_mean = rolling.mean() - daily_rate
        if "rolling_sharpe_ratio" in fields:
            series["rolling_sharpe_ratio"] = annualizer * (
                excess_mean / std.replace(0, np.nan)
            )
        if "rolling_sortino_ratio" in fields:
            shortfalls = (returns - daily_rate).clip(upper=0)
            downside = shortfalls.pow(2).rolling(**window).mean().pow(.5)
            series["rolling_sortino_ratio"] = annualizer * (
                excess_mean / downside.replace(0, np.nan)
            )

    # Keep the last snapshot for each day to match the daily return.
    snapshot_by_day = {
        pd.Timestamp(s.created_at).floor("D"): s.created_at
        for s in sorted(snapshots, key=lambda s: s.created_at)
    }
    return {
        name: [
            (value, snapshot_by_day[day])
            for day, value in values.items() if day in snapshot_by_day
        ]
        for name, values in series.items()
    }
