from __future__ import annotations

from typing import Any, Dict, Optional


def _clamp_score(x: float) -> float:
    return max(0.0, min(100.0, float(x)))


def calculate_five_cs(
    financials: Dict[str, Optional[float]],
    web_research: Optional[Dict[str, Any]] = None,
    bank_analysis: Optional[Dict[str, Any]] = None,
) -> Dict[str, float]:
    """
    Compute a simple Five Cs model (0-100 per C).

    - Character → legal/promoter reputation (web research)
    - Capacity → revenue/profit and cashflow stability
    - Capital → assets vs debt (net worth proxy)
    - Collateral → asset strength / coverage
    - Conditions → sector risk
    """
    revenue = financials.get("revenue")
    profit = financials.get("profit")
    debt = financials.get("debt")
    assets = financials.get("assets")

    legal_risk = float((web_research or {}).get("legal_risk", 0.4))
    sector_risk = float((web_research or {}).get("sector_risk", 0.4))
    promoter_rep = float((web_research or {}).get("promoter_reputation", 0.4))

    cashflow_stability = float((bank_analysis or {}).get("cashflow_stability", 0.5))

    # Character: lower legal risk and better promoter reputation -> higher score
    character = _clamp_score(100.0 * (1.0 - 0.65 * legal_risk - 0.35 * promoter_rep))

    # Capacity: profit margin and cashflow stability
    capacity = 55.0
    if revenue not in (None, 0) and profit is not None:
        margin = profit / revenue
        if margin < 0:
            capacity -= 25
        elif margin < 0.05:
            capacity -= 15
        elif margin < 0.15:
            capacity += 0
        elif margin < 0.25:
            capacity += 10
        else:
            capacity += 20
    capacity += (cashflow_stability - 0.5) * 30.0
    capacity = _clamp_score(capacity)

    # Capital: assets minus debt proxy
    capital = 55.0
    if assets is not None and debt is not None:
        if assets <= 0:
            capital -= 20
        else:
            leverage = debt / assets if assets else 10.0
            if leverage < 0.3:
                capital += 20
            elif leverage < 0.6:
                capital += 10
            elif leverage < 1.0:
                capital -= 5
            else:
                capital -= 20
    capital = _clamp_score(capital)

    # Collateral: asset coverage vs debt
    collateral = 55.0
    if assets is not None and debt not in (None, 0):
        coverage = assets / debt
        if coverage < 1.0:
            collateral -= 20
        elif coverage < 2.0:
            collateral -= 5
        elif coverage < 3.0:
            collateral += 10
        else:
            collateral += 20
    collateral = _clamp_score(collateral)

    # Conditions: sector risk (higher risk -> lower score)
    conditions = _clamp_score(100.0 * (1.0 - sector_risk))

    return {
        "character": character,
        "capacity": capacity,
        "capital": capital,
        "collateral": collateral,
        "conditions": conditions,
    }

