"""Standalone monte carlo chart helpers."""

import numpy as np
from finterion_charts import ChartSpec, Histogram

from .._chart_data import require_runs
from ._common import ChartTheme, _resolve_theme


def create_monte_carlo_chart(
    backtests, *, metric="sharpe_ratio", bins=30,
    theme: ChartTheme = "finterion-light",
) -> ChartSpec:
    """Stored permutation distributions; no synthetic simulations are run."""
    if isinstance(bins, bool) or not isinstance(bins, int) or bins < 1:
        raise ValueError("bins must be a positive integer.")
    spec = ChartSpec(theme=_resolve_theme(theme))
    count = 0
    for label, backtest, study, engine, run in require_runs(backtests):
        slot = backtest.get_study(study).engine_results.get(engine)
        for test in slot.monte_carlo_tests if slot is not None else ():
            if test.backtest_window != run.backtest_window:
                continue
            values = [
                getattr(metrics, metric, None)
                for metrics in test.permutated_metrics
            ]
            finite = [float(v) for v in values
                      if v is not None and np.isfinite(v)]
            if not finite:
                raise ValueError(f"{label}: no finite permutation {metric}.")
            real = getattr(test.real_metrics, metric, None)
            real_text = f"{real:.4g}" if real is not None \
                and np.isfinite(real) else "Unavailable"
            spec.add_panel(Histogram(
                id=f"monte_carlo_{count}", weight=1, values=finite, bins=bins,
                title=(
                    f"{label}: {metric}; observed {real_text}; "
                    f"{len(finite)} of {len(values)} permutations"
                ),
            ))
            count += 1
    if not count:
        raise ValueError("Stored Monte Carlo results are unavailable.")
    return spec.validate()


monte_carlo_chart = create_monte_carlo_chart
