"""
Loan decision engine. Always returns loan_decision, loan_amount, interest_rate, decision_explanation.

Fallback loan sizing when revenue missing:
  loan_amount = min(revenue * 0.25, assets * 0.2, avg_cashflow * 6)
"""
from __future__ import annotations

from typing import Any, Dict, Optional


def _to_float(x: Any, default: float = 0.0) -> float:
    try:
        return float(x)
    except Exception:  # noqa: BLE001
        return default


def _compute_fallback_loan_amount(
    financials: Dict[str, Any],
    bank_analysis: Dict[str, Any],
) -> tuple[float, str]:
    """
    Fallback loan sizing when revenue is missing or zero.
    loan_amount = min(revenue * 0.25, assets * 0.2, avg_cashflow * 6)

    Returns (amount, explanation_suffix).
    """
    revenue = _to_float(financials.get("revenue"), 0.0)
    assets = _to_float(financials.get("assets"), 0.0)
    monthly_inflow = _to_float(bank_analysis.get("monthly_inflow"), 0.0)
    monthly_outflow = _to_float(bank_analysis.get("monthly_outflow"), 0.0)
    avg_cashflow = max(0.0, monthly_inflow - monthly_outflow)
    if monthly_inflow > 0 and monthly_outflow == 0:
        avg_cashflow = monthly_inflow

    candidates: list[tuple[float, str]] = []
    if revenue > 0:
        candidates.append((revenue * 0.25, "revenue × 0.25"))
    if assets > 0:
        candidates.append((assets * 0.2, "assets × 0.2"))
    if avg_cashflow > 0:
        candidates.append((avg_cashflow * 6, "avg_cashflow × 6 months"))

    if not candidates:
        return 0.0, "No revenue, assets, or cashflow data available for sizing."

    amount = min(c[0] for c in candidates)
    sources = "; ".join(c[1] for c in candidates if c[0] == amount or abs(c[0] - amount) < 1)
    return amount, f"Fallback sizing from: {sources}."


def make_loan_decision(
    risk_score: float,
    risk_level: str,
    financials: Optional[Dict[str, Any]] = None,
    web_research: Optional[Dict[str, Any]] = None,
    bank_analysis: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Produce loan_decision, loan_amount, interest_rate, decision_explanation.
    Always returns all four fields. Uses fallback loan sizing when revenue is missing.
    """
    financials = financials or {}
    web_research = web_research or {}
    bank_analysis = bank_analysis or {}

    revenue = _to_float(financials.get("revenue"), 0.0)
    assets = _to_float(financials.get("assets"), 0.0)
    legal_risk = _to_float(web_research.get("legal_risk"), 0.4)
    sector_risk = _to_float(web_research.get("sector_risk"), 0.4)
    cashflow_stability = _to_float(bank_analysis.get("cashflow_stability"), 0.5)

    explanation_parts: list[str] = []

    # Hard rules
    if legal_risk >= 0.75:
        fallback_amt, fallback_exp = _compute_fallback_loan_amount(financials, bank_analysis)
        return {
            "loan_decision": "REJECT",
            "loan_amount": 0.0,
            "interest_rate": 22.0,
            "decision_explanation": "Rejected due to high legal/litigation risk signals from external intelligence. "
            + (fallback_exp if fallback_amt > 0 else ""),
        }

    # Base decision by risk band
    band = (risk_level or "").upper()
    if band == "LOW RISK":
        decision = "APPROVE"
        base_rate = 12.0
    elif band == "MEDIUM RISK":
        decision = "MANUAL_REVIEW"
        base_rate = 16.0
    else:
        decision = "REJECT"
        base_rate = 22.0

    # Interest rate adjustments
    rate = base_rate
    if sector_risk >= 0.65:
        rate += 2.0
        explanation_parts.append("Sector risk is elevated; pricing adjusted upward.")
    if cashflow_stability < 0.35:
        rate += 2.0
        explanation_parts.append("Cashflow stability is weak; pricing adjusted upward.")
    if risk_score < 40:
        rate += 1.5
        explanation_parts.append("Overall risk score is low; pricing adjusted upward.")

    # Loan amount: primary (revenue-based) or fallback
    if revenue > 0:
        share = 0.15 if decision == "APPROVE" else 0.08
        if cashflow_stability < 0.35:
            share *= 0.6
        suggested_amount = revenue * share
        explanation_parts.append("Loan amount based on revenue share.")
    else:
        suggested_amount, fallback_exp = _compute_fallback_loan_amount(financials, bank_analysis)
        explanation_parts.append(fallback_exp)

    # If medium risk but external signals are clean, allow conditional approve
    if decision == "MANUAL_REVIEW" and legal_risk < 0.35 and sector_risk < 0.55 and risk_score >= 55:
        decision = "APPROVE_WITH_CONDITIONS"
        explanation_parts.append("External intelligence is relatively clean; approve with conditions and monitoring.")

    if decision == "REJECT" and legal_risk < 0.6 and risk_score >= 45:
        explanation_parts.append("Rejected primarily due to model risk band; consider manual review if new data arrives.")

    # Always provide interest rate (even for rejected - indicative)
    final_rate = float(rate) if decision != "REJECT" else 22.0
    if decision == "REJECT":
        final_rate = 22.0

    return {
        "loan_decision": decision,
        "loan_amount": float(max(0.0, suggested_amount)),
        "interest_rate": final_rate,
        "decision_explanation": " ".join(explanation_parts) or "Decision based on combined risk score and intelligence signals.",
    }
