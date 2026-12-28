"""Shared layout and notebook sizing for named-window dashboards."""

from typing import Callable, Iterable, Literal, Mapping

from finterion_charts import ChartCanvas, ChartSpec

from investing_algorithm_framework.domain import BacktestDateRange

from .._chart_data import BacktestSource, WindowRun


WindowCharts = Mapping[str, tuple[BacktestSource, BacktestDateRange]]
WindowLayout = Literal["single", "stack"]


def _window_view(
    runs: Iterable[WindowRun], title: str, chart_height: int | None,
    render: Callable[[list[WindowRun]], ChartSpec],
    *, height: int = 720,
) -> ChartSpec | ChartCanvas:
    """Group filtered runs before computing labels and benchmark ranges."""
    _validate_window_canvas("single", height, None)
    groups: dict[str, list[WindowRun]] = {}
    for item in runs:
        groups.setdefault(item[0], []).append(item)
    if len(groups) == 1:
        return render(next(iter(groups.values())))
    charts = {name: render(group) for name, group in groups.items()}
    return _WindowChartCanvas(
        title, charts, layout="single", height=height,
        chart_height=chart_height or 720,
    )


def _validate_window_canvas(layout: WindowLayout, height: int, chart_height: int | None):
    if layout not in ("single", "stack"):
        raise ValueError("layout must be single or stack.")
    if isinstance(height, bool) or not isinstance(height, int) or height <= 0:
        raise ValueError("height must be a positive integer in pixels.")
    if chart_height is not None:
        if (
            isinstance(chart_height, bool) or not isinstance(chart_height, int)
            or chart_height <= 0
        ):
            raise ValueError("chart_height must be a positive integer in pixels.")
        if layout != "stack":
            raise ValueError('chart_height requires layout="stack".')


class _WindowChartCanvas(ChartCanvas):
    def __init__(
        self, title: str, charts: Mapping[str, ChartSpec], *,
        height: int, chart_height: int, layout: WindowLayout,
    ):
        self._height = height
        stacked = layout == "stack"
        super().__init__(
            title, charts, layout="grid" if stacked else "single",
            columns=1 if stacked else 2, chart_height=chart_height,
            selector={"type": "checkboxes", "label": "Windows"} if stacked
            else {"type": "dropdown", "label": "Window"},
            selected=list(charts) if stacked else None, layout_toggle=False,
        )

    def display_in_jupyter(
        self, *, width: int | str = "100%", height: int | str | None = None,
        base: str | None = None, mode: Literal["inline", "url", "auto"] = "auto",
    ):
        return super().display_in_jupyter(
            width=width, height=self._height if height is None else height,
            base=base, mode=mode,
        )
