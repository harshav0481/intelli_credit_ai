from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from typing import Any, Dict, Optional, Tuple

import pandas as pd


def _pick_first_column(df: pd.DataFrame, candidates: list[str]) -> Optional[str]:
    lower_map = {c.lower().strip(): c for c in df.columns}
    for cand in candidates:
        if cand.lower() in lower_map:
            return lower_map[cand.lower()]
    return None


def _coerce_numeric(series: pd.Series) -> pd.Series:
    if series.dtype.kind in {"i", "u", "f"}:
        return series.astype(float)
    s = series.astype(str).str.replace(",", "", regex=False).str.strip()
    s = s.str.replace("₹", "", regex=False).str.replace("INR", "", regex=False)
    return pd.to_numeric(s, errors="coerce")


def _infer_amount_columns(df: pd.DataFrame) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    credit_col = _pick_first_column(df, ["credit", "cr", "deposit", "inflow"])
    debit_col = _pick_first_column(df, ["debit", "dr", "withdrawal", "outflow"])
    amount_col = _pick_first_column(df, ["amount", "txn amount", "transaction amount", "value"])
    return credit_col, debit_col, amount_col


def analyze_bank_statement(file: Any) -> Dict[str, Any]:
    """
    Analyze a structured bank statement CSV.

    Expected (common) columns:
    - Date (or Txn Date / Transaction Date)
    - Credit and Debit columns OR Amount with sign (+/-) and/or Type (CR/DR)
    - Balance (optional but recommended)
    """
    # Streamlit UploadedFile has .getvalue(); also accept bytes / file-like.
    if hasattr(file, "getvalue"):
        raw_bytes = file.getvalue()
    elif isinstance(file, (bytes, bytearray)):
        raw_bytes = bytes(file)
    else:
        raw_bytes = file.read()

    df = pd.read_csv(BytesIO(raw_bytes))
    if df.empty:
        return {
            "monthly_inflow": 0.0,
            "monthly_outflow": 0.0,
            "cashflow_stability": 0.0,
            "total_credits": 0.0,
            "total_debits": 0.0,
            "average_balance": None,
        }

    date_col = _pick_first_column(df, ["date", "txn date", "transaction date", "value date"])
    if date_col:
        df[date_col] = pd.to_datetime(df[date_col], errors="coerce", dayfirst=True)
    else:
        df["_date"] = pd.NaT
        date_col = "_date"

    credit_col, debit_col, amount_col = _infer_amount_columns(df)
    balance_col = _pick_first_column(df, ["balance", "closing balance", "running balance", "bal"])
    type_col = _pick_first_column(df, ["type", "dr/cr", "cr/dr", "transaction type"])

    credits = pd.Series([0.0] * len(df))
    debits = pd.Series([0.0] * len(df))

    if credit_col or debit_col:
        if credit_col:
            credits = _coerce_numeric(df[credit_col]).fillna(0.0)
        if debit_col:
            debits = _coerce_numeric(df[debit_col]).fillna(0.0)
    elif amount_col:
        amt = _coerce_numeric(df[amount_col]).fillna(0.0)
        if type_col:
            t = df[type_col].astype(str).str.upper()
            credits = amt.where(t.str.contains("CR|CREDIT|DEP"), 0.0)
            debits = amt.where(t.str.contains("DR|DEBIT|WDL|WITHDRAW"), 0.0)
            # If type parsing failed (all zeros), fall back to sign convention
            if float(credits.sum()) == 0.0 and float(debits.sum()) == 0.0:
                credits = amt.clip(lower=0.0)
                debits = (-amt).clip(lower=0.0)
        else:
            credits = amt.clip(lower=0.0)
            debits = (-amt).clip(lower=0.0)

    total_credits = float(credits.sum())
    total_debits = float(debits.sum())

    average_balance: Optional[float] = None
    if balance_col:
        bal = _coerce_numeric(df[balance_col])
        if bal.notna().any():
            average_balance = float(bal.mean(skipna=True))

    df["_month"] = df[date_col].dt.to_period("M").astype(str)
    monthly = (
        pd.DataFrame({"month": df["_month"], "credits": credits, "debits": debits})
        .groupby("month", dropna=False, as_index=False)
        .sum(numeric_only=True)
    )

    monthly_inflow = float(monthly["credits"].mean()) if not monthly.empty else 0.0
    monthly_outflow = float(monthly["debits"].mean()) if not monthly.empty else 0.0

    # Cashflow stability: 1.0 is stable, 0.0 is volatile (based on net cashflow variability)
    if len(monthly) >= 2:
        net = (monthly["credits"] - monthly["debits"]).astype(float)
        mean_abs = float(net.abs().mean()) or 1.0
        volatility = float(net.std(ddof=0)) / mean_abs
        cashflow_stability = float(max(0.0, min(1.0, 1.0 - volatility)))
    else:
        cashflow_stability = 0.5 if (total_credits + total_debits) > 0 else 0.0

    return {
        "monthly_inflow": monthly_inflow,
        "monthly_outflow": monthly_outflow,
        "cashflow_stability": cashflow_stability,
        "total_credits": total_credits,
        "total_debits": total_debits,
        "average_balance": average_balance,
    }

