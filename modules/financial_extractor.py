from __future__ import annotations

import re
from typing import Any, Dict, List, Optional


_NUMBER_PATTERN = r"([-+]?\d[\d,\.]*)"


def merge_financials(
    *sources: Dict[str, Optional[float]],
) -> Dict[str, Optional[float]]:
    """
    Merge financials from multiple sources. First non-None value wins per key.
    """
    result: Dict[str, Optional[float]] = {
        "revenue": None,
        "profit": None,
        "debt": None,
        "assets": None,
    }
    for src in sources:
        for k in result:
            if result[k] is None and src.get(k) is not None:
                result[k] = src.get(k)
    return result


def _extract_value(label: str, text: str) -> Optional[float]:
    """
    Extract a numeric value following a given label using regex.
    """
    if not text:
        return None

    pattern = rf"{label}\s*[:\-]?\s*{_NUMBER_PATTERN}"
    match = re.search(pattern, text, flags=re.IGNORECASE)

    if not match:
        return None

    raw = match.group(1)

    # Safety check to avoid NoneType errors
    if raw is None:
        return None

    # Remove thousand separators
    cleaned = raw.replace(",", "").strip()

    try:
        return float(cleaned)
    except ValueError:
        return None


def extract_financials(text: str) -> Dict[str, Optional[float]]:
    """
    Extract core financial metrics from document text.

    Returns a dictionary with:
    - revenue
    - profit
    - debt
    - assets
    """
    revenue = _extract_value(r"Revenue|Total Revenue|Turnover", text)
    profit = _extract_value(r"Profit|Net Profit|Earnings", text)
    debt = _extract_value(r"Debt|Total Debt|Liabilities", text)
    assets = _extract_value(r"Assets|Total Assets", text)

    return {
        "revenue": revenue,
        "profit": profit,
        "debt": debt,
        "assets": assets,
    }


def extract_financials_unified(
    text: str,
    csv_financials: Optional[Dict[str, Any]] = None,
) -> Dict[str, Optional[float]]:
    """
    Extract financials from both unstructured text and structured CSV.
    Merges results; first non-None value per metric wins.
    """
    from_text = extract_financials(text)

    csv_dict: Dict[str, Optional[float]] = {}
    if csv_financials:
        for k in ["revenue", "profit", "debt", "assets"]:
            v = csv_financials.get(k)
            if v is not None:
                try:
                    csv_dict[k] = float(v)
                except (TypeError, ValueError):
                    csv_dict[k] = None
            else:
                csv_dict[k] = None

    return merge_financials(from_text, csv_dict)