"""Display per-statistic coverage without inferring missing metadata."""

import math


def qualify_metric(
    formatted: str, coverage: dict | None, attribute: str,
) -> str:
    note = (coverage or {}).get(attribute)
    if not note:
        return formatted
    valid = note.get("valid_window_count")
    missing = note.get("missing_window_ids", [])
    count = f"{valid} of {valid + len(missing)} windows" \
        if valid is not None else "Incomplete window coverage"
    reason = note.get("reason", "unavailable")
    return f"{formatted} ({count}; {reason})"


def coverage_rows(summary) -> list[dict[str, str]]:
    coverage = getattr(summary, "statistic_coverage", None) or {}
    rows = []
    for attribute in coverage:
        value = getattr(summary, attribute, None)
        formatted = f"{value:.2f}" if isinstance(value, (int, float)) \
            and not isinstance(value, bool) and math.isfinite(value) \
            else "Unavailable"
        rows.append({
            "metric": attribute,
            "value": qualify_metric(formatted, coverage, attribute),
        })
    return rows
