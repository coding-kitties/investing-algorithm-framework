import json
import os
from concurrent.futures import ProcessPoolExecutor, as_completed, \
    wait, FIRST_COMPLETED
from dataclasses import replace
from logging import getLogger
from pathlib import Path
from random import Random
from typing import Any, Dict, Iterator, List, Union, Callable, Optional

from investing_algorithm_framework.domain.exceptions import \
    OperationalException
from investing_algorithm_framework.domain.utils.custom_tqdm import tqdm

from .backtest import Backtest
from .backtest_engine import BacktestEngine
from .backtest_index_row import SUMMARY_FIELD_PREFIX
from .backtest_window import BacktestWindow
from .study import WindowPart
from .bundle import (
    BUNDLE_EXT,
    is_bundle_file,
    open_bundle as _open_bundle,
    save_bundle as _save_bundle,
)

logger = getLogger("investing_algorithm_framework")


# ``format`` literal for save/load functions.
FORMAT_BUNDLE = "bundle"
FORMAT_DIRECTORY = "directory"
_VALID_FORMATS = {FORMAT_BUNDLE, FORMAT_DIRECTORY}


def _resolve_workers(workers: Optional[int]) -> int:
    if workers is None:
        return min(8, (os.cpu_count() or 1))
    return max(1, int(workers))


def resolve_backtest_path(
    storage_directory: Union[str, Path], algorithm_id: str
) -> Optional[str]:
    """Return the on-disk path for a stored backtest, or ``None``.

    Prefers ``<storage>/<algorithm_id>.obtf`` (issue #487 bundle
    format) and falls back to the legacy directory at
    ``<storage>/<algorithm_id>``.
    """
    bundle = os.path.join(
        str(storage_directory), f"{algorithm_id}{BUNDLE_EXT}"
    )
    if os.path.isfile(bundle):
        return bundle
    legacy = os.path.join(str(storage_directory), algorithm_id)
    if os.path.isdir(legacy):
        return legacy
    return None


def get_backtest(
    storage_directory: Union[str, Path], algorithm_id: str,
) -> Optional[Backtest]:
    """Load a single previously-saved :class:`Backtest` by its
    ``algorithm_id`` from *storage_directory*.

    Companion to :func:`resolve_backtest_path`: resolves the on-disk
    path (``.obtf`` bundle or legacy directory) and opens it. Returns
    ``None`` (rather than raising) when no backtest exists for
    ``algorithm_id`` in *storage_directory*, matching the
    ``get_``-prefixed lookup convention used elsewhere (e.g.
    ``Backtest.get_study``).
    """
    path = resolve_backtest_path(storage_directory, algorithm_id)
    if path is None:
        return None
    return Backtest.open(path)


def get_backtests(
    storage_directory: Union[str, Path], algorithm_ids: List[str],
) -> List[Backtest]:
    """Load multiple previously-saved backtests by ``algorithm_id``
    from *storage_directory*, e.g. the top-N winners of a prior
    parameter sweep.

    Args:
        storage_directory: Directory the backtests were saved to
            (the same ``backtest_storage_directory`` passed to
            ``App.run_backtest``).
        algorithm_ids: ``algorithm_id``s to load.

    Returns:
        List[Backtest]: One entry per ``algorithm_id`` that resolved
            to an on-disk backtest, in the same order as
            ``algorithm_ids``. Ids with no matching backtest are
            skipped (with a warning) rather than raising, since a
            partial storage directory shouldn't abort the whole
            batch load.
    """
    backtests: List[Backtest] = []
    for algorithm_id in algorithm_ids:
        bt = get_backtest(storage_directory, algorithm_id)
        if bt is None:
            logger.warning(
                "No backtest found for algorithm_id %r in %s; skipping.",
                algorithm_id, storage_directory,
            )
            continue
        backtests.append(bt)
    return backtests


# --- worker entry points (must be top-level so they pickle) -------------


def _save_one_bundle(args):
    backtest, target, include_ohlcv, ohlcv_store = args
    return str(_save_bundle(
        backtest, target,
        include_ohlcv=include_ohlcv,
        ohlcv_store=ohlcv_store,
    ))


def _load_one_bundle(path: str):
    return _open_bundle(path)


def _load_one_directory(path: str):
    return Backtest.open(path)


def _load_one_dispatch(item):
    path, kind = item
    if kind == "bundle":
        return _load_one_bundle(path)
    return _load_one_directory(path)


