from __future__ import annotations

from io import BytesIO
from typing import Any, Dict, Optional

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from utils.helpers import format_currency, format_ratio


# Shared table style (fix for previous _cellstyles bug)
COMMON_TABLE_STYLE = TableStyle(
    [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0B3A5B")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("BACKGROUND", (0, 1), (-1, -1), colors.whitesmoke),
    ]
)


def generate_credit_report_pdf(
    company_name: str,
    revenue: Optional[float],
    profit: Optional[float],
    debt: Optional[float],
    assets: Optional[float],
    risk_score: Optional[float],
    risk_level: Optional[str],
    decision: str,
    explanation: str,
) -> BytesIO:

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=25 * mm,
        rightMargin=25 * mm,
        topMargin=25 * mm,
        bottomMargin=25 * mm,
    )

    styles = getSampleStyleSheet()
    title_style = styles["Title"]
    heading_style = styles["Heading2"]
    normal_style = styles["BodyText"]

    elements = []

    elements.append(Paragraph("IntelliCredit AI – Credit Appraisal Report", title_style))
    elements.append(Spacer(1, 12))

    elements.append(Paragraph(f"Company: <b>{company_name}</b>", normal_style))
    elements.append(Spacer(1, 6))

    elements.append(Paragraph("Financial Summary", heading_style))

    data = [
        ["Metric", "Value"],
        ["Revenue", format_currency(revenue)],
        ["Profit", format_currency(profit)],
        ["Debt", format_currency(debt)],
        ["Assets", format_currency(assets)],
    ]

    table = Table(data, hAlign="LEFT", colWidths=[60 * mm, 80 * mm])
    table.setStyle(COMMON_TABLE_STYLE)
    elements.append(table)

    elements.append(Spacer(1, 18))
    elements.append(Paragraph("Risk Assessment", heading_style))

    risk_score_text = f"{risk_score:.0f}" if risk_score is not None else "N/A"
    risk_level_text = risk_level or "N/A"

    risk_data = [
        ["Metric", "Value"],
        ["Risk Score", risk_score_text],
        ["Risk Level", risk_level_text],
        ["Loan Decision", decision],
    ]

    risk_table = Table(risk_data, hAlign="LEFT", colWidths=[60 * mm, 80 * mm])
    risk_table.setStyle(COMMON_TABLE_STYLE)
    elements.append(risk_table)

    elements.append(Spacer(1, 18))
    elements.append(Paragraph("AI Risk Explanation", heading_style))

    explanation_style = ParagraphStyle(
        "Explanation",
        parent=normal_style,
        leading=14,
    )

    elements.append(Paragraph(explanation or "No explanation available.", explanation_style))

    doc.build(elements)
    buffer.seek(0)
    return buffer


