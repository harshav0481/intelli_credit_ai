from __future__ import annotations

import re
from typing import Any, Dict, Optional, Tuple


def _safe_ratio(numerator: Optional[float], denominator: Optional[float]) -> Optional[float]:
    if numerator is None or denominator in (None, 0):
        return None
    return numerator / denominator


def compute_risk_score(
    revenue: Optional[float],
    profit: Optional[float],
    debt: Optional[float],
    assets: Optional[float],
) -> Dict[str, Optional[float]]:
    """
    Compute a credit risk score from 0–100 and return key metrics.

    Heuristic:
    - Start from a neutral base score.
    - Penalize high debt-to-revenue.
    - Reward higher profit margins.
    - Reward stronger asset coverage relative to debt.
    """
    base_score = 60.0

    debt_to_revenue = _safe_ratio(debt, revenue)
    profit_margin = _safe_ratio(profit, revenue)
    asset_coverage = _safe_ratio(assets, debt if debt not in (None, 0) else assets)

    score = base_score

    # Debt to revenue: the higher the ratio, the riskier.
    if debt_to_revenue is not None:
        if debt_to_revenue < 0.5:
            score += 15
        elif debt_to_revenue < 1.0:
            score += 5
        elif debt_to_revenue < 2.0:
            score -= 10
        else:
            score -= 20

    # Profit margin: the higher, the better.
    if profit_margin is not None:
        if profit_margin < 0.05:
            score -= 15
        elif profit_margin < 0.15:
            score -= 5
        elif profit_margin < 0.25:
            score += 5
        else:
            score += 15

    # Asset coverage: assets relative to obligations.
    if asset_coverage is not None:
        if asset_coverage < 1.0:
            score -= 15
        elif asset_coverage < 2.0:
            score -= 5
        elif asset_coverage < 3.0:
            score += 5
        else:
            score += 10

    # Clamp score to 0–100
    score = max(0.0, min(100.0, score))
    risk_level = classify_risk_level(score)

    return {
        "risk_score": score,
        "risk_level": risk_level,
        "debt_to_revenue_ratio": debt_to_revenue,
        "profit_margin": profit_margin,
        "asset_coverage": asset_coverage,
    }


def classify_risk_level(score: float) -> str:
    """
    Map a numeric score to a discrete risk band.
    """
    if score > 70:
        return "LOW RISK"
    if 40 <= score <= 70:
        return "MEDIUM RISK"
    return "HIGH RISK"


def _notes_risk_adjustment(inspection_notes: str) -> Tuple[float, list[str]]:
    """
    Map primary notes to a small additive risk adjustment.
    Negative signals increase risk (lower score); positive decrease risk.
    """
    notes = (inspection_notes or "").lower()
    if not notes.strip():
        return 0.0, []

    flags: list[str] = []
    delta = 0.0

    # Negative signals
    if re.search(r"\b(40\s*%|40\s*percent)\b", notes) and "capacity" in notes:
        delta -= 8.0
        flags.append("Low utilization mentioned in inspection notes.")
    if "low utilization" in notes or "underutil" in notes:
        delta -= 6.0
        flags.append("Low factory utilization noted.")
    if "delayed" in notes and "payment" in notes:
        delta -= 6.0
        flags.append("Delayed payments noted.")
    if "labour" in notes and ("issue" in notes or "strike" in notes):
        delta -= 4.0
        flags.append("Operational disruption risk noted.")

    # Positive signals
    if "order book strong" in notes or "strong demand" in notes:
        delta += 3.0
        flags.append("Positive demand signal from primary notes.")
    if "modern" in notes and ("machinery" in notes or "equipment" in notes):
        delta += 2.0
        flags.append("Positive capex/asset quality signal from primary notes.")

    return delta, flags


