"""
LLM-based document risk analyzer. Extracts structured risk insights from any document.

Set OPENAI_API_KEY in environment or .env for LLM mode. Falls back to rule-based extraction otherwise.

Output schema:
{
    "financial_health": "...",
    "legal_risk": "...",
    "fraud_signals": [],
    "operational_risk": "...",
    "management_issues": "...",
    "overall_risk_score": 0-100
}
"""
from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, List, Optional

from .document_chunker import chunk_text

# Optional OpenAI
_OPENAI_AVAILABLE = False
try:
    from openai import OpenAI
    _OPENAI_AVAILABLE = True
except ImportError:
    pass

ANALYSIS_SCHEMA = """
{
    "financial_health": "Brief assessment of financial health based on document content",
    "legal_risk": "Assessment of legal, litigation, or compliance risks",
    "fraud_signals": ["list of potential fraud indicators found, or empty if none"],
    "operational_risk": "Assessment of operational risks",
    "management_issues": "Assessment of management or governance issues",
    "overall_risk_score": 0-100
}
"""

SYSTEM_PROMPT = """You are a corporate credit risk analyst. Analyze the provided document and extract structured risk insights.

Return ONLY valid JSON matching this exact schema (no markdown, no extra text):
""" + ANALYSIS_SCHEMA + """

Rules:
- overall_risk_score: 0-100 (higher = riskier)
- fraud_signals: list of strings; empty [] if no fraud indicators
- Be concise but specific. Use document content when available.
"""


def analyze_document_with_llm(
    text: str,
    company_name: str = "",
    model: str = "gpt-4o-mini",
    max_chunks: int = 5,
) -> Dict[str, Any]:
    """
    Analyze document text using LLM. Falls back to rule-based extraction if no API key.
    """
    api_key = os.getenv("OPENAI_API_KEY")
    if _OPENAI_AVAILABLE and api_key:
        return _analyze_with_openai(text, company_name, model, max_chunks)
    return _analyze_rule_based(text)


def _analyze_with_openai(
    text: str,
    company_name: str,
    model: str,
    max_chunks: int,
) -> Dict[str, Any]:
    """Analyze using OpenAI API."""
    chunks = chunk_text(text, chunk_size=4000, overlap=400)[:max_chunks]
    combined = "\n\n---\n\n".join(chunks)

    if len(combined) > 12000:
        combined = combined[:12000] + "\n\n[Document truncated for analysis.]"

    kwargs: Dict[str, Any] = {"api_key": os.getenv("OPENAI_API_KEY")}
    if os.getenv("OPENAI_BASE_URL"):
        kwargs["base_url"] = os.getenv("OPENAI_BASE_URL")
    client = OpenAI(**kwargs)

    user_content = f"Company: {company_name or 'Unknown'}\n\nDocument excerpt:\n\n{combined}"
    try:
        resp = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_content},
            ],
            temperature=0.2,
        )
        raw = resp.choices[0].message.content or "{}"
        # Strip markdown code blocks if present
        if "```json" in raw:
            raw = raw.split("```json")[1].split("```")[0].strip()
        elif "```" in raw:
            raw = raw.split("```")[1].split("```")[0].strip()
        parsed = json.loads(raw)
        return _normalize_llm_output(parsed)
    except Exception:  # noqa: BLE001
        return _analyze_rule_based(text)


def _normalize_llm_output(parsed: Dict[str, Any]) -> Dict[str, Any]:
    """Ensure output matches expected schema."""
    score = parsed.get("overall_risk_score")
    if score is not None:
        try:
            parsed["overall_risk_score"] = max(0, min(100, float(score)))
        except (TypeError, ValueError):
            parsed["overall_risk_score"] = 50.0
    else:
        parsed["overall_risk_score"] = 50.0

    fraud = parsed.get("fraud_signals")
    if not isinstance(fraud, list):
        parsed["fraud_signals"] = []

    for key in ["financial_health", "legal_risk", "operational_risk", "management_issues"]:
        if parsed.get(key) is None:
            parsed[key] = "Not assessed."
        else:
            parsed[key] = str(parsed[key])[:500]

    return parsed


def _analyze_rule_based(text: str) -> Dict[str, Any]:
    """
    Rule-based fallback when no LLM API is available.
    Extracts signals from document text using regex and heuristics.
    """
    text_lower = (text or "").lower()
    fraud_signals: List[str] = []
    financial_health = "Insufficient document content for structured analysis."
    legal_risk = "Not assessed."
    operational_risk = "Not assessed."
    management_issues = "Not assessed."

    # Fraud indicators
    fraud_keywords = [
        "fraud", "scam", "money laundering", "embezzlement", "forgery",
        "fictitious", "fabricated", "inflated revenue", "understated debt",
        "investigation", "enforcement", "raid", "sebi", "cbi", "ed ",
    ]
    for kw in fraud_keywords:
        if kw in text_lower:
            fraud_signals.append(f"Document mentions '{kw}' - potential risk.")

    # Legal risk
    legal_keywords = ["litigation", "lawsuit", "court", "arbitration", "dispute", "legal notice"]
    legal_hits = sum(1 for t in legal_keywords if t in text_lower)
    if legal_hits >= 2:
        legal_risk = "Document indicates potential legal or litigation exposure."
    elif legal_hits >= 1:
        legal_risk = "Some legal mentions noted; review recommended."

    # Financial extraction (reuse patterns from financial_extractor)
    revenue = _extract_value(r"revenue|turnover|sales", text)
    profit = _extract_value(r"profit|net profit|earnings", text)
    debt = _extract_value(r"debt|liabilities", text)
    assets = _extract_value(r"assets|total assets", text)

    if any(v is not None for v in [revenue, profit, debt, assets]):
        parts = []
        if revenue is not None:
            parts.append(f"Revenue: {revenue:,.0f}")
        if profit is not None:
            parts.append(f"Profit: {profit:,.0f}")
        if debt is not None:
            parts.append(f"Debt: {debt:,.0f}")
        if assets is not None:
            parts.append(f"Assets: {assets:,.0f}")
        financial_health = "Extracted metrics: " + "; ".join(parts)

    # Operational risk
    op_keywords = ["strike", "labour", "capacity", "utilization", "delayed payment"]
    if any(t in text_lower for t in op_keywords):
        operational_risk = "Operational risk factors mentioned in document."

    # Overall score heuristic
    base = 50.0
    if len(fraud_signals) >= 2:
        base += 30
    elif len(fraud_signals) >= 1:
        base += 15
    if legal_hits >= 2:
        base += 20
    elif legal_hits >= 1:
        base += 10
    if profit is not None and profit < 0:
        base += 15
    if debt is not None and revenue is not None and revenue > 0 and (debt / revenue) > 1.5:
        base += 10
    overall_risk_score = max(0.0, min(100.0, base))

    return {
        "financial_health": financial_health,
        "legal_risk": legal_risk,
        "fraud_signals": fraud_signals[:10],
        "operational_risk": operational_risk,
        "management_issues": management_issues,
        "overall_risk_score": overall_risk_score,
    }


def _extract_value(label: str, text: str) -> Optional[float]:
    """Extract numeric value following a label."""
    pattern = rf"{label}\s*[:\-]?\s*([-+]?\d[\d,\.]*)"
    match = re.search(pattern, text, flags=re.IGNORECASE)
    if not match:
        return None
    raw = match.group(1).replace(",", "").strip()
    try:
        return float(raw)
    except ValueError:
        return None