def save_backtests_to_directory(
    backtests: List[Backtest],
    directory_path: Union[str, Path],
    backtest_date_range=None,
    dir_name_generation_function: Callable[[Backtest], str] = None,
    number_of_backtests_to_save: int = None,
    filter_function: Callable[[Backtest], bool] = None,
    show_progress: bool = False,
    format: str = FORMAT_BUNDLE,
    workers: Optional[int] = None,
    include_ohlcv: bool = False,
    write_index: bool = True,
) -> None:
    """
    Saves a list of Backtest objects to the specified directory.

    Args:
        backtests (List[Backtest]): List of Backtest objects to save.
        directory_path (str): Path to the directory where backtests
            will be saved.
        backtest_date_range (BacktestDateRange, optional): Date range
            to filter backtests before saving. If provided, only backtest runs
            with this date range will be saved. Defaults to None.
        dir_name_generation_function (Callable[[Backtest], str], optional):
            A function that takes a Backtest object as input and returns
            a string to be used as the **bundle base name** (or directory
            name in legacy ``directory`` format). If not provided, the
            backtest's ``algorithm_id`` is used.
        number_of_backtests_to_save (int, optional): Maximum number of
            backtests to save. If None, all backtests will be saved.
        filter_function (Callable[[Backtest], bool], optional): A function
            that takes a Backtest object as input and returns True if the
            backtest should be saved. Defaults to None.
        show_progress (bool, optional): Whether to display a progress bar
            while saving backtests. Defaults to False.
        format: Persistence layout. ``"bundle"`` (default, issue #487)
            writes one ``.obtf`` file per backtest. ``"directory"``
            keeps the legacy human-readable per-file JSON layout.
        workers: Process pool size for parallel saves. Only used in
            ``bundle`` mode. Defaults to ``min(8, os.cpu_count())``.
            Pass ``1`` to disable parallelism.
        include_ohlcv: Forward to :py:func:`save_bundle`. Only used in
            ``bundle`` mode.
        write_index: When True (the default) and ``format='bundle'``,
            write a top-level ``index.parquet`` containing one row per
            saved backtest with its summary metrics, parameters and the
            relative bundle path. Loaders can use this to filter
            without opening any bundle.

    Returns:
        None
    """
    if format not in _VALID_FORMATS:
        raise OperationalException(
            f"Unknown format '{format}'. Expected one of {_VALID_FORMATS}."
        )

    if not os.path.exists(directory_path):
        os.makedirs(directory_path)

    # Filter + cap up front so progress / parallel scheduling sees the
    # real workload.
    selected: List[tuple] = []
    for backtest in backtests:
        if number_of_backtests_to_save is not None and \
                len(selected) >= number_of_backtests_to_save:
            break
        if filter_function is not None and not filter_function(backtest):
            continue

        if dir_name_generation_function is not None:
            base_name = dir_name_generation_function(backtest)
        else:
            base_name = getattr(backtest, "algorithm_id", None)
        if base_name is None:
            logger.warning(
                "Backtest algorithm_id is None. "
                "Generating a random name."
            )
            base_name = str(Random().randint(100000, 999999))
        selected.append((backtest, base_name))

    iterator = selected
    if show_progress:
        iterator = tqdm(selected, desc="Saving backtests")

    saved_paths: List[str] = []

    if format == FORMAT_DIRECTORY:
        # Legacy serial path — directory format keeps full backwards
        # compatibility (parallelising it adds little value because the
        # bottleneck is the per-file syscalls, not CPU).
        for backtest, base_name in iterator:
            path = os.path.join(directory_path, base_name)
            backtest.save(
                path,
                backtest_date_ranges=[backtest_date_range]
                if backtest_date_range else None,
            )
            saved_paths.append(path)
    else:
        # Bundle format — fan out across a process pool.
        ohlcv_store = (
            os.path.join(str(directory_path), "ohlcv")
            if include_ohlcv else None
        )
        n_workers = _resolve_workers(workers)

        if n_workers <= 1 or len(selected) <= 1:
            for backtest, base_name in iterator:
                target = os.path.join(
                    str(directory_path), f"{base_name}{BUNDLE_EXT}"
                )
                p = _save_bundle(
                    backtest, target,
                    include_ohlcv=include_ohlcv,
                    ohlcv_store=ohlcv_store,
                )
                saved_paths.append(str(p))
        else:
            tasks = [
                (
                    bt,
                    os.path.join(
                        str(directory_path), f"{name}{BUNDLE_EXT}"
                    ),
                    include_ohlcv,
                    ohlcv_store,
                )
                for bt, name in selected
            ]
            with ProcessPoolExecutor(max_workers=n_workers) as ex:
                futures = [ex.submit(_save_one_bundle, t) for t in tasks]
                pbar = (
                    tqdm(
                        total=len(futures),
                        desc="Saving backtests",
                    )
                    if show_progress
                    else None
                )
                for fut in as_completed(futures):
                    saved_paths.append(fut.result())
                    if pbar is not None:
                        pbar.update(1)
                if pbar is not None:
                    pbar.close()

        if write_index and selected:
            try:
                _write_index(directory_path, [bt for bt, _ in selected])
            except Exception as e:  # pragma: no cover - non-fatal
                logger.warning(f"Failed to write index.parquet: {e}")


def retag_backtests(
    tag: str,
    directory_path: Optional[Union[str, Path]] = None,
    strategy_id: Optional[str] = None,
) -> int:
    """
    Retag backtests with a new tag value.

    Supports two modes:
    - **By directory**: provide ``directory_path`` to retag every
      backtest found in that directory (or a single backtest if the
      path itself is a backtest directory).
    - **By strategy_id**: provide both ``directory_path`` *and*
      ``strategy_id`` to retag only the backtest whose
      ``algorithm_id`` matches.

    The tag is written to ``tag.json`` inside each matching backtest
    directory so it persists across subsequent loads.

    Args:
        tag: The new tag string to assign.
        directory_path: Path to a directory containing backtests, or
            the path to a single backtest directory.
        strategy_id: When given together with ``directory_path``,
            only the backtest with this ``algorithm_id`` is retagged.

    Returns:
        int: The number of backtests that were retagged.

    Raises:
        OperationalException: If neither ``directory_path`` nor
            ``strategy_id`` is provided, or if the directory does
            not exist.
    """
    if directory_path is None:
        raise OperationalException(
            "directory_path is required for retag_backtests."
        )

    directory_path = str(directory_path)

    if not os.path.isdir(directory_path):
        raise OperationalException(
            f"Directory {directory_path} does not exist."
        )

    count = 0

    # Check if directory_path itself is a single backtest
    if _is_backtest_dir(directory_path):
        if _retag_single(directory_path, tag, strategy_id):
            count += 1
        return count

    # Walk sub-directories looking for backtest dirs
    for name in os.listdir(directory_path):
        sub = os.path.join(directory_path, name)
        if os.path.isdir(sub) and _is_backtest_dir(sub):
            if _retag_single(sub, tag, strategy_id):
                count += 1

    return count


def _is_backtest_dir(path: str) -> bool:
    """Return True if *path* looks like a saved backtest."""
    return (
        os.path.isfile(os.path.join(path, "algorithm_id.json"))
        and os.path.isdir(os.path.join(path, "runs"))
    )


