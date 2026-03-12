from __future__ import annotations

import os
from typing import Any, Dict, Optional

import requests


def _clamp01(x: float) -> float:
    return max(0.0, min(1.0, float(x)))


def _score_from_flags(has_negative: bool, has_mixed: bool) -> float:
    if has_negative:
        return 0.8
    if has_mixed:
        return 0.5
    return 0.2


def _simulate_research(company_name: str) -> Dict[str, Any]:
    name = (company_name or "").lower()
    negative_flags = any(k in name for k in ["scam", "fraud", "default", "lawsuit", "litigation"])
    mixed_flags = any(k in name for k in ["finance", "realty", "mining", "crypto", "nbfc"])

    legal_risk = _score_from_flags(negative_flags, mixed_flags)
    sector_risk = 0.6 if mixed_flags else 0.35
    promoter_reputation = 0.75 if negative_flags else 0.35

    summary = (
        "No configured news API key was found, so this is a simulated secondary research summary. "
        "Provide an API key (for example `NEWS_API_KEY`) to enable live news-based scoring."
    )

    return {
        "legal_risk": legal_risk,
        "sector_risk": sector_risk,
        "promoter_reputation": promoter_reputation,
        "summary": summary,
        "sources": [],
        "mode": "simulated",
    }


def research_company(company_name: str) -> Dict[str, Any]:
    """
    Perform secondary web research for:
    - fraud
    - litigation
    - investigation
    - sector risk

    Uses NewsAPI if `NEWS_API_KEY` is available; otherwise returns simulated output.
    """
    api_key = os.getenv("NEWS_API_KEY")
    if not api_key:
        return _simulate_research(company_name)

    query = f'"{company_name}" (fraud OR litigation OR investigation OR scam OR enforcement OR lawsuit)'
    url = "https://newsapi.org/v2/everything"
    params = {
        "q": query,
        "language": "en",
        "pageSize": 10,
        "sortBy": "relevancy",
    }
    headers = {"X-Api-Key": api_key}

    try:
        resp = requests.get(url, params=params, headers=headers, timeout=10)
        resp.raise_for_status()
        payload: Dict[str, Any] = resp.json()
        articles = payload.get("articles", []) or []
    except Exception:  # noqa: BLE001
        return _simulate_research(company_name)

    titles = " ".join([(a.get("title") or "") for a in articles]).lower()
    descriptions = " ".join([(a.get("description") or "") for a in articles]).lower()
    blob = f"{titles} {descriptions}"

    negative_terms = ["fraud", "scam", "money laundering", "investigation", "raid", "enforcement", "litigation", "lawsuit"]
    hits = sum(1 for t in negative_terms if t in blob)
    legal_risk = _clamp01(hits / 6.0)

    sector_terms = ["real estate", "construction", "mining", "steel", "textile", "crypto", "nbfc", "microfinance"]
    sector_hits = sum(1 for t in sector_terms if t in blob)
    sector_risk = _clamp01(0.25 + (sector_hits / 10.0))

    promoter_reputation = _clamp01(0.2 + legal_risk * 0.7)

    sources = []
    for a in articles[:5]:
        sources.append(
            {
                "title": a.get("title"),
                "source": (a.get("source") or {}).get("name"),
                "publishedAt": a.get("publishedAt"),
                "url": a.get("url"),
            }
        )

    summary = (
        f"Found {len(articles)} related news results. "
        "Scores are heuristic and based on keyword signals; validate with primary checks."
    )

    return {
        "legal_risk": legal_risk,
        "sector_risk": sector_risk,
        "promoter_reputation": promoter_reputation,
        "summary": summary,
        "sources": sources,
        "mode": "newsapi",
    }

