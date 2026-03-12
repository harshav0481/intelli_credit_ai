from __future__ import annotations

from typing import Optional


def format_currency(value: Optional[float], suffix: str = "") -> str:
    """
    Format a numeric value as a currency-like string for display.
    suffix: e.g. " (est.)" for estimated values.
    """
    if value is None:
        return "N/A"
    try:
        return f"{value:,.0f}{suffix}"
    except (TypeError, ValueError):
        return "N/A"


def format_currency_or_estimate(
    value: Optional[float],
    estimated: Optional[float] = None,
) -> str:
    """
    Display value or estimated value. Shows "N/A" only if both are None.
    """
    if value is not None:
        return format_currency(value)
    if estimated is not None:
        return format_currency(estimated, " (est.)")
    return "N/A"


def format_ratio(value: Optional[float]) -> str:
    """
    Format a ratio (e.g. 0.25) as a percentage string.
    """
    if value is None:
        return "N/A"
    try:
        return f"{value * 100:.1f}%"
    except (TypeError, ValueError):
        return "N/A"