def _retag_single(
    backtest_dir: str, tag: str, strategy_id: Optional[str]
) -> bool:
    """Write ``tag.json`` into *backtest_dir*.

    If *strategy_id* is given, only write when the backtest's
    algorithm_id matches.  Returns True when a write happened.
    """
    if strategy_id is not None:
        id_file = os.path.join(backtest_dir, "algorithm_id.json")
        if not os.path.isfile(id_file):
            return False
        try:
            with open(id_file, 'r') as f:
                aid = json.load(f).get('algorithm_id')
        except (json.JSONDecodeError, OSError):
            return False
        if aid != strategy_id:
            return False

    tag_file = os.path.join(backtest_dir, "tag.json")
    with open(tag_file, 'w') as f:
        json.dump({'tag': tag}, f, indent=4)
    return True


def _discover_backtest_sources(
    directory_path: Union[str, Path], recursive: bool = False
) -> List[tuple]:
    """Find ``.obtf`` bundle files and legacy backtest directories
    under *directory_path*, returned as ``(path, kind)`` tuples.

    When *recursive* is False, only entries directly inside
    *directory_path* are considered (historical behaviour of
    :func:`load_backtests_from_directory`). When True, the tree is
    walked in a single ``os.walk`` pass, pruning recursion as soon as
    a legacy backtest directory is matched — its internals (e.g. an
    ``ohlcv/`` cache folder) are never additional backtests — so
    large nested layouts (e.g. one subfolder per study/window) are
    discovered without repeated ``os.listdir`` calls per subfolder.
    """
    sources: List[tuple] = []

    if not recursive:
        for entry in sorted(os.listdir(directory_path)):
            if entry == "checkpoints.json" or entry.endswith(".py"):
                continue
            if entry == "index.parquet" or entry == "ohlcv":
                continue
            full = os.path.join(directory_path, entry)
            if os.path.isfile(full):
                if entry.endswith(BUNDLE_EXT) or is_bundle_file(full):
                    sources.append((full, "bundle"))
            elif os.path.isdir(full):
                sources.append((full, "directory"))
        return sources

    for root, dirs, files in os.walk(directory_path):
        dirs.sort()
        if "ohlcv" in dirs:
            dirs.remove("ohlcv")
        for fname in sorted(files):
            if fname == "checkpoints.json" or fname.endswith(".py"):
                continue
            if fname == "index.parquet":
                continue
            full = os.path.join(root, fname)
            if fname.endswith(BUNDLE_EXT) or is_bundle_file(full):
                sources.append((full, "bundle"))
        # A legacy backtest directory is identified by algorithm_id.json
        # plus at least one runs slot (v9.0: vector_runs/event_runs;
        # legacy v8: a single runs/ dir).
        for dname in list(dirs):
            d = os.path.join(root, dname)
            has_id = os.path.isfile(os.path.join(d, "algorithm_id.json"))
            has_runs = (
                os.path.isdir(os.path.join(d, "runs"))
                or os.path.isdir(os.path.join(d, "vector_runs"))
                or os.path.isdir(os.path.join(d, "event_runs"))
            )
            if has_id and has_runs:
                sources.append((d, "directory"))
                dirs.remove(dname)  # don't descend into a matched backtest

    return sources


def _load_backtests_from_sources(
    sources: List[tuple],
    show_progress: bool = False,
    workers: Optional[int] = None,
) -> List[Backtest]:
    """Load every ``(path, kind)`` source, in parallel via a process
    pool when there is more than one and *workers* != 1. Shared by
    :func:`load_backtests_from_directory` and :func:`load_backtests`.
    """
    backtests: List[Backtest] = []
    n_workers = _resolve_workers(workers)

    pbar = None
    if show_progress:
        pbar = tqdm(total=len(sources), desc="Loading backtests")

    if n_workers <= 1 or len(sources) <= 1:
        for item in sources:
            try:
                backtests.append(_load_one_dispatch(item))
            except Exception as e:
                logger.error(
                    f"Failed to load backtest from {item[0]}: {e}"
                )
            finally:
                if pbar is not None:
                    pbar.update(1)
    else:
        # Process pool only handles bundle loads efficiently; loading
        # legacy directories from workers also works but the win is
        # smaller. We still parallelise both for simplicity. Submission
        # is bounded to ``n_workers`` in flight so the executor's
        # feeder thread does not buffer the entire source list, and
        # workers are recycled (Python 3.11+) so RSS stays bounded.
        import sys
        pool_kwargs = {"max_workers": n_workers}
        if sys.version_info >= (3, 11):
            pool_kwargs["max_tasks_per_child"] = 16

        sources_iter = iter(sources)
        inflight = {}

        with ProcessPoolExecutor(**pool_kwargs) as ex:
            def _submit_next():
                try:
                    it = next(sources_iter)
                except StopIteration:
                    return False
                inflight[ex.submit(_load_one_dispatch, it)] = it
                return True

            for _ in range(n_workers):
                if not _submit_next():
                    break

            while inflight:
                done_set, _unused = wait(
                    inflight.keys(), return_when=FIRST_COMPLETED
                )
                for fut in done_set:
                    src = inflight.pop(fut)
                    try:
                        backtests.append(fut.result())
                    except Exception as e:
                        logger.error(
                            f"Failed to load backtest from {src[0]}: {e}"
                        )
                    finally:
                        if pbar is not None:
                            pbar.update(1)
                    _submit_next()

    if pbar is not None:
        pbar.close()

    return backtests


