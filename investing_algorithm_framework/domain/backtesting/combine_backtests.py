import logging
import math
import statistics
from decimal import Decimal
from numbers import Real
from typing import List, Optional

import numpy as np

from .consistency import (
    get_cv_consistency, get_normalized_stability,
    get_consistency_score, get_stability_score,
)
from .backtest_metrics import BacktestMetrics
from .backtest_summary_metrics import (
    AGGREGATION_SEMANTICS_VERSION,
    BacktestSummaryMetrics,
)

logger = logging.getLogger("investing_algorithm_framework")


def safe_weighted_mean(values, weights):
    """
    Calculate the weighted mean of a list of values,
    ignoring missing, non-numeric or non-finite values and weights,
    and weights <= 0.

    Args:
        values (List[float | None]): List of values to average.
        weights (List[float | None]): Corresponding weights for the values.

    Returns:
        float | None: The weighted mean, or None if no valid values.
    """
    value, _, _ = _weighted_mean(range(len(values)), values, weights, None)
    return value


# Reasons recorded in ``BacktestSummaryMetrics.statistic_coverage``.
MISSING_VALUE = "missing_value"
INVALID_VALUE = "invalid_value"
NONFINITE_VALUE = "nonfinite_value"
INVALID_DURATION = "invalid_duration"
INVALID_TRADE_COUNT = "invalid_trade_count"
INVALID_CAPITAL = "invalid_capital"


def _number(value):
    """Validate one per-window input.

    Returns ``(value, None)`` for a finite int, float, Decimal or NumPy
    real scalar, otherwise ``(None, reason)``. NumPy scalars that are not
    already ``int`` or ``float`` become Python numbers; other values are
    returned unchanged. Booleans are not numbers here.
    """
    if value is None:
        return None, MISSING_VALUE
    if isinstance(value, (bool, np.bool_)):
        return None, INVALID_VALUE
    if isinstance(value, np.integer):
        value = int(value)
    elif isinstance(value, np.floating) and not isinstance(value, float):
        value = float(value)
    if not isinstance(value, (Real, Decimal)):
        return None, INVALID_VALUE
    try:
        finite = (
            value.is_finite() if isinstance(value, Decimal)
            else math.isfinite(value)
        )
    except (ArithmeticError, ValueError):
        return None, INVALID_VALUE
    return (value, None) if finite else (None, NONFINITE_VALUE)


def _is_positive_infinity(value):
    try:
        return bool(value == math.inf)
    except ArithmeticError:
        # e.g. Decimal("sNaN") cannot be compared.
        return False


def _count(value):
    """Validate a trade count: a finite, nonnegative number."""
    value, reason = _number(value)
    if reason is not None or value < 0:
        return None, INVALID_TRADE_COUNT
    return value, None


def _weighted_mean(window_ids, values, weights, weight_reason):
    """Weighted mean plus ``{window_id: reason}`` exclusions and the
    number of windows that contributed.

    ``weight_reason`` selects the weight rule. ``INVALID_DURATION``:
    the weight must be a finite, positive duration. ``INVALID_TRADE_COUNT``:
    the weight must be a valid trade count, and a zero count means the
    window has no observations, so it is neither used nor missing.
    ``None``: legacy ``safe_weighted_mean`` rule, invalid pairs and
    weights <= 0 are skipped silently.
    """
    excluded = {}
    pairs = []
    for window_id, value, weight in zip(window_ids, values, weights):
        if weight_reason == INVALID_TRADE_COUNT:
            weight, reason = _count(weight)
            if reason is None and weight == 0:
                continue
        else:
            weight, reason = _number(weight)
            if reason is not None or weight <= 0:
                reason = weight_reason or INVALID_DURATION
        value, value_reason = _number(value)
        reason = reason or value_reason
        if reason is not None:
            if weight_reason is not None:
                excluded[window_id] = reason
            continue
        pairs.append((value, weight))
    if not pairs:
        return None, excluded, 0
    # Same arithmetic as before the validity policy (bit-identical).
    total_weight = sum(weight for _, weight in pairs)
    return (
        sum(value * weight for value, weight in pairs) / total_weight,
        excluded,
        len(pairs),
    )


def _valid_values(window_ids, values, check=_number):
    """Values that pass ``check`` plus ``{window_id: reason}`` exclusions."""
    kept = []
    excluded = {}
    for window_id, value in zip(window_ids, values):
        value, reason = check(value)
        if reason is None:
            kept.append(value)
        else:
            excluded[window_id] = reason
    return kept, excluded


def _trade_population_count(metrics, name):
    """Read a trade count, including legacy saved [count, percentage] pairs."""
    count = getattr(metrics, name, None)
    if isinstance(count, (list, tuple)) and len(count) == 2:
        count = count[0]
    return count


