"""
Extract financial metrics from structured CSV files.

Auto-detects columns: revenue, profit, debt, assets, income, expense.
"""
from __future__ import annotations

from io import BytesIO
from typing import Any, Dict, Optional

import pandas as pd


# Column name patterns (lowercase) to financial metric
_REVENUE_PATTERNS = [
    "revenue", "total revenue", "turnover", "sales", "income", "total income",
    "gross revenue", "net revenue", "operating revenue",
]
_PROFIT_PATTERNS = [
    "profit", "net profit", "net income", "earnings", "ebit", "ebitda",
    "total profit", "operating profit", "pbt", "pat",
]
_DEBT_PATTERNS = [
    "debt", "total debt", "liabilities", "total liabilities", "borrowings",
    "long term debt", "short term debt", "loans",
]
_ASSETS_PATTERNS = [
    "assets", "total assets", "net assets", "fixed assets", "current assets",
]
_INCOME_PATTERNS = [
    "income", "revenue", "income amount", "total income",
]
_EXPENSE_PATTERNS = [
    "expense", "expenses", "total expense", "expenditure", "cost",
]


def _pick_column(df: pd.DataFrame, patterns: list[str]) -> Optional[str]:
    """Find first column whose name matches any pattern."""
    cols_lower = {c.lower().strip(): c for c in df.columns}
    for p in patterns:
        for col_lower, col_orig in cols_lower.items():
            if p in col_lower or col_lower in p:
                return col_orig
    return None


def _to_float(x: Any) -> Optional[float]:
    """Coerce to float with currency/format cleanup."""
    if x is None or (isinstance(x, float) and pd.isna(x)):
        return None
    if isinstance(x, (int, float)):
        return float(x)
    s = str(x).replace(",", "").replace("₹", "").replace("INR", "").strip()
    try:
        return float(s)
    except ValueError:
        return None


def _sum_or_last(series: pd.Series) -> Optional[float]:
    """Use sum for multiple rows, else last valid value."""
    if series.empty:
        return None
    vals = series.dropna()
    if vals.empty:
        return None
    # If single row or looks like totals, use last
    if len(vals) == 1:
        return float(vals.iloc[0])
    # For multiple rows, prefer sum (e.g. monthly -> annual)
    return float(vals.sum())


def extract_financials_from_csv(file_bytes: bytes, filename: str = "") -> Dict[str, Any]:
    """
    Extract financial metrics from CSV by auto-detecting financial columns.

    Returns dict with: revenue, profit, debt, assets, income, expense.
    Values are Optional[float] or None if not found.
    """
    result: Dict[str, Any] = {
        "revenue": None,
        "profit": None,
        "debt": None,
        "assets": None,
        "income": None,
        "expense": None,
        "source": "csv",
        "columns_matched": [],
    }

    try:
        df = pd.read_csv(BytesIO(file_bytes))
    except Exception:  # noqa: BLE001
        return result

    if df.empty:
        return result

    def _extract(col_name: Optional[str]) -> Optional[float]:
        if not col_name:
            return None
        if col_name not in result["columns_matched"]:
            result["columns_matched"].append(col_name)
        col = df[col_name]
        numeric = pd.to_numeric(col, errors="coerce")
        if numeric.notna().any():
            return _sum_or_last(numeric)
        return None

    rev_col = _pick_column(df, _REVENUE_PATTERNS)
    profit_col = _pick_column(df, _PROFIT_PATTERNS)
    debt_col = _pick_column(df, _DEBT_PATTERNS)
    assets_col = _pick_column(df, _ASSETS_PATTERNS)
    income_col = _pick_column(df, _INCOME_PATTERNS)
    expense_col = _pick_column(df, _EXPENSE_PATTERNS)

    result["revenue"] = _extract(rev_col)
    result["profit"] = _extract(profit_col)
    result["debt"] = _extract(debt_col)
    result["assets"] = _extract(assets_col)
    result["income"] = _extract(income_col)
    result["expense"] = _extract(expense_col)

    # Map income to revenue if revenue missing
    if result["revenue"] is None and result["income"] is not None:
        result["revenue"] = result["income"]

    # Map expense to derive profit if profit missing (income - expense)
    if result["profit"] is None and result["income"] is not None and result["expense"] is not None:
        result["profit"] = result["income"] - result["expense"]

    return result