def load_backtests_from_directory(
    directory_path: Union[str, Path],
    filter_function: Callable[[Backtest], bool] = None,
    number_of_backtests_to_load: int = None,
    show_progress: bool = False,
    workers: Optional[int] = None,
    recursive: bool = False,
) -> List[Backtest]:
    """
    Loads Backtest objects from the specified directory.

    Auto-detects each entry: ``.obtf`` bundle files (issue #487) and
    legacy backtest directories are both supported and may coexist in
    the same parent directory.

    Args:
        directory_path (str): Path to the directory from which backtests
            will be loaded.
        filter_function (Callable[[Backtest], bool], optional): A function
            that takes a Backtest object as input and returns True if the
            backtest should be included in the result. Defaults to None.
        number_of_backtests_to_load (int, optional): Maximum number of
            backtests to load. If None, all backtests will be loaded.
        show_progress (bool, optional): Whether to display a progress bar
            while loading backtests. Defaults to False.
        workers: Process pool size for parallel loads. Defaults to
            ``min(8, os.cpu_count())``. Pass ``1`` to disable.
        recursive (bool, optional): When True, also search
            subdirectories (single ``os.walk`` pass, pruned as soon as
            a backtest is matched) instead of only the top level of
            *directory_path*. Defaults to False. See also
            :func:`load_backtests`, a convenience wrapper with
            ``recursive=True``.

    Returns:
        List[Backtest]: List of loaded Backtest objects.
    """
    if not os.path.exists(directory_path):
        logger.warning(
            f"Directory {directory_path} does not exist. "
            "No backtests loaded."
        )
        return []

    sources = _discover_backtest_sources(directory_path, recursive=recursive)

    if number_of_backtests_to_load is not None:
        sources = sources[: max(0, int(number_of_backtests_to_load))]

    backtests = _load_backtests_from_sources(
        sources, show_progress=show_progress, workers=workers
    )

    if filter_function is not None:
        try:
            backtests = [bt for bt in backtests if filter_function(bt)]
        except Exception as fe:  # pragma: no cover - defensive
            logger.error(f"Error in filter_function: {fe}")

    return backtests


def load_backtests(
    directory_path: Union[str, Path],
    filter_function: Callable[[Backtest], bool] = None,
    number_of_backtests_to_load: int = None,
    show_progress: bool = False,
    workers: Optional[int] = None,
) -> List[Backtest]:
    """Recursively load every backtest found anywhere under
    *directory_path*.

    Convenience wrapper around
    :func:`load_backtests_from_directory(..., recursive=True)
    <load_backtests_from_directory>` — useful for storage layouts that
    group ``.obtf`` bundles and/or legacy backtest directories into
    nested subfolders (e.g. one per study or per backtest window).

    Args:
        directory_path: Root directory to scan recursively.
        filter_function (Callable[[Backtest], bool], optional): A function
            that takes a Backtest object as input and returns True if the
            backtest should be included in the result. Defaults to None.
        number_of_backtests_to_load (int, optional): Maximum number of
            backtests to load (applied after discovery, before loading).
        show_progress (bool, optional): Whether to display a progress bar
            while loading backtests. Defaults to False.
        workers: Process pool size for parallel loads. Defaults to
            ``min(8, os.cpu_count())``. Pass ``1`` to disable.

    Returns:
        List[Backtest]: List of loaded Backtest objects.
    """
    return load_backtests_from_directory(
        directory_path,
        filter_function=filter_function,
        number_of_backtests_to_load=number_of_backtests_to_load,
        show_progress=show_progress,
        workers=workers,
        recursive=True,
    )


def iter_backtests_from_directory(
    directory_path: Union[str, Path],
    filter_function: Callable[[Backtest], bool] = None,
    number_of_backtests_to_load: int = None,
    show_progress: bool = False,
):
    """Yield :class:`Backtest` objects one at a time from *directory_path*.

    Memory-stable alternative to :func:`load_backtests_from_directory`:
    each backtest is loaded only when the caller asks for the next
    item, so peak memory equals one backtest at a time. Use this when
    a directory contains so many large backtests that the full list
    would not fit in RAM.

    Example:
        >>> for bt in iter_backtests_from_directory(path):
        ...     process(bt)
        ...     # bt is dropped here; its memory is reclaimed before
        ...     # the next one is read from disk.

    Args:
        directory_path: Source directory.
        filter_function: Optional predicate; backtests for which it
            returns False are skipped.
        number_of_backtests_to_load: Optional cap on the number of
            backtests yielded.
        show_progress: Display a tqdm progress bar.
    """
    directory_path = str(directory_path)
    if not os.path.exists(directory_path):
        logger.warning(
            f"Directory {directory_path} does not exist. "
            "No backtests loaded."
        )
        return

    sources: List[tuple] = _discover_backtest_sources(
        directory_path, recursive=False
    )

    if number_of_backtests_to_load is not None:
        sources = sources[: max(0, int(number_of_backtests_to_load))]

    pbar = tqdm(
        total=len(sources),
        desc="Loading backtests",
        disable=not show_progress,
    )
    try:
        for item in sources:
            try:
                bt = _load_one_dispatch(item)
            except Exception as e:
                logger.error(
                    f"Failed to load backtest from {item[0]}: {e}"
                )
                pbar.update(1)
                continue
            try:
                if filter_function is not None and not filter_function(bt):
                    pbar.update(1)
                    continue
            except Exception as fe:  # pragma: no cover - defensive
                logger.error(f"Error in filter_function: {fe}")
                pbar.update(1)
                continue
            yield bt
            pbar.update(1)
    finally:
        pbar.close()


# ---------------------------------------------------------------------------
# Index helpers (#487 step 4)
# ---------------------------------------------------------------------------


def _backtest_to_index_rows(
    bt: Backtest, bundle_path: Optional[str] = None,
):
    """Flatten a backtest's per-engine summary + identity into rows.

    Thin wrapper around :meth:`Backtest.index_rows` for callers that
    want the legacy flat dict shape (Parquet / SQL columns). Returns
    one row per populated engine — vector first, then event. The
    typed :class:`BacktestIndexRow` is the authoritative contract —
    see ``docs/architecture/backtest/tiered-backtest-storage.md`` §3.1
    and the v9.0 dual-engine design doc §6.
    """
    return [
        row.to_flat_dict()
        for row in bt.index_rows(bundle_path=bundle_path)
    ]