def _compound_percentage_returns(percentages):
    """
    Compound percentage returns across multiple periods.

    For example, if period 1 has 10% return and period 2 has 5% return,
    the compounded return is: (1 + 0.10) * (1 + 0.05) - 1 = 0.155 = 15.5%
    NOT simply 0.10 + 0.05 = 0.15.

    The framework consistently represents percentages as **decimals**
    (e.g. ``0.10`` for 10%), so this helper expects decimal inputs and
    returns a decimal. See issue #511 (B5) — earlier versions assumed
    whole-number percentages, which silently produced results off by a
    factor of ~100 once multi-window aggregation was exercised.

    Args:
        percentages (List[float | None]): List of period returns expressed
            as decimals (e.g. ``0.10`` for 10%).

    Returns:
        float | None: The compounded return as a decimal, or ``None`` if
            no valid percentages.
    """
    valid_percentages = [p for p in percentages if p is not None]
    if not valid_percentages:
        return None

    compounded = 1.0
    for pct in valid_percentages:
        compounded *= (1 + pct)

    return compounded - 1


def combine_backtests(backtests):
    """
    Combine multiple backtests into a single backtest by aggregating
    their results.

    Runs and per-engine summaries are combined per engine
    (vector with vector, event with event), matching the v9.0
    dual-engine model (see the v9.0 dual-engine architecture
    documentation).

    Args:
        backtests (List[Backtest]): List of Backtest instances to combine.

    Returns:
        Backtest: A new Backtest instance representing the combined results.
    """
    from .backtest import Backtest, ENGINE_VECTOR, ENGINE_EVENT

    algorithm_id = None
    # v5: lineage pointer; must agree across every input bundle.
    # ``None`` ride-alongs from un-stamped inputs are tolerated; an
    # explicit mismatch is an error (you can't combine a primary
    # bundle with a sibling bundle pointing to a different anchor).
    anchor_algorithm_id: Optional[str] = None
    anchor_seen = False
    vector_runs = []
    event_runs = []

    # Determine the active study name *before* collecting runs so we can
    # scope get_runs() to the correct study slot. This is essential when
    # a bundle contains multiple studies (e.g. in-sample + OOS) and we
    # are merging windows within one specific study: without the scope,
    # get_runs() raises OperationalException("Backtest has N studies —
    # pass study= to disambiguate").
    _combine_study_name: Optional[str] = None
    for _bt in backtests:
        _ds = _bt.get_study() if hasattr(_bt, "get_study") else None
        _sn = _ds.name if _ds else None
        if _sn is not None:
            _combine_study_name = _sn
            break

    for backtest in backtests:
        if algorithm_id is None:
            algorithm_id = backtest.algorithm_id
        elif algorithm_id != backtest.algorithm_id:
            raise ValueError(
                "All backtests must belong to the same algorithm id"
                "to be combined."
            )

        bt_anchor = getattr(backtest, "anchor_algorithm_id", None)
        if bt_anchor is not None:
            if not anchor_seen:
                anchor_algorithm_id = bt_anchor
                anchor_seen = True
            elif anchor_algorithm_id != bt_anchor:
                raise ValueError(
                    "All backtests must share the same "
                    "anchor_algorithm_id to be combined "
                    f"(got {anchor_algorithm_id!r} and {bt_anchor!r})."
                )

        vector_runs += list(backtest.get_runs(
            ENGINE_VECTOR, study=_combine_study_name
        ))
        event_runs += list(backtest.get_runs(
            ENGINE_EVENT, study=_combine_study_name
        ))

    def _summary(runs):
        per_run_metrics = [r.backtest_metrics for r in runs]
        if all(metrics is None for metrics in per_run_metrics):
            return None
        return generate_backtest_summary_metrics(per_run_metrics)

    vector_summary = _summary(vector_runs)
    event_summary = _summary(event_runs)

    metadata = None
    risk_free_rate = None

    # Check if there are duplicate backtest runs (per engine).
    for engine_runs, engine_label in (
        (vector_runs, ENGINE_VECTOR), (event_runs, ENGINE_EVENT),
    ):
        seen = set()
        for run in engine_runs:
            key = (run.backtest_start_date, run.backtest_end_date)
            if key in seen:
                logger.warning(
                    f"Duplicate {engine_label} backtest run detected for "
                    f"date range: {key} when combining backtests."
                )
            seen.add(key)

    # Merge all metadata dictionaries
    metadata = {}
    for backtest in backtests:
        if backtest.metadata:
            metadata.update(backtest.metadata)

    # Merge all parameters dictionaries
    parameters = {}
    for backtest in backtests:
        if backtest.parameters:
            parameters.update(backtest.parameters)

    # Get the first risk-free rate
    for backtest in backtests:
        if backtest.risk_free_rate is not None:
            risk_free_rate = backtest.risk_free_rate
            break

    # Phase 3b/3c: preserve the study identity across the combine.
    # When all inputs share the same ``study_name`` (the typical
    # multi-window case), the combined backtest stays in that study
    # slot — otherwise the post-combine save would silently demote it
    # back to the unnamed ``default`` study and merge-on-save would
    # then split runs across two studies on disk.
    study_name = None
    study_description = None
    for backtest in backtests:
        _ds = backtest.get_study() if hasattr(backtest, 'get_study') else None
        sn = _ds.name if _ds else None
        if sn is not None:
            study_name = sn
            break
    for backtest in backtests:
        _ds = backtest.get_study() if hasattr(backtest, 'get_study') else None
        sd = _ds.description if _ds else None
        if sd is not None:
            study_description = sd
            break

    # Preserve any additional study slots present on the inputs.
    # Rule 1 of the v5 merge contract (disjoint studies preserved
    # verbatim, same-name engine slots merged) is applied here
    # in-memory so the combined backtest can be saved through any of
    # the existing writers without losing studies.
    additional_studies: dict = {}
    for backtest in backtests:
        for name, study in (
            getattr(backtest, "studies", None) or {}
        ).items():
            if name == (study_name or "default"):
                # Same name as the legacy slot — its data already
                # lives on the combined ``vector_runs`` / ``event_runs``.
                continue
            if name in additional_studies:
                # Same-name conflict across inputs: keep the first
                # one we saw (callers can post-process if they need
                # different semantics).
                continue
            additional_studies[name] = study

    universes = []
    seen_universe_keys: set = set()
    for backtest in backtests:
        for u in (getattr(backtest, "universes", None) or []):
            key = getattr(u, "key", None)
            if key in seen_universe_keys:
                continue
            seen_universe_keys.add(key)
            universes.append(u)

    bt = Backtest(
        algorithm_id=algorithm_id,
        anchor_algorithm_id=anchor_algorithm_id,
        vector_runs=vector_runs,
        vector_summary=vector_summary,
        event_runs=event_runs,
        event_summary=event_summary,
        metadata=metadata,
        risk_free_rate=risk_free_rate,
        parameters=parameters,
        study_name=study_name,
        study_description=study_description,
        universes=universes,
    )
    for name, study in additional_studies.items():
        bt._studies[name] = study
    return bt


