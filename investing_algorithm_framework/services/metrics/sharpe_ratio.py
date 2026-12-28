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

The mean and the standard deviation both come from the daily time-weighted
return series. CAGR is not used, so a full run and a rolling window over the
same days give the same ratio.

"""

import math
from datetime import datetime
from typing import List, Tuple

import numpy as np
import pandas as pd

from investing_algorithm_framework.domain import PortfolioSnapshot
from ._returns_helper import daily_twr_returns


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
    # Mean and deviation come from one series, the same as the rolling
    # Sharpe. A CAGR-based mean does not match the deviation.
    returns = daily_twr_returns(snapshots)

    if len(returns) < 2:
        return float('nan')

    mean_daily_return = returns.mean()
    std_daily_return = returns.std()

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
    data = [(s.created_at, s.total_value) for s in snapshots]
    df = pd.DataFrame(data, columns=["created_at", "total_value"])
    df['created_at'] = pd.to_datetime(df['created_at'])
    df = df.sort_values('created_at').drop_duplicates('created_at')\
        .set_index('created_at')

    # TWR-adjusted daily returns so external deposits/withdrawals do not
    # contaminate the rolling Sharpe.
    returns_s = daily_twr_returns(snapshots)

    # Rolling Annualised Sharpe
    rolling = returns_s.rolling(window=365, min_periods=30)
    rolling_sharpe_s = np.sqrt(365) * (
        (rolling.mean() - risk_free_rate / 365)
        / rolling.std().replace(0, np.nan)
    )

    # Ensure chronological order
    snapshots = sorted(snapshots, key=lambda s: s.created_at)

    # Keep the last snapshot for each day to match the daily return.
    snapshot_by_day = {
        pd.Timestamp(s.created_at).floor("D"): s for s in snapshots
    }

    result = []
    for date, sharpe in rolling_sharpe_s.items():

        if pd.isna(sharpe):
            result.append((sharpe, date))
            continue

        snapshot = snapshot_by_day.get(date)

        if snapshot:
            result.append((sharpe, snapshot.created_at))

    return result