def _write_index(directory_path: Union[str, Path], backtests: List[Backtest]):
    """Write ``<directory_path>/index.parquet`` with one row per
    (backtest, engine) pair.

    Uses pandas + pyarrow. Failures are non-fatal — the caller logs them.
    """
    import pandas as pd  # local import keeps top of module light

    rows = []
    for bt in backtests:
        base = getattr(bt, "algorithm_id", None) or "backtest"
        rel = f"{base}{BUNDLE_EXT}"
        rows.extend(_backtest_to_index_rows(bt, bundle_path=rel))

    df = pd.DataFrame(rows)
    target = Path(directory_path) / "index.parquet"
    df.to_parquet(target, index=False, compression="zstd")


def _engine_key(engine: Union[BacktestEngine, str]) -> str:
    if engine == "event":
        return engine
    value = BacktestEngine.from_value(engine)
    return "event" if value == BacktestEngine.EVENT_DRIVEN else value.value


def _window_names(study, run) -> List[str]:
    """Recover parent names even when only dates survived serialization."""
    names = [run.backtest_window.name]
    for window in study.backtest_windows:
        if any(
            dr is not None and dr.start_date == run.backtest_start_date
            and dr.end_date == run.backtest_end_date
            for dr in (window.train_range, window.test_range)
        ):
            names.append(window.name)
    names.append(run.backtest_date_range_name)
    return [name for name in names if name]


def _window_runs(study, engine, window, window_part):
    if isinstance(window, int):
        runs = study.get_runs(engine)[window:window + 1]
    elif isinstance(window, str):
        runs = [
            run for run in study.get_runs(engine)
            if window in _window_names(study, run)
        ]
    else:
        runs = study.get_runs(engine, backtest_window=window)
    if window_part not in (None, WindowPart.BOTH):
        return [run for run in runs if run.window_role == window_part]
    return runs