def combine_multi_universe_backtest(
    backtests_by_universe,
    universes=None,
    study_name=None,
    study_description=None,
):
    """Merge several per-universe Backtest bundles into one v4
    multi-universe envelope.

    Each input bundle is assumed to be the result of running the same
    strategy configuration (same algorithm_id / parameters) against
    one universe. This helper:

    * Stamps run.metadata['universe_key'] on every run of every input
      bundle with the corresponding universe key (overwriting any
      existing tag).
    * Concatenates runs into a single Backtest via combine_backtests.
    * Populates the universes catalogue on the result.
    * Rebuilds per-engine *_summaries_by_universe so each universe
      has its own roll-up alongside the pooled cross-universe summary.

    Args:
        backtests_by_universe: Mapping of universe_key to the Backtest
            produced for that universe.
        universes: Optional explicit list of Universe records to attach
            to the output. Keys must match backtests_by_universe. When
            omitted, a minimal set of Universe records is synthesized
            from each input bundle's Study.universe, falling back to
            the first run's data_sources[0]['market'] for market.
        study_name: Optional study label to stamp on the result.
        study_description: Optional study description.

    Returns:
        Backtest: A single Backtest whose runs are tagged by universe,
        with both pooled and per-universe summaries populated and ready
        for save_bundle.

    Raises:
        ValueError: If backtests_by_universe is empty or the inputs
            disagree on algorithm_id (via combine_backtests).
    """
    from .universe import Universe

    if not backtests_by_universe:
        raise ValueError(
            "combine_multi_universe_backtest requires at least one "
            "(universe_key, Backtest) entry."
        )

    # Tag every run with its universe key (overwrite to keep semantics
    # explicit: this is the canonical multi-universe merge path).
    ordered_keys = list(backtests_by_universe.keys())
    for key in ordered_keys:
        bt = backtests_by_universe[key]
        bt.tag_runs_universe(key, overwrite=True)

    merged = combine_backtests(
        [backtests_by_universe[k] for k in ordered_keys]
    )

    # Populate the universes catalogue. If the caller did not pass one,
    # synthesize a minimal record per key from the bundle's own Study
    # (symbols/trading_symbol live on Study.universe, not on runs) so
    # the catalogue is never silently empty.
    if universes is not None:
        merged.universes = [u for u in universes]
    else:
        synth: list = []
        for key in ordered_keys:
            bt = backtests_by_universe[key]
            study = bt.get_study()
            source_universe = study.universe if study is not None else None

            market = source_universe.market if source_universe else None
            if market is None:
                sample_run = None
                for engine in ("vector", "event"):
                    runs = bt.get_runs(engine)
                    if runs:
                        sample_run = runs[0]
                        break
                ds_list = getattr(sample_run, "data_sources", None) or []
                if ds_list and isinstance(ds_list[0], dict):
                    market = ds_list[0].get("market")

            synth.append(
                Universe(
                    key=key,
                    symbols=list(
                        source_universe.symbols if source_universe else []
                    ),
                    trading_symbol=(
                        source_universe.trading_symbol
                        if source_universe else None
                    ),
                    market=market,
                )
            )
        merged.universes = synth

    merged.regenerate_summaries_by_universe()

    if study_name is not None:
        _ds = merged.get_study()
        if _ds and _ds.name != study_name:
            merged.rename_study(_ds.name, study_name)
    if study_description is not None:
        _ds = merged.get_study()
        if _ds:
            _ds.description = study_description

    return merged