def detect_early_warning_signals(
    financials: Dict[str, Optional[float]],
    web_research: Optional[Dict[str, Any]] = None,
    inspection_notes: str = "",
) -> list[str]:
    alerts: list[str] = []
    revenue = financials.get("revenue")
    profit = financials.get("profit")
    debt = financials.get("debt")
    assets = financials.get("assets")

    dtr = _safe_ratio(debt, revenue)
    if dtr is not None and dtr > 1.5:
        alerts.append("High debt ratio (Debt/Revenue > 1.5).")
    if profit is not None and profit < 0:
        alerts.append("Negative profit reported.")

    legal_risk = float((web_research or {}).get("legal_risk", 0.0))
    if legal_risk >= 0.65:
        alerts.append("Potential legal disputes / litigation risk flagged by external intelligence.")

    notes = (inspection_notes or "").lower()
    if "40" in notes and ("capacity" in notes or "util" in notes):
        alerts.append("Low factory utilization mentioned in inspection notes.")
    if "low utilization" in notes or "underutil" in notes:
        alerts.append("Low factory utilization mentioned in inspection notes.")

    # Asset stress proxy
    if assets is not None and debt is not None and assets > 0 and (debt / assets) > 1.0:
        alerts.append("Debt exceeds assets (high leverage).")

    return alerts


def compute_enhanced_risk(
    financials: Dict[str, Optional[float]],
    bank_analysis: Optional[Dict[str, Any]] = None,
    web_research: Optional[Dict[str, Any]] = None,
    five_cs: Optional[Dict[str, float]] = None,
    inspection_notes: str = "",
) -> Dict[str, Any]:
    """
    Enhanced risk engine combining:
    - financial score
    - bank analysis
    - web research
    - Five Cs
    - primary inspection notes
    """
    revenue = financials.get("revenue")
    profit = financials.get("profit")
    debt = financials.get("debt")
    assets = financials.get("assets")

    base = compute_risk_score(revenue, profit, debt, assets)
    score = float(base.get("risk_score") or 0.0)
    breakdown: list[str] = ["Base financial risk score computed from extracted financials."]

    # Bank impact
    if bank_analysis:
        stability = float(bank_analysis.get("cashflow_stability", 0.5))
        if stability >= 0.7:
            score += 4.0
            breakdown.append("Bank cashflows appear stable (positive adjustment).")
        elif stability <= 0.35:
            score -= 8.0
            breakdown.append("Bank cashflows appear volatile (negative adjustment).")

    # External intelligence impact
    if web_research:
        legal_risk = float(web_research.get("legal_risk", 0.4))
        sector_risk = float(web_research.get("sector_risk", 0.4))
        if legal_risk >= 0.65:
            score -= 12.0
            breakdown.append("External intelligence indicates elevated legal risk (negative adjustment).")
        elif legal_risk <= 0.25:
            score += 2.0
            breakdown.append("External intelligence indicates low legal risk (small positive adjustment).")

        if sector_risk >= 0.65:
            score -= 6.0
            breakdown.append("Sector risk is elevated (negative adjustment).")
        elif sector_risk <= 0.35:
            score += 2.0
            breakdown.append("Sector risk is relatively low (small positive adjustment).")

    # Five Cs impact: average of Cs nudges score
    if five_cs:
        avg_c = sum(float(v) for v in five_cs.values()) / max(1, len(five_cs))
        # Map avg 0-100 to [-6,+6] around 60 baseline
        score += (avg_c - 60.0) / 10.0
        breakdown.append("Five Cs evaluation incorporated into score.")

    # Primary notes impact
    notes_delta, notes_flags = _notes_risk_adjustment(inspection_notes)
    if notes_delta != 0.0:
        score += notes_delta
        breakdown.extend(notes_flags or ["Primary inspection notes incorporated."])

    score = max(0.0, min(100.0, score))
    risk_level = classify_risk_level(score)

    alerts = detect_early_warning_signals(financials, web_research=web_research, inspection_notes=inspection_notes)

    return {
        **base,
        "risk_score": score,
        "risk_level": risk_level,
        "breakdown": breakdown,
        "early_warnings": alerts,
    }