class BacktestIndex:
    """Lightweight reader for the ``index.parquet`` produced by
    :py:func:`save_backtests_to_directory` (issue #487).

    Lets analysis code filter on summary metrics / parameters
    *without opening any bundle*. Bundles for surviving rows can then
    be loaded explicitly via :py:meth:`load_backtests`.

    ``run_reports`` is None by default, or a list of transient event-tick
    report dictionaries when capture is requested. It includes evaluated
    algorithms/windows, even if later metric filters prune their results.
    Calling ``filter`` keeps reports for the surviving algorithm ids.
    Reopening an index does not automatically restore reports. When
    persistence was requested, load_run_reports explicitly reads the
    compressed sidecars referenced by the current rows.
    """

    def __init__(
        self, directory: Union[str, Path], dataframe,
        run_reports: Optional[List[Dict[str, Any]]] = None,
    ):
        self.directory = Path(directory)
        self.df = dataframe
        self.run_reports = run_reports
        self._window_backtests: Dict[Path, Backtest] = {}

    @classmethod
    def open(
        cls,
        directory: Union[str, Path],
        *,
        filename: str = "index.parquet",
    ) -> "BacktestIndex":
        """Open a global index or a named sweep-session index sidecar."""
        import pandas as pd

        path = Path(directory) / filename
        if not path.exists():
            raise FileNotFoundError(
                f"No backtest index at {path}; save an index before "
                "opening it."
            )
        return cls(directory, pd.read_parquet(path))

    def __len__(self) -> int:
        return len(self.df)

    def _distinct_identifiers(self, column: str) -> List[str]:
        if self.df.empty:
            return []
        if column not in self.df.columns:
            raise OperationalException(
                f"Backtest index must contain a {column} column."
            )
        values = self.df[column].dropna().drop_duplicates().tolist()
        if any(not isinstance(value, str) for value in values):
            raise OperationalException(
                f"Backtest index {column} values must be strings or null."
            )
        return sorted(values)

    def get_algorithm_ids(self) -> List[str]:
        """Return sorted, distinct non-null algorithm ids in this index."""
        return self._distinct_identifiers("algorithm_id")

    def get_study_names(self) -> List[str]:
        """Return sorted, distinct non-null study names in this index."""
        return self._distinct_identifiers("study_name")

    def get_engine_types(self) -> List[str]:
        """Return sorted, distinct engine types, e.g. event and vector."""
        return self._distinct_identifiers("engine_type")

    def get_universe_keys(self) -> List[str]:
        """Return distinct universe keys, excluding null pooled rows."""
        return self._distinct_identifiers("universe_key")

    def get_number_of_algorithms(self) -> int:
        """Count distinct algorithm ids, not study/engine/universe rows."""
        return len(self.get_algorithm_ids())

    def get_number_of_studies(self) -> int:
        """Count distinct study names across all algorithms."""
        return len(self.get_study_names())

    def get_number_of_engines(self) -> int:
        """Count distinct engine types across all algorithms and studies."""
        return len(self.get_engine_types())

    def get_number_of_universes(self) -> int:
        """Count distinct recorded universe keys, excluding pooled rows."""
        return len(self.get_universe_keys())

    def get_summary(self) -> Dict[str, int]:
        """Describe the current index without loading backtest bundles."""
        return {
            "number_of_rows": len(self),
            "number_of_algorithms": self.get_number_of_algorithms(),
            "number_of_studies": self.get_number_of_studies(),
            "number_of_engines": self.get_number_of_engines(),
            "number_of_universes": self.get_number_of_universes(),
        }

    def filter(
        self,
        predicate: Optional[Callable] = None,
        *,
        study: Optional[str] = None,
        window: Union[BacktestWindow, str, int, None] = None,
        engine: Union[BacktestEngine, str, None] = None,
        algorithm_id: Optional[str] = None,
        window_name: Optional[str] = None,
        window_part: Union[WindowPart, str, None] = None,
    ) -> "BacktestIndex":
        """Return a new index scoped by algorithm, engine, study and runs.

        Algorithm, engine and study filters only read index rows. A
        window filter opens the surviving bundles and retains only matching
        runs, rebuilding summary rows from their recorded metrics. A window
        can be a ``BacktestWindow``, a name, or a zero-based position in each
        current study/engine's run list. Use ``window_name`` instead of
        ``window`` for explicit name selection. ``window_part`` selects
        recorded train or test runs, or both, across the selected windows.
        ``predicate`` receives a pandas
        Series after study and window filtering, so metric predicates see
        the selected window's summary.
        The original index and saved bundles are not modified.
        """
        if study is not None and (
            not isinstance(study, str) or not study.strip()
        ):
            raise ValueError("study must be a nonempty name.")
        if algorithm_id is not None and (
            not isinstance(algorithm_id, str) or not algorithm_id.strip()
        ):
            raise ValueError("algorithm_id must be a nonempty string.")
        if engine is not None:
            engine = _engine_key(engine)
        if window_name is not None:
            if window is not None:
                raise ValueError(
                    "Provide either window or window_name, not both."
                )
            if not isinstance(window_name, str) or not window_name.strip():
                raise ValueError("window_name must be a nonempty name.")
            window = window_name
        if window_part is not None:
            window_part = WindowPart(window_part)
        if window is not None and (
            isinstance(window, bool)
            or not isinstance(window, (BacktestWindow, str, int))
            or (isinstance(window, str) and not window.strip())
            or (isinstance(window, int) and window < 0)
        ):
            raise ValueError(
                "window must be a BacktestWindow, name, or nonnegative position."
            )

        dataframe = self.df
        select_runs = window is not None or window_part is not None
        for column, value in (
            ("algorithm_id", algorithm_id),
            ("study_name", study),
            ("engine_type", engine),
        ):
            if value is None or dataframe.empty:
                continue
            resolve_in_bundle = select_runs and column != "algorithm_id"
            if column not in dataframe:
                if resolve_in_bundle:
                    continue
                raise OperationalException(
                    f"Backtest index has no {column} column."
                )
            mask = dataframe[column].eq(value)
            if resolve_in_bundle:
                mask |= dataframe[column].isna()
            dataframe = dataframe.loc[mask]
        bundles = self._window_backtests
        if select_runs and not dataframe.empty:
            dataframe, bundles = self._filter_window(
                dataframe, study, window, engine, window_part,
            )
        if predicate is not None and not dataframe.empty:
            mask = dataframe.apply(predicate, axis=1).astype(bool)
            dataframe = dataframe.loc[mask]

        reports = None
        if self.run_reports is not None:
            algorithm_ids = (
                set(dataframe["algorithm_id"]) if not dataframe.empty else set()
            )
            reports = [
                report for report in self.run_reports
                if report["algorithm_id"] in algorithm_ids
            ]
        result = BacktestIndex(
            self.directory, dataframe.copy(), run_reports=reports,
        )
        if bundles and not dataframe.empty:
            result._window_backtests = {
                self.directory / path: bundles[self.directory / path]
                for path in dataframe["bundle_path"].unique()
            }
        return result

    def _filter_window(
        self, dataframe, study_name, window, engine_type, window_part,
    ):
        import pandas as pd

        if "bundle_path" not in dataframe or any(
            not isinstance(path, str) or not path
            for path in dataframe["bundle_path"]
        ):
            raise OperationalException("Backtest index contains an invalid bundle_path.")

        def matches_scope(row, study, engine):
            return (
                (pd.isna(row.get("study_name")) or row["study_name"] == study)
                and (pd.isna(row.get("engine_type")) or row["engine_type"] == engine)
            )

        rows = []
        bundles = {}
        for path, group in dataframe.groupby("bundle_path", sort=False):
            scope_rows = group.to_dict("records")
            resolved = self.directory / path
            source = self._open_index_bundle(resolved)
            studies = {}
            for name, study in source.studies.items():
                if study_name is not None and study_name != name:
                    continue
                slots = {}
                for engine, slot in study.engine_results.items():
                    if engine_type is not None and engine != engine_type:
                        continue
                    scope = [
                        row for row in scope_rows
                        if matches_scope(row, name, engine)
                    ]
                    if not scope:
                        continue
                    runs = _window_runs(study, engine, window, window_part)
                    if all(pd.notna(row.get("universe_key")) for row in scope):
                        keys = {row["universe_key"] for row in scope}
                        runs = [
                            run for run in runs
                            if (run.metadata or {}).get("universe_key") in keys
                        ]
                    if runs:
                        slots[engine] = replace(
                            slot, runs=runs, summary=None, summaries_by_universe={},
                            monte_carlo_tests=[
                                test for test in slot.monte_carlo_tests
                                if any(
                                    test.backtest_window == run.backtest_window
                                    for run in runs
                                )
                            ],
                        )
                if slots:
                    studies[name] = replace(study, engine_results=slots)
            if not studies:
                continue
            projected = source._with_studies(studies)
            projected.regenerate_summaries()
            projected.regenerate_summaries_by_universe()
            for entry in projected.index_rows(bundle_path=path):
                for row in scope_rows:
                    if (
                        matches_scope(row, entry.study_name, entry.engine_type)
                        and (
                            entry.universe_key is None if pd.isna(row.get("universe_key"))
                            else row["universe_key"] == entry.universe_key
                        )
                    ):
                        rows.append({
                            **{key: value for key, value in row.items()
                               if not key.startswith(SUMMARY_FIELD_PREFIX)},
                            **entry.to_flat_dict(),
                        })
                        bundles[resolved] = projected
        filtered = pd.DataFrame(rows)
        columns = dataframe.columns.union(filtered.columns, sort=False)
        return filtered.reindex(columns=columns), bundles

    def _open_index_bundle(self, path: Path) -> Backtest:
        if path in self._window_backtests:
            return self._window_backtests[path]
        return Backtest.open(path)

    def load_run_reports(
        self, algorithm_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Load persisted reports for the current algorithm/study/engine rows.

        Does not populate run_reports or load backtest bundles. Universe
        rows share algorithm-wide snapshots; they do not trim report contents.
        Missing references/files and corrupt sidecars raise explicitly.
        """
        from .run_report_storage import (
            REPORT_SCOPE_COLUMNS, RUN_REPORTS_PATH_COLUMN,
            iter_run_reports, report_scope,
        )

        if algorithm_id is not None and (
            not isinstance(algorithm_id, str) or not algorithm_id
        ):
            raise ValueError("algorithm_id must be a non-empty string")
        frame = self.df
        if algorithm_id is not None:
            if algorithm_id not in self.get_algorithm_ids():
                raise OperationalException(
                    f"Algorithm {algorithm_id!r} is not present in this index."
                )
            frame = frame.loc[frame["algorithm_id"].eq(algorithm_id)]
        if frame.empty:
            return []
        required = (*REPORT_SCOPE_COLUMNS, RUN_REPORTS_PATH_COLUMN)
        if any(column not in frame for column in required):
            raise OperationalException(
                "Index has no complete persisted run report references. "
                "Rerun with capture_run_reports=True and "
                "persist_run_reports=True."
            )
        scopes_by_path = {}
        for row in frame[list(required)].itertuples(index=False, name=None):
            *scope, reference = row
            if any(not isinstance(value, str) or not value for value in row):
                raise OperationalException(
                    "Index contains an invalid run report scope or "
                    "run_reports_path. Reports must be persisted for "
                    "every selected row."
                )
            scopes_by_path.setdefault(reference, set()).add(tuple(scope))
        reports = []
        for reference, scopes in scopes_by_path.items():
            for report in iter_run_reports(self.directory, reference):
                if report_scope(report) in scopes:
                    reports.append(report)
        return reports

    def get_backtest(self, algorithm_id: str) -> Optional[Backtest]:
        """Load the bundle indexed for an algorithm, or return None.

        Respects the current rows, including filters. Repeated rows for
        one bundle load it once; multiple distinct bundles are ambiguous.
        Invalid index data and bundle loading errors propagate.
        """
        if self.df.empty:
            return None
        if "algorithm_id" not in self.df.columns:
            raise OperationalException(
                "Backtest index must contain an algorithm_id column."
            )
        matches = self.df.loc[self.df["algorithm_id"].eq(algorithm_id)]
        if matches.empty:
            return None
        if "bundle_path" not in matches.columns:
            raise OperationalException(
                "Backtest index must contain a bundle_path column."
            )
        if len(matches["bundle_path"].drop_duplicates()) > 1:
            raise OperationalException(
                f"Backtest index contains multiple bundles for "
                f"algorithm_id {algorithm_id!r}; filter the index first."
            )
        path = matches["bundle_path"].iloc[0]
        if not isinstance(path, str) or not path:
            raise OperationalException(
                "Backtest index contains an invalid bundle_path."
            )
        return self._open_index_bundle(self.directory / path)

    def first(self) -> Optional[Backtest]:
        """Load the first indexed bundle, or None for an empty selection."""
        if self.df.empty:
            return None
        return next(self.iter_backtests())

    def iter_backtests(self) -> Iterator[Backtest]:
        """Load one full backtest at a time, without retaining prior ones.

        Multiple study/engine rows referencing the same bundle yield it
        once. Loading errors propagate; callers decide whether to retry.
        Collecting this iterator into a list defeats the memory benefit.
        """
        if "bundle_path" not in self.df.columns:
            raise OperationalException(
                "Backtest index must contain a bundle_path column."
            )
        seen = set()
        for path in self.df["bundle_path"]:
            if not isinstance(path, str) or not path:
                raise OperationalException(
                    "Backtest index contains an invalid bundle_path."
                )
            resolved = self.directory / path
            if resolved in seen:
                continue
            seen.add(resolved)
            yield self._open_index_bundle(resolved)

    def load_backtests(
        self,
        workers: Optional[int] = None,
        show_progress: bool = False,
    ) -> List[Backtest]:
        """Load all backtest bundles referenced by the current rows."""
        if self._window_backtests or self.df.empty:
            return list(self.iter_backtests()) if not self.df.empty else []
        n_workers = _resolve_workers(workers)
        paths = [
            str(self.directory / p)
            for p in self.df["bundle_path"].drop_duplicates().tolist()
            if isinstance(p, str)
        ]
        out: List[Backtest] = []
        pbar = (
            tqdm(total=len(paths), desc="Loading backtests")
            if show_progress else None
        )
        if n_workers <= 1 or len(paths) <= 1:
            for p in paths:
                try:
                    out.append(_load_one_bundle(p))
                except Exception as e:
                    logger.error(f"Failed to load {p}: {e}")
                finally:
                    if pbar is not None:
                        pbar.update(1)
        else:
            with ProcessPoolExecutor(max_workers=n_workers) as ex:
                futs = {ex.submit(_load_one_bundle, p): p for p in paths}
                for fut in as_completed(futs):
                    try:
                        out.append(fut.result())
                    except Exception as e:
                        logger.error(f"Failed to load {futs[fut]}: {e}")
                    finally:
                        if pbar is not None:
                            pbar.update(1)
        if pbar is not None:
            pbar.close()
        return out


# ---------------------------------------------------------------------------
# Migration helper (#487 step 5)
# ---------------------------------------------------------------------------


def _migrate_one(args):
    """Worker entry point: open *src* (legacy dir or bundle), write
    *dst* as a bundle, optionally delete *src*, return the
    destination path together with a flat index row.

    Doing load+save (and optionally delete) in one worker call keeps
    each backtest's data in a single process — avoiding the cost of
    pickling fully-decoded Backtest objects back to the parent
    process. We also build the index row here, while the backtest is
    still in memory, so the parent never has to re-open the migrated
    bundles just to build ``index.parquet``.
    """
    src, dst, include_ohlcv, ohlcv_store, delete_source = args
    bt = _open_bundle(src) if is_bundle_file(src) else Backtest.open(src)
    out = str(_save_bundle(
        bt, dst,
        include_ohlcv=include_ohlcv,
        ohlcv_store=ohlcv_store,
    ))
    rel = os.path.basename(out)
    rows = _backtest_to_index_rows(bt, bundle_path=rel)
    # Drop the heavy backtest before returning so the worker process's
    # RSS can be reclaimed before it picks up the next task.
    del bt
    if delete_source and os.path.abspath(src) != os.path.abspath(out):
        import shutil
        if os.path.isdir(src):
            shutil.rmtree(src, ignore_errors=True)
        elif os.path.isfile(src):
            try:
                os.remove(src)
            except OSError:
                pass
    return out, rows


def migrate_backtests(
    src_dir: Union[str, Path],
    dst_dir: Union[str, Path],
    *,
    workers: Optional[int] = None,
    show_progress: bool = False,
    write_index: bool = True,
    include_ohlcv: bool = False,
    skip_existing: bool = True,
    delete_source: bool = False,
) -> int:
    """Rewrite a directory of legacy backtest folders (or existing
    ``.obtf`` bundles) as ``.obtf`` bundles in *dst_dir*.

    The migration is streamed: each backtest is loaded and re-saved
    inside a single worker process, so memory usage stays roughly
    constant regardless of how many backtests are being migrated.

    Args:
        src_dir: Source directory containing legacy backtest folders
            and/or ``.obtf`` bundles. Walked recursively.
        dst_dir: Destination directory. Created if it does not exist.
        workers: Number of parallel workers. ``None`` picks
            ``min(8, cpu_count)``. Pass ``1`` to force serial.
        show_progress: Display a progress bar.
        write_index: Write a sibling ``index.parquet`` summarising the
            destination bundles for fast filtering with
            :class:`BacktestIndex`.
        include_ohlcv: Include OHLCV data in the destination bundles.
        skip_existing: Skip backtests whose destination bundle already
            exists. Allows resuming an interrupted migration.
        delete_source: If True, delete each source directory / bundle
            **after** its destination bundle has been written
            successfully. The source is left intact when it is the
            same path as the destination. Use with care.

    Returns:
        Number of backtests migrated (excluding skipped ones).
    """
    src_dir = Path(src_dir)
    dst_dir = Path(dst_dir)
    dst_dir.mkdir(parents=True, exist_ok=True)

    # Discover sources: any *.obtf file or any directory shaped like
    # a legacy backtest (algorithm_id.json + runs/).
    sources: List[str] = []
    for root, dirs, files in os.walk(src_dir):
        for fname in files:
            if fname.endswith(BUNDLE_EXT):
                sources.append(os.path.join(root, fname))
        for dname in list(dirs):
            d = os.path.join(root, dname)
            # A backtest directory is identified by algorithm_id.json
            # plus at least one runs slot. v9.0 writes per-engine
            # slots (``vector_runs/`` / ``event_runs/``); legacy v8
            # layout used a single ``runs/`` directory.
            has_id = os.path.isfile(
                os.path.join(d, "algorithm_id.json")
            )
            has_runs = (
                os.path.isdir(os.path.join(d, "runs"))
                or os.path.isdir(os.path.join(d, "vector_runs"))
                or os.path.isdir(os.path.join(d, "event_runs"))
            )
            if has_id and has_runs:
                sources.append(d)
                # Don't descend into a recognised backtest dir.
                dirs.remove(dname)

    if not sources:
        return 0

    # Build (src, dst) pairs, optionally skipping ones that already
    # exist in dst_dir.
    ohlcv_store = (
        str(dst_dir / "ohlcv") if include_ohlcv else None
    )
    plan = []
    for src in sources:
        base = os.path.basename(os.path.normpath(src))
        if base.endswith(BUNDLE_EXT):
            base = base[: -len(BUNDLE_EXT)]
        dst = str(dst_dir / f"{base}{BUNDLE_EXT}")
        if skip_existing and os.path.isfile(dst):
            continue
        plan.append((src, dst, include_ohlcv, ohlcv_store, delete_source))

    if not plan:
        return 0

    n = len(plan)
    resolved_workers = min(_resolve_workers(workers), n)

    rows: List[dict] = []
    pbar = tqdm(
        total=n,
        desc="Migrating backtests",
        disable=not show_progress,
    )
    try:
        if resolved_workers > 1:
            # Bound in-flight tasks to ``resolved_workers`` so we don't
            # buffer the full plan inside the executor's feeder, and
            # consume results as they finish to keep memory flat.
            # Recycle workers (3.11+) so RSS stays bounded across long
            # migrations.
            import sys
            pool_kwargs = {"max_workers": resolved_workers}
            if sys.version_info >= (3, 11):
                pool_kwargs["max_tasks_per_child"] = 16
            plan_iter = iter(plan)
            with ProcessPoolExecutor(**pool_kwargs) as ex:
                inflight = {}
                for _ in range(resolved_workers):
                    try:
                        args = next(plan_iter)
                    except StopIteration:
                        break
                    inflight[ex.submit(_migrate_one, args)] = args

                while inflight:
                    done_set, _unused = wait(
                        inflight.keys(), return_when=FIRST_COMPLETED
                    )
                    for fut in done_set:
                        args = inflight.pop(fut)
                        try:
                            _out, new_rows = fut.result()
                            if write_index:
                                rows.extend(new_rows)
                        except Exception as e:
                            logger.error(
                                f"Failed to migrate {args[0]}: {e}"
                            )
                        finally:
                            pbar.update(1)
                        try:
                            nxt = next(plan_iter)
                        except StopIteration:
                            continue
                        inflight[ex.submit(_migrate_one, nxt)] = nxt
        else:
            for args in plan:
                try:
                    _out, new_rows = _migrate_one(args)
                    if write_index:
                        rows.extend(new_rows)
                except Exception as e:
                    logger.error(f"Failed to migrate {args[0]}: {e}")
                finally:
                    pbar.update(1)
    finally:
        pbar.close()

    if write_index and rows:
        import pandas as pd  # local import keeps top of module light
        df = pd.DataFrame(rows)
        df.to_parquet(
            Path(dst_dir) / "index.parquet",
            index=False,
            compression="zstd",
        )

    return n