def generate_backtest_summary_metrics(
    backtest_metrics: List[BacktestMetrics],
    *,
    expected_window_count: Optional[int] = None,
) -> BacktestSummaryMetrics:
    """
    Combine multiple BacktestMetrics into a single BacktestSummaryMetrics
    by aggregating their results.

    The aggregation logic follows these principles:
    - Absolute values (gains, losses, growth): summed across periods
    - Window return: paired PnL divided by paired initial capital
    - Window ratios: descriptive weighted averages, not portfolio metrics
    - Trade-based metrics (win rate, avg trade return): weighted by trade count
    - Max drawdown: largest nonnegative magnitude across all periods
    - Counts (number of trades): summed

    Finite-input and denominator policy:
    - A window contributes to a statistic only when its input is a
      finite int, float, Decimal or NumPy real scalar. ``None``,
      booleans, other types, NaN and +/-inf inputs are left out (the
      profit factor's stored +inf is handled below). A statistic with
      no contributing window is ``None``. When every input is valid the
      arithmetic is unchanged.
    - Duration-weighted means need a finite, positive
      ``total_number_of_days``. Trade counts must be finite and not
      negative wherever they are read. A window with zero trades has no
      observations for a trade statistic: it is neither counted as
      contributing nor reported as missing. Other values are not range
      checked (e.g. a negative ``max_drawdown_duration``).
    - Capital-weighted return, loss percentage and growth percentage
      need every window to supply its own numerator and positive
      capital; otherwise they are unavailable.
    - Profit factor uses the windows that report both gross profit and
      gross loss. When their total loss is zero it falls back to the
      mean of the stored window factors, as before. A stored +inf (no
      losses) gives +inf when every window has +inf or every window
      reports profit without loss, and unavailable when only some do.
    - Very large finite inputs can still overflow; that is not handled.
    - Each statistic that left out a window because of a missing or
      invalid input gets a ``statistic_coverage`` entry keyed by its
      summary field name: ``valid_window_count`` (windows that
      contributed), ``missing_window_ids`` and ``reason``. Composite
      scores combine components with different window sets, so their
      entries have no ``valid_window_count``. Ids are positions in
      ``backtest_metrics``, i.e. in the run list the summary was
      generated from; a bundle opened with a date filter, or a
      standalone index row, does not carry that list. An empty mapping
      means no window was left out. ``complete`` still only describes
      whether all expected windows were evaluated.

    Args:
        backtest_metrics (List[BacktestMetrics]): List of BacktestMetrics
            instances to combine.

    Returns:
        BacktestSummaryMetrics: A new BacktestSummaryMetrics instance
            representing the combined results.
    """
    if (
        expected_window_count is not None
        and (
            isinstance(expected_window_count, bool)
            or not isinstance(expected_window_count, int)
            or expected_window_count < 0
        )
    ):
        raise ValueError(
            "expected_window_count must be a nonnegative integer or None."
        )

    if not backtest_metrics:
        return BacktestSummaryMetrics(
            aggregation_semantics_version=AGGREGATION_SEMANTICS_VERSION,
            aggregation_mode="independent_windows",
            return_definition="net_pnl_over_initial_capital",
            drawdown_definition="worst_window_positive_magnitude",
            window_count_expected=expected_window_count,
            window_count_evaluated=0,
            window_count_missing=expected_window_count,
            complete=expected_window_count == 0
            if expected_window_count is not None else None,
            number_of_windows=0,
            number_of_profitable_windows=0,
            number_of_windows_with_trades=0,
            statistic_coverage={},
        )

    # Filter out None metrics. Window ids are positions in the caller's
    # list, so coverage diagnostics can name the window.
    window_ids = [
        position for position, b in enumerate(backtest_metrics)
        if b is not None
    ]
    valid_metrics = [backtest_metrics[position] for position in window_ids]
    if not valid_metrics:
        return generate_backtest_summary_metrics(
            [], expected_window_count=expected_window_count
        )

    statistic_coverage = {}

    def record(names, excluded, valid_window_count=None):
        if not excluded:
            return
        entry = {"reason": "; ".join(sorted(set(excluded.values())))}
        if valid_window_count is not None:
            entry["valid_window_count"] = valid_window_count
        for name in names:
            statistic_coverage[name] = {
                **entry, "missing_window_ids": sorted(excluded)
            }

    def per_window(name):
        return [getattr(b, name, None) for b in valid_metrics]

    durations = per_window("total_number_of_days")
    closed_trades = per_window("number_of_trades_closed")

    def duration_weighted(name, names):
        value, excluded, used = _weighted_mean(
            window_ids, per_window(name), durations, INVALID_DURATION
        )
        record(names, excluded, used)
        return value

    def trade_weighted(name, names, weights=None):
        value, excluded, used = _weighted_mean(
            window_ids, per_window(name),
            closed_trades if weights is None else weights,
            INVALID_TRADE_COUNT,
        )
        record(names, excluded, used)
        return value

    def valid(name, check=_number):
        kept, excluded = _valid_values(window_ids, per_window(name), check)
        record([name], excluded, len(kept))
        return kept, excluded

    def total(name, check=_number):
        kept, excluded = valid(name, check)
        return (sum(kept) if kept else None), excluded

    # === ABSOLUTE VALUES (summed) ===
    # Totals sum the windows with a finite value. When no window has
    # one, the total is unavailable rather than a fabricated zero.
    total_net_gain, net_gain_excluded = total("total_net_gain")
    # B1/B2 fix (issue #511): per-run ``total_loss`` is now the gross
    # loss magnitude, so the aggregate is simply the sum of per-run
    # ``total_loss`` (equivalent to ``sum(gross_loss)``). Both per-run
    # and aggregate use the same unit (positive currency).
    total_loss, total_loss_excluded = total("total_loss")
    total_growth, total_growth_excluded = total("total_growth")

    # === INDEPENDENT-WINDOW RETURNS ===
    # ``total_net_gain_percentage`` aggregates per-run returns into a
    # single bundle-level figure. We *cannot* compound the per-run
    # values via ``(1 + r1) * (1 + r2) * ...``: rolling backtest
    # windows commonly overlap (train_days > step_days), so chained
    # compounding double-counts the same calendar periods and inflates
    # the result by orders of magnitude (issue #511 follow-up).
    #
    # Instead we use the same definition as the per-run metric — net
    # PnL divided by capital deployed — but applied to the bundle:
    # ``sum(total_net_gain) / sum(initial_unallocated)``. This is
    # invariant to window overlap, agrees with the per-run formula,
    # Every numerator must have its own valid denominator. Do not silently
    # mix all PnL with only the subset of windows that reports capital, and
    # do not change the definition to a duration-weighted return on failure.
    # The same all-windows rule applies to the loss and growth
    # percentages, each with its own numerator.
    capitals = []
    capital_excluded = {}
    for window_id, capital in zip(
        window_ids, per_window("initial_unallocated")
    ):
        capital, reason = _number(capital)
        if reason is None and capital > 0:
            capitals.append(capital)
        else:
            capital_excluded[window_id] = INVALID_CAPITAL
    total_initial_capital = sum(capitals)

    def all_window_ratio(numerator, numerator_excluded, names):
        excluded = {**capital_excluded, **numerator_excluded}
        record(names, excluded, len(window_ids) - len(excluded))
        if excluded:
            return None
        return numerator / total_initial_capital

    total_net_gain_percentage = all_window_ratio(
        total_net_gain, net_gain_excluded,
        ["total_net_gain_percentage", "capital_weighted_window_return"],
    )
    if total_net_gain_percentage is None:
        capital_weighted_return_unavailable_reason = (
            "One or more windows lack finite net P&L paired with positive "
            "finite initial capital."
        )
    else:
        capital_weighted_return_unavailable_reason = None

    window_returns, window_return_excluded = _valid_values(
        window_ids, per_window("total_net_gain_percentage")
    )
    record(
        [
            "median_window_return",
            "worst_window_return",
            "best_window_return",
            "number_of_profitable_windows",
        ],
        window_return_excluded,
        len(window_returns),
    )
    median_window_return = (
        statistics.median(window_returns) if window_returns else None
    )
    worst_window_return = min(window_returns) if window_returns else None
    best_window_return = max(window_returns) if window_returns else None

    valid_window_durations = []
    duration_excluded = {}
    for window_id, duration in zip(window_ids, durations):
        duration, reason = _number(duration)
        if reason is None and duration > 0:
            valid_window_durations.append(duration)
        else:
            duration_excluded[window_id] = INVALID_DURATION
    record(
        ["mean_window_duration_days"],
        duration_excluded,
        len(valid_window_durations),
    )
    mean_window_duration_days = (
        statistics.mean(valid_window_durations)
        if valid_window_durations else None
    )
    # ``total_loss`` is a non-multiplicative magnitude (it does not
    # compound across windows). Express the aggregate as the sum of
    # gross losses divided by the sum of initial capital across
    # windows, which keeps the unit (decimal fraction) consistent
    # with the per-run definition. See issue #511 (B2).
    total_loss_percentage = all_window_ratio(
        total_loss, total_loss_excluded, ["total_loss_percentage"]
    )
    # ``total_growth_percentage`` follows the same overlap-safe
    # definition as ``total_net_gain_percentage`` below: divide
    # aggregate growth by aggregate capital deployed instead of
    # compounding per-run percentages (which double-counts overlapping
    # rolling windows).
    total_growth_percentage = all_window_ratio(
        total_growth, total_growth_excluded, ["total_growth_percentage"]
    )

    # === AVERAGES (weighted by time) ===
    average_total_net_gain = duration_weighted(
        "total_net_gain", ["average_net_gain"]
    )
    average_total_net_gain_percentage = duration_weighted(
        "total_net_gain_percentage", ["average_net_gain_percentage"]
    )
    average_total_loss = duration_weighted("gross_loss", ["average_loss"])
    average_total_loss_percentage = duration_weighted(
        "total_loss_percentage", ["average_loss_percentage"]
    )
    average_growth = duration_weighted("total_growth", ["average_growth"])
    average_growth_percentage = duration_weighted(
        "total_growth_percentage", ["average_growth_percentage"]
    )

    # === RISK-ADJUSTED RATIOS (weighted by time) ===
    # These are finite descriptive means: NaN and +/-inf window ratios
    # are left out and recorded, including a per-run Sortino or Calmar
    # of +inf, which would otherwise make the mean infinite.
    cagr = duration_weighted(
        "cagr", ["cagr", "duration_weighted_mean_window_cagr"]
    )
    sharpe_ratio = duration_weighted(
        "sharpe_ratio",
        ["sharpe_ratio", "duration_weighted_mean_window_sharpe_ratio"],
    )
    sortino_ratio = duration_weighted(
        "sortino_ratio",
        ["sortino_ratio", "duration_weighted_mean_window_sortino_ratio"],
    )
    calmar_ratio = duration_weighted(
        "calmar_ratio",
        ["calmar_ratio", "duration_weighted_mean_window_calmar_ratio"],
    )
    annual_volatility = duration_weighted(
        "annual_volatility",
        [
            "annual_volatility",
            "duration_weighted_mean_window_annual_volatility",
        ],
    )

    # === PROFIT FACTOR (recalculated from totals, not averaged) ===
    # profit_factor = total_gross_profit / total_gross_loss, over the
    # windows that report both gross totals.
    gross_pairs = []
    gross_excluded = {}
    for window_id, b in zip(window_ids, valid_metrics):
        gross_profit, reason = _number(getattr(b, "gross_profit", None))
        gross_loss, loss_reason = _number(getattr(b, "gross_loss", None))
        if reason or loss_reason:
            gross_excluded[window_id] = reason or loss_reason
        else:
            gross_pairs.append((gross_profit, gross_loss))
    total_gross_profit = sum(profit for profit, _ in gross_pairs)
    total_gross_loss_abs = abs(sum(loss for _, loss in gross_pairs))
    if total_gross_loss_abs > 0:
        profit_factor = total_gross_profit / total_gross_loss_abs
        record(["profit_factor"], gross_excluded, len(gross_pairs))
    else:
        # Fallback to the duration-weighted mean of the stored window
        # factors. A stored +inf means that window had no losses: the
        # aggregate is +inf when every window has +inf, or when every
        # window reports gross totals with profit and no loss; it is
        # unknown when only some windows have +inf.
        no_loss_windows = [
            window_id for window_id, value in
            zip(window_ids, per_window("profit_factor"))
            if _is_positive_infinity(value)
        ]
        if no_loss_windows and (
            len(no_loss_windows) == len(window_ids)
            or (not gross_excluded and total_gross_profit > 0)
        ):
            profit_factor = math.inf
        elif no_loss_windows:
            profit_factor = None
            record(
                ["profit_factor"],
                dict.fromkeys(no_loss_windows, NONFINITE_VALUE),
                0,
            )
        else:
            profit_factor = duration_weighted(
                "profit_factor", ["profit_factor"]
            )

    # === MAX DRAWDOWN ===
    # Current producers emit nonnegative magnitudes. Consistently negative
    # values are accepted as the documented legacy convention and migrated.
    # Mixed signs are ambiguous and must not be normalized silently.
    drawdowns, drawdown_excluded = _valid_values(
        window_ids, per_window("max_drawdown")
    )
    record(
        ["max_drawdown", "worst_window_max_drawdown"],
        drawdown_excluded,
        len(drawdowns),
    )
    has_positive_drawdown = any(value > 0 for value in drawdowns)
    has_negative_drawdown = any(value < 0 for value in drawdowns)
    if has_positive_drawdown and has_negative_drawdown:
        raise ValueError(
            "Cannot aggregate mixed max_drawdown sign conventions."
        )
    drawdown_magnitudes = [abs(value) for value in drawdowns]
    max_drawdown = max(drawdown_magnitudes) if drawdown_magnitudes else None

    # Negative measured durations are not validated here.
    drawdown_durations, _ = valid("max_drawdown_duration")
    max_drawdown_duration = max(drawdown_durations, default=None)

    # === TRADE FREQUENCY (weighted by time) ===
    trades_per_year = duration_weighted(
        "trades_per_year",
        ["trades_per_year", "trades_per_month", "trades_per_week"],
    )
    trades_per_month = (
        trades_per_year / 12 if trades_per_year is not None else None
    )
    trades_per_week = (
        trades_per_year / 52 if trades_per_year is not None else None
    )

    # === WIN RATE (weighted by number of closed trades, not time) ===
    win_rate = trade_weighted("win_rate", ["win_rate"])
    current_win_rate = trade_weighted(
        "current_win_rate", ["current_win_rate"]
    )

    # === WIN/LOSS RATIO (weighted by number of closed trades) ===
    win_loss_ratio = trade_weighted("win_loss_ratio", ["win_loss_ratio"])
    current_win_loss_ratio = trade_weighted(
        "current_win_loss_ratio", ["current_win_loss_ratio"]
    )

    # === TRADE COUNTS (summed) ===
    number_of_trades, _ = total("number_of_trades", _count)
    closed_counts, closed_count_excluded = valid(
        "number_of_trades_closed", _count
    )
    number_of_trades_closed = sum(closed_counts) if closed_counts else None

    # === EXPOSURE (weighted by time) ===
    cumulative_exposure = duration_weighted(
        "cumulative_exposure", ["cumulative_exposure"]
    )
    exposure_ratio = duration_weighted("exposure_ratio", ["exposure_ratio"])

    # === AVERAGE TRADE RETURN (weighted by total trades) ===
    average_trade_return = trade_weighted(
        "average_trade_return", ["average_trade_return"]
    )
    average_trade_return_percentage = trade_weighted(
        "average_trade_return_percentage",
        ["average_trade_return_percentage"],
    )
    median_trade_return = safe_weighted_mean(
        [b.median_trade_return for b in valid_metrics],
        [b.number_of_trades_closed for b in valid_metrics]
    )
    median_trade_return_percentage = safe_weighted_mean(
        [b.median_trade_return_percentage for b in valid_metrics],
        [b.number_of_trades_closed for b in valid_metrics]
    )
    current_median_trade_return = safe_weighted_mean(
        [b.current_median_trade_return for b in valid_metrics],
        [b.number_of_trades for b in valid_metrics]
    )
    current_median_trade_return_percentage = safe_weighted_mean(
        [b.current_median_trade_return_percentage for b in valid_metrics],
        [b.number_of_trades for b in valid_metrics]
    )

    # === AVERAGE TRADE LOSS (weighted by losing trades) ===
    # Per-run win_rate is a fraction, and closed trades also include
    # breakevens. Use the producer's counts rather than estimating a
    # population from the complement of the win rate.
    losing_trade_weights = [
        _trade_population_count(b, "number_of_negative_trades")
        for b in valid_metrics
    ]

    average_trade_loss = trade_weighted(
        "average_trade_loss", ["average_trade_loss"],
        losing_trade_weights,
    )
    average_trade_loss_percentage = trade_weighted(
        "average_trade_loss_percentage", ["average_trade_loss_percentage"],
        losing_trade_weights,
    )

    # === AVERAGE TRADE GAIN (weighted by winning trades) ===
    winning_trade_weights = [
        _trade_population_count(b, "number_of_positive_trades")
        for b in valid_metrics
    ]

    average_trade_gain = trade_weighted(
        "average_trade_gain", ["average_trade_gain"],
        winning_trade_weights,
    )
    average_trade_gain_percentage = trade_weighted(
        "average_trade_gain_percentage", ["average_trade_gain_percentage"],
        winning_trade_weights,
    )

    # === WINDOW COUNTS ===
    number_of_windows = len(valid_metrics)
    number_of_profitable_windows = sum(
        1 for window_return in window_returns if window_return > 0
    ) if window_returns else None
    number_of_windows_with_trades = sum(
        1 for count in closed_counts if count > 0
    ) if closed_counts else None
    record(
        ["number_of_windows_with_trades"],
        closed_count_excluded,
        len(closed_counts),
    )

    # === VaR / CVaR (weighted by time) ===
    var_95 = duration_weighted("var_95", ["var_95"])
    cvar_95 = duration_weighted("cvar_95", ["cvar_95"])

    # === TRADE DURATIONS (weighted by number of closed trades) ===
    average_trade_duration = trade_weighted(
        "average_trade_duration", ["average_trade_duration"]
    )
    average_win_duration = trade_weighted(
        "average_win_duration", ["average_win_duration"]
    )
    average_loss_duration = trade_weighted(
        "average_loss_duration", ["average_loss_duration"]
    )

    # === CONSECUTIVE STREAKS (worst/best across all windows) ===
    consecutive_wins, _ = valid("max_consecutive_wins")
    max_consecutive_wins = max(consecutive_wins) if consecutive_wins else None

    consecutive_losses, _ = valid("max_consecutive_losses")
    max_consecutive_losses = max(
        consecutive_losses
    ) if consecutive_losses else None

    # === CONSISTENCY METRICS ===
    return_consistency = None
    win_rate_consistency = None
    sharpe_consistency = None
    consistency_score_val = None
    return_stability = None
    win_rate_stability = None
    sharpe_stability = None
    stability_score_val = None

    # Dispersion diagnostics are recorded even with too few windows.
    record(
        ["return_consistency", "return_stability"],
        window_return_excluded,
        len(window_returns),
    )
    per_window_sharpe, sharpe_excluded = _valid_values(
        window_ids, per_window("sharpe_ratio")
    )
    record(
        ["sharpe_consistency", "sharpe_stability"],
        sharpe_excluded,
        len(per_window_sharpe),
    )

    if len(valid_metrics) >= 2:
        # --- Per-window returns ---
        return_consistency = get_cv_consistency(window_returns)
        return_stability = get_normalized_stability(
            window_returns, 100.0
        )

        # --- Per-window win rates (windows with closed trades only) ---
        per_window_win_rates = []
        win_rate_excluded = {}
        for window_id, count, rate in zip(
            window_ids, closed_trades, per_window("win_rate")
        ):
            count, reason = _count(count)
            if reason is None and count == 0:
                continue
            rate, rate_reason = _number(rate)
            reason = reason or rate_reason
            if reason is None:
                per_window_win_rates.append(rate)
            else:
                win_rate_excluded[window_id] = reason
        record(
            ["win_rate_consistency", "win_rate_stability"],
            win_rate_excluded,
            len(per_window_win_rates),
        )
        win_rate_consistency = get_cv_consistency(per_window_win_rates)
        win_rate_stability = get_normalized_stability(
            per_window_win_rates, 50.0
        )

        # --- Per-window Sharpe ratios ---
        sharpe_consistency = get_cv_consistency(per_window_sharpe)
        sharpe_stability = get_normalized_stability(
            per_window_sharpe, 2.0
        )

        # --- Composite scores ---
        # Components use different window sets, so the composite entry
        # lists missing windows and reasons without a single count. The
        # profitable-window ratio uses the windows with a known return.
        record(
            ["consistency_score", "stability_score"],
            {
                **sharpe_excluded,
                **win_rate_excluded,
                **window_return_excluded,
            },
        )
        consistency_score_val = get_consistency_score(
            return_consistency, win_rate_consistency, sharpe_consistency,
            number_of_profitable_windows, len(window_returns),
        )
        stability_score_val = get_stability_score(
            return_stability, win_rate_stability, sharpe_stability,
            number_of_profitable_windows, len(window_returns),
        )

    if expected_window_count is not None:
        if expected_window_count < number_of_windows:
            raise ValueError(
                "expected_window_count cannot be less than evaluated windows."
            )
        window_count_missing = expected_window_count - number_of_windows
        complete = window_count_missing == 0
    else:
        window_count_missing = None
        complete = None

    return BacktestSummaryMetrics(
        aggregation_semantics_version=AGGREGATION_SEMANTICS_VERSION,
        aggregation_mode="independent_windows",
        return_definition="net_pnl_over_initial_capital",
        drawdown_definition="worst_window_positive_magnitude",
        window_count_expected=expected_window_count,
        window_count_evaluated=number_of_windows,
        window_count_missing=window_count_missing,
        complete=complete,
        capital_weighted_return_unavailable_reason=(
            capital_weighted_return_unavailable_reason
        ),
        total_net_gain=total_net_gain,
        total_net_gain_percentage=total_net_gain_percentage,
        capital_weighted_window_return=total_net_gain_percentage,
        median_window_return=median_window_return,
        worst_window_return=worst_window_return,
        best_window_return=best_window_return,
        mean_window_duration_days=mean_window_duration_days,
        average_net_gain=average_total_net_gain,
        average_net_gain_percentage=average_total_net_gain_percentage,
        total_loss=total_loss,
        total_loss_percentage=total_loss_percentage,
        average_loss=average_total_loss,
        average_loss_percentage=average_total_loss_percentage,
        total_growth=total_growth,
        total_growth_percentage=total_growth_percentage,
        average_growth=average_growth,
        average_growth_percentage=average_growth_percentage,
        cagr=cagr,
        sharpe_ratio=sharpe_ratio,
        sortino_ratio=sortino_ratio,
        calmar_ratio=calmar_ratio,
        duration_weighted_mean_window_cagr=cagr,
        duration_weighted_mean_window_sharpe_ratio=sharpe_ratio,
        duration_weighted_mean_window_sortino_ratio=sortino_ratio,
        duration_weighted_mean_window_calmar_ratio=calmar_ratio,
        profit_factor=profit_factor,
        annual_volatility=annual_volatility,
        duration_weighted_mean_window_annual_volatility=annual_volatility,
        max_drawdown=max_drawdown,
        worst_window_max_drawdown=max_drawdown,
        max_drawdown_duration=max_drawdown_duration,
        trades_per_year=trades_per_year,
        trades_per_month=trades_per_month,
        trades_per_week=trades_per_week,
        win_rate=win_rate,
        current_win_rate=current_win_rate,
        win_loss_ratio=win_loss_ratio,
        current_win_loss_ratio=current_win_loss_ratio,
        number_of_trades=number_of_trades,
        number_of_trades_closed=number_of_trades_closed,
        cumulative_exposure=cumulative_exposure,
        exposure_ratio=exposure_ratio,
        average_trade_return=average_trade_return,
        average_trade_return_percentage=average_trade_return_percentage,
        median_trade_return=median_trade_return,
        median_trade_return_percentage=median_trade_return_percentage,
        current_median_trade_return=current_median_trade_return,
        current_median_trade_return_percentage=(
            current_median_trade_return_percentage
        ),
        average_trade_loss=average_trade_loss,
        average_trade_loss_percentage=average_trade_loss_percentage,
        average_trade_gain=average_trade_gain,
        average_trade_gain_percentage=average_trade_gain_percentage,
        number_of_windows=number_of_windows,
        number_of_profitable_windows=number_of_profitable_windows,
        number_of_windows_with_trades=number_of_windows_with_trades,
        var_95=var_95,
        cvar_95=cvar_95,
        average_trade_duration=average_trade_duration,
        average_win_duration=average_win_duration,
        average_loss_duration=average_loss_duration,
        max_consecutive_wins=max_consecutive_wins,
        max_consecutive_losses=max_consecutive_losses,
        return_consistency=return_consistency,
        win_rate_consistency=win_rate_consistency,
        sharpe_consistency=sharpe_consistency,
        consistency_score=consistency_score_val,
        return_stability=return_stability,
        win_rate_stability=win_rate_stability,
        sharpe_stability=sharpe_stability,
        stability_score=stability_score_val,
        statistic_coverage=statistic_coverage,
    )