def generate_cam_pdf(analysis: Dict[str, Any]) -> BytesIO:

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm,
    )

    styles = getSampleStyleSheet()
    title_style = styles["Title"]
    h_style = styles["Heading2"]
    normal = styles["BodyText"]

    def section(title: str) -> None:
        elements.append(Spacer(1, 12))
        elements.append(Paragraph(title, h_style))
        elements.append(Spacer(1, 6))

    company_name = analysis.get("company_name") or "N/A"
    financials = analysis.get("financials") or {}
    bank = analysis.get("bank_analysis") or {}
    intel = analysis.get("external_intelligence") or {}
    notes = analysis.get("inspection_notes") or ""
    five_cs = analysis.get("five_cs") or {}
    risk = analysis.get("risk") or {}
    decision = analysis.get("loan_recommendation") or {}

    elements = []

    elements.append(Paragraph("IntelliCredit AI – Credit Appraisal Memo (CAM)", title_style))
    elements.append(Spacer(1, 10))
    elements.append(Paragraph(f"Company: <b>{company_name}</b>", normal))

    # 1 Company Overview
    section("1. Company Overview")
    elements.append(
        Paragraph(
            intel.get("summary")
            or "Overview prepared from uploaded documents and external intelligence.",
            normal,
        )
    )

    # 2 Financial Analysis
    section("2. Financial Analysis")

    fin_table = Table(
        [
            ["Metric", "Value"],
            ["Revenue", format_currency(financials.get("revenue"))],
            ["Profit", format_currency(financials.get("profit"))],
            ["Debt", format_currency(financials.get("debt"))],
            ["Assets", format_currency(financials.get("assets"))],
        ],
        hAlign="LEFT",
        colWidths=[60 * mm, 90 * mm],
    )

    fin_table.setStyle(COMMON_TABLE_STYLE)
    elements.append(fin_table)

    # 3 Bank Statement Analysis
    section("3. Bank Statement Analysis")

    if bank:

        bank_table = Table(
            [
                ["Metric", "Value"],
                ["Monthly Inflow", format_currency(bank.get("monthly_inflow"))],
                ["Monthly Outflow", format_currency(bank.get("monthly_outflow"))],
                ["Cashflow Stability", f"{float(bank.get('cashflow_stability', 0.0)) * 100:.0f}%"],
                ["Average Balance", format_currency(bank.get("average_balance"))],
            ],
            hAlign="LEFT",
            colWidths=[60 * mm, 90 * mm],
        )

        bank_table.setStyle(COMMON_TABLE_STYLE)
        elements.append(bank_table)

    else:
        elements.append(Paragraph("Bank statement CSV not provided.", normal))

    # 4 External Intelligence
    section("4. External Intelligence")

    elements.append(
        Paragraph(
            f"Legal risk: <b>{float(intel.get('legal_risk', 0.0)):.2f}</b> | "
            f"Sector risk: <b>{float(intel.get('sector_risk', 0.0)):.2f}</b> | "
            f"Promoter reputation risk: <b>{float(intel.get('promoter_reputation', 0.0)):.2f}</b>",
            normal,
        )
    )

    elements.append(Spacer(1, 6))
    elements.append(
        Paragraph(
            intel.get("summary") or "No external intelligence summary available.",
            normal,
        )
    )

    # 5 Primary Inspection Notes
    section("5. Primary Inspection Notes")

    elements.append(
        Paragraph(
            notes if notes.strip() else "No primary inspection notes provided.",
            normal,
        )
    )

    # 5a AI Document Insights
    insights = analysis.get("ai_document_insights") or {}
    llm = analysis.get("llm_analysis") or {}
    if insights or llm:
        section("5a. AI Document Insights")
        elements.append(
            Paragraph(
                "<b>Document summary:</b> "
                + (insights.get("summary") or llm.get("financial_health", "N/A")),
                normal,
            )
        )
        elements.append(Spacer(1, 6))
        elements.append(
            Paragraph(
                "<b>Financial signals:</b> "
                + (insights.get("financial_signals") or "N/A"),
                normal,
            )
        )
        elements.append(Spacer(1, 6))
        elements.append(
            Paragraph(
                "<b>Legal indicators:</b> "
                + (insights.get("legal_indicators") or llm.get("legal_risk", "N/A")),
                normal,
            )
        )
        elements.append(Spacer(1, 6))
        elements.append(
            Paragraph(
                "<b>Operational issues:</b> "
                + (insights.get("operational_issues") or llm.get("operational_risk", "N/A")),
                normal,
            )
        )
        risks = insights.get("detected_risks") or llm.get("fraud_signals") or []
        if risks:
            elements.append(Spacer(1, 6))
            risk_text = "; ".join(str(r) for r in risks[:8] if r)
            elements.append(
                Paragraph("<b>Detected risks:</b> " + (risk_text or "None"), normal)
            )

    # 6 Five Cs
    section("6. Five Cs of Credit Evaluation")

    if five_cs:

        five_table = Table(
            [
                ["C", "Score (0-100)"],
                ["Character", f"{five_cs.get('character', 0.0):.0f}"],
                ["Capacity", f"{five_cs.get('capacity', 0.0):.0f}"],
                ["Capital", f"{five_cs.get('capital', 0.0):.0f}"],
                ["Collateral", f"{five_cs.get('collateral', 0.0):.0f}"],
                ["Conditions", f"{five_cs.get('conditions', 0.0):.0f}"],
            ],
            hAlign="LEFT",
            colWidths=[60 * mm, 90 * mm],
        )

        five_table.setStyle(COMMON_TABLE_STYLE)
        elements.append(five_table)

    else:
        elements.append(Paragraph("Five Cs scores unavailable.", normal))

    # 7 Risk Score
    section("7. Risk Score")

    elements.append(
        Paragraph(
            f"Final risk score: <b>{float(risk.get('risk_score', 0.0)):.0f}</b> | "
            f"Risk level: <b>{risk.get('risk_level', 'N/A')}</b>",
            normal,
        )
    )

    ew = risk.get("early_warnings") or []

    if ew:
        elements.append(Spacer(1, 6))
        elements.append(
            Paragraph("<b>Early warning signals:</b> " + "; ".join(ew), normal)
        )

    # 8 Loan Recommendation
    section("8. Loan Recommendation")

    elements.append(
        Paragraph(
            f"Decision: <b>{decision.get('loan_decision', 'N/A')}</b><br/>"
            f"Suggested amount: <b>{format_currency(decision.get('loan_amount'))}</b><br/>"
            f"Interest rate: <b>{decision.get('interest_rate', 'N/A')}</b>",
            normal,
        )
    )

    elements.append(Spacer(1, 6))
    elements.append(
        Paragraph(
            decision.get("decision_explanation") or "No explanation available.",
            normal,
        )
    )

    doc.build(elements)
    buffer.seek(0)
    return buffer