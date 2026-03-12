from __future__ import annotations

from typing import Dict, Optional

from .risk_engine import compute_risk_score


def analyze_company_risk(financials: Dict[str, Optional[float]]) -> Dict[str, object]:
    """
    Perform an AI-style qualitative analysis on top of numeric risk metrics.

    Consumes a dict with keys:
    - revenue
    - profit
    - debt
    - assets

    Returns a dict containing:
    - risk_score
    - risk_level
    - debt_to_revenue_ratio
    - profit_margin
    - asset_coverage
    - explanation
    """
    revenue = financials.get("revenue")
    profit = financials.get("profit")
    debt = financials.get("debt")
    assets = financials.get("assets")

    metrics = compute_risk_score(revenue, profit, debt, assets)

    explanation_parts: list[str] = []

    dtr = metrics.get("debt_to_revenue_ratio")
    if dtr is not None:
        if dtr < 0.5:
            explanation_parts.append(
                "Debt levels are low relative to revenue, indicating conservative leverage."
            )
        elif dtr < 1.0:
            explanation_parts.append(
                "Debt is moderate compared to revenue and appears manageable."
            )
        elif dtr < 2.0:
            explanation_parts.append(
                "Debt is elevated relative to revenue; the company is somewhat leveraged."
            )
        else:
            explanation_parts.append(
                "Debt is very high relative to revenue, signaling significant leverage risk."
            )

    pm = metrics.get("profit_margin")
    if pm is not None:
        if pm < 0.05:
            explanation_parts.append(
                "Profit margins are thin, leaving limited buffer against downturns."
            )
        elif pm < 0.15:
            explanation_parts.append(
                "Profitability is acceptable but not robust."
            )
        elif pm < 0.25:
            explanation_parts.append(
                "Profit margins are healthy and support ongoing operations."
            )
        else:
            explanation_parts.append(
                "Profit margins are very strong, providing a solid cushion against shocks."
            )

    ac = metrics.get("asset_coverage")
    if ac is not None:
        if ac < 1.0:
            explanation_parts.append(
                "Assets do not fully cover obligations, increasing downside risk."
            )
        elif ac < 2.0:
            explanation_parts.append(
                "Assets moderately cover obligations, but coverage could be stronger."
            )
        elif ac < 3.0:
            explanation_parts.append(
                "Assets comfortably cover obligations, supporting credit strength."
            )
        else:
            explanation_parts.append(
                "Assets significantly exceed obligations, providing strong collateral backing."
            )

    if not explanation_parts:
        explanation_parts.append(
            "Insufficient detailed financial metrics were available; the risk score is based on partial information."
        )

    explanation = " ".join(explanation_parts)
    metrics["explanation"] = explanation

    return metrics

