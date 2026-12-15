"""Shared layout and notebook sizing for named-window dashboards."""

from typing import Literal, Mapping

from finterion_charts import ChartCanvas, ChartSpec

from investing_algorithm_framework.domain import BacktestDateRange

from .._chart_data import BacktestSource


WindowCharts = Mapping[str, tuple[BacktestSource, BacktestDateRange]]
WindowLayout = Literal["single", "stack"]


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
