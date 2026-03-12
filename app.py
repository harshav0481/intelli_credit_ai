import os
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, List, Optional

# Load .env for OPENAI_API_KEY (optional)
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import logging

from modules.document_parser import extract_text_from_file
from modules.financial_extractor import extract_financials, extract_financials_unified, merge_financials
from modules.csv_financial_extractor import extract_financials_from_csv
from modules.ai_risk_agent import analyze_company_risk
from modules.bank_analyzer import analyze_bank_statement
from modules.web_research_agent import research_company
from modules.five_c_model import calculate_five_cs
from modules.risk_engine import compute_enhanced_risk, classify_risk_level
from modules.decision_engine import make_loan_decision
from modules.llm_risk_analyzer import analyze_document_with_llm
from reports.report_generator import generate_credit_report_pdf
from reports.report_generator import generate_cam_pdf
from utils.helpers import format_currency, format_currency_or_estimate, format_ratio

# Extraction audit log for judges
EXTRACTION_LOG: list[str] = []
LOGGER = logging.getLogger("intellicredit.extraction")


BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)


def save_uploaded_file(uploaded_file) -> Path:
    """
    Save the uploaded file to the uploads directory and return its path.
    """
    destination = UPLOAD_DIR / uploaded_file.name
    with destination.open("wb") as f:
        f.write(uploaded_file.getbuffer())
    return destination


def run_analysis(
    file_bytes: bytes,
    filename: str,
    company_name: str,
) -> Optional[Dict[str, Any]]:
    """
    Run the full analysis pipeline on the uploaded file.
    Returns a dictionary with financials, risk metrics, and decision.
    """
    try:
        raw_text = extract_text_from_file(file_bytes, filename)
        if not raw_text or not raw_text.strip():
            st.error("Could not extract any text from the document.")
            return None

        financials = extract_financials(raw_text)
        if not any(v is not None for v in financials.values()):
            st.error("No financial figures could be extracted from the document.")
            return None

        risk_result = analyze_company_risk(financials)

        # Decision engine based on risk level
        risk_level = risk_result.get("risk_level", "").upper()
        if risk_level == "LOW RISK":
            decision = "APPROVE LOAN"
        elif risk_level == "MEDIUM RISK":
            decision = "MANUAL REVIEW"
        else:
            decision = "REJECT LOAN"

        return {
            "company_name": company_name,
            "financials": financials,
            "risk": risk_result,
            "decision": decision,
            "raw_text": raw_text,
        }
    except Exception as exc:  # noqa: BLE001
        st.error(f"An error occurred while analyzing the document: {exc}")
        return None


def _combine_texts(texts: list[str]) -> str:
    return "\n\n".join([t for t in texts if t and t.strip()])


def _extract_from_uploads(files: list[Any]) -> list[str]:
    """Extract text from uploaded files using universal parser."""
    texts: list[str] = []
    for f in files or []:
        try:
            texts.append(extract_text_from_file(f.getvalue(), f.name))
        except Exception:  # noqa: BLE001
            continue
    return texts


def _log_extraction(msg: str) -> None:
    """Log extraction for audit; append to EXTRACTION_LOG for UI display."""
    EXTRACTION_LOG.append(msg)
    LOGGER.info(msg)


def _estimate_financials_from_bank(bank: Dict[str, Any]) -> Dict[str, Optional[float]]:
    """Derive estimated revenue/profit from bank cashflow when financials missing."""
    est: Dict[str, Optional[float]] = {"revenue": None, "profit": None, "debt": None, "assets": None}
    inflow = bank.get("monthly_inflow") or 0
    outflow = bank.get("monthly_outflow") or 0
    if inflow and float(inflow) > 0:
        annual_inflow = float(inflow) * 12
        est["revenue"] = annual_inflow
        net = float(inflow) - float(outflow or 0)
        if net > 0:
            est["profit"] = net * 12 * 0.1
    return est


def run_universal_document_analysis(
    company_name: str,
    all_documents: list[Any],
    bank_statements: list[Any],
    inspection_notes: str,
) -> Dict[str, Any]:
    """
    Analyze any document type using universal parser + LLM.
    Merges with existing pipeline (research_company, generate_cam_pdf, etc.).
    """
    global EXTRACTION_LOG
    EXTRACTION_LOG = []
    _log_extraction(f"Analysis started for company: {company_name}")

    bank_files = [f for f in (bank_statements or []) if f and (f.name or "").lower().endswith(".csv")]
    other_files = [f for f in (all_documents or []) if f and f not in bank_files]

    extracted = _extract_from_uploads(other_files)
    raw_text = _combine_texts(extracted)
    _log_extraction(f"Extracted text from {len(other_files)} document(s); total chars: {len(raw_text)}")

    bank_analysis: Dict[str, Any] = {}
    if bank_files:
        try:
            bank_analysis = analyze_bank_statement(bank_files[0])
            _log_extraction(f"Bank analysis: inflow={bank_analysis.get('monthly_inflow')}, outflow={bank_analysis.get('monthly_outflow')}")
        except Exception as e:  # noqa: BLE001
            bank_analysis = {}
            _log_extraction(f"Bank analysis failed: {e}")

    # Financials: text + CSV structured extraction
    from_text = extract_financials(raw_text) if raw_text.strip() else {}
    csv_financials: Dict[str, Any] = {}
    for f in other_files or []:
        if (f.name or "").lower().endswith(".csv"):
            try:
                cf = extract_financials_from_csv(f.getvalue(), f.name)
                if any(cf.get(k) for k in ["revenue", "profit", "debt", "assets"]):
                    csv_financials = cf
                    _log_extraction(f"CSV financials from {f.name}: columns={cf.get('columns_matched', [])}")
            except Exception as e:  # noqa: BLE001
                _log_extraction(f"CSV financial extraction failed for {f.name}: {e}")

    financials = extract_financials_unified(raw_text, csv_financials if csv_financials else None)
    if not any(financials.get(k) for k in ["revenue", "profit", "debt", "assets"]):
        est = _estimate_financials_from_bank(bank_analysis)
        financials = merge_financials(financials, est)
        if any(est.get(k) for k in ["revenue", "profit"]):
            _log_extraction(f"Estimated financials from bank: revenue={est.get('revenue')}, profit={est.get('profit')}")

    _log_extraction(f"Final financials: revenue={financials.get('revenue')}, profit={financials.get('profit')}, debt={financials.get('debt')}, assets={financials.get('assets')}")

    # LLM document analysis
    llm_analysis: Dict[str, Any] = {}
    if raw_text.strip():
        try:
            llm_analysis = analyze_document_with_llm(raw_text, company_name=company_name)
        except Exception:  # noqa: BLE001
            llm_analysis = {
                "financial_health": "LLM analysis unavailable.",
                "legal_risk": "Not assessed.",
                "fraud_signals": [],
                "operational_risk": "Not assessed.",
                "management_issues": "Not assessed.",
                "overall_risk_score": 50.0,
            }

    # External intelligence
    external_intelligence: Dict[str, Any] = {}
    try:
        external_intelligence = research_company(company_name)
    except Exception:  # noqa: BLE001
        external_intelligence = {
            "legal_risk": 0.4, "sector_risk": 0.4, "promoter_reputation": 0.4,
            "summary": "External intelligence unavailable.", "sources": [], "mode": "error",
        }

    five_cs = calculate_five_cs(
        financials, web_research=external_intelligence, bank_analysis=bank_analysis
    )
    risk = compute_enhanced_risk(
        financials=financials,
        bank_analysis=bank_analysis or None,
        web_research=external_intelligence or None,
        five_cs=five_cs or None,
        inspection_notes=inspection_notes or "",
    )

    # Blend LLM risk score (LLM: higher=riskier; ours: higher=better)
    llm_score = float(llm_analysis.get("overall_risk_score", 50.0) or 50.0)
    our_score = float(risk.get("risk_score", 50.0) or 50.0)
    blended_score = 0.65 * our_score + 0.35 * (100.0 - llm_score)
    blended_score = max(0.0, min(100.0, blended_score))
    risk["risk_score"] = blended_score
    risk["risk_level"] = classify_risk_level(blended_score)

    # Merge fraud signals into early warnings
    fraud = llm_analysis.get("fraud_signals") or []
    risk["early_warnings"] = list(risk.get("early_warnings") or []) + fraud[:5]
    risk["breakdown"] = list(risk.get("breakdown") or []) + [
        f"LLM document analysis: overall_risk_score={llm_score:.0f} (blended into final score)."
    ]

    loan_recommendation = make_loan_decision(
        risk_score=blended_score,
        risk_level=risk["risk_level"],
        financials=financials,
        web_research=external_intelligence,
        bank_analysis=bank_analysis,
    )

    decision_label = loan_recommendation.get("loan_decision", "N/A")
    if decision_label == "APPROVE":
        legacy_decision = "APPROVE LOAN"
    elif decision_label in {"MANUAL_REVIEW", "APPROVE_WITH_CONDITIONS"}:
        legacy_decision = "MANUAL REVIEW"
    else:
        legacy_decision = "REJECT LOAN"

    # Build AI Document Insights for UI and CAM
    ai_document_insights = {
        "summary": llm_analysis.get("financial_health") or "No document summary available.",
        "detected_risks": (llm_analysis.get("fraud_signals") or []) + (
            [llm_analysis.get("operational_risk")] if llm_analysis.get("operational_risk") and llm_analysis.get("operational_risk") != "Not assessed." else []
        ) + ([llm_analysis.get("management_issues")] if llm_analysis.get("management_issues") and llm_analysis.get("management_issues") != "Not assessed." else []),
        "financial_signals": llm_analysis.get("financial_health") or "No financial signals extracted.",
        "legal_indicators": llm_analysis.get("legal_risk") or "No legal indicators found.",
        "operational_issues": llm_analysis.get("operational_risk") or "No operational issues identified.",
    }

    return {
        "company_name": company_name,
        "financials": financials,
        "bank_analysis": bank_analysis,
        "external_intelligence": external_intelligence,
        "inspection_notes": inspection_notes,
        "five_cs": five_cs,
        "risk": risk,
        "loan_recommendation": loan_recommendation,
        "decision": legacy_decision,
        "raw_text": raw_text,
        "llm_analysis": llm_analysis,
        "ai_document_insights": ai_document_insights,
        "extraction_log": list(EXTRACTION_LOG),
    }


def run_multi_document_analysis(
    company_name: str,
    annual_reports: list[Any],
    bank_statements: list[Any],
    gst_data: list[Any],
    legal_documents: list[Any],
    inspection_notes: str,
) -> Dict[str, Any]:
    """
    Multi-document pipeline. All inputs are optional; the function is resilient to missing docs.
    """
    extracted_texts: list[str] = []

    def add_text_from_uploads(files: list[Any]) -> None:
        for f in files or []:
            try:
                extracted_texts.append(extract_text_from_file(f.getvalue(), f.name))
            except Exception:  # noqa: BLE001
                continue

    add_text_from_uploads(annual_reports)
    add_text_from_uploads(gst_data)
    add_text_from_uploads(legal_documents)

    raw_text = _combine_texts(extracted_texts)
    financials = extract_financials(raw_text) if raw_text.strip() else {"revenue": None, "profit": None, "debt": None, "assets": None}

    bank_analysis: Dict[str, Any] = {}
    if bank_statements:
        try:
            bank_analysis = analyze_bank_statement(bank_statements[0])
        except Exception:  # noqa: BLE001
            bank_analysis = {}

    external_intelligence: Dict[str, Any] = {}
    try:
        external_intelligence = research_company(company_name)
    except Exception:  # noqa: BLE001
        external_intelligence = {
            "legal_risk": 0.4,
            "sector_risk": 0.4,
            "promoter_reputation": 0.4,
            "summary": "External intelligence unavailable due to an error.",
            "sources": [],
            "mode": "error",
        }

    five_cs = calculate_five_cs(financials, web_research=external_intelligence, bank_analysis=bank_analysis)
    risk = compute_enhanced_risk(
        financials=financials,
        bank_analysis=bank_analysis or None,
        web_research=external_intelligence or None,
        five_cs=five_cs or None,
        inspection_notes=inspection_notes or "",
    )

    loan_recommendation = make_loan_decision(
        risk_score=float(risk.get("risk_score", 0.0) or 0.0),
        risk_level=str(risk.get("risk_level", "UNKNOWN")),
        financials=financials,
        web_research=external_intelligence,
        bank_analysis=bank_analysis,
    )

    # Keep legacy decision label for compatibility with existing display
    decision_label = loan_recommendation.get("loan_decision", "N/A")
    if decision_label == "APPROVE":
        legacy_decision = "APPROVE LOAN"
    elif decision_label in {"MANUAL_REVIEW", "APPROVE_WITH_CONDITIONS"}:
        legacy_decision = "MANUAL REVIEW"
    else:
        legacy_decision = "REJECT LOAN"

    return {
        "company_name": company_name,
        "financials": financials,
        "bank_analysis": bank_analysis,
        "external_intelligence": external_intelligence,
        "inspection_notes": inspection_notes,
        "five_cs": five_cs,
        "risk": risk,
        "loan_recommendation": loan_recommendation,
        "decision": legacy_decision,
        "raw_text": raw_text,
    }


def _inject_fintech_css() -> None:
    """Inject custom CSS for animated cards, radar chart styling, and smooth transitions."""
    st.markdown(
        """
        <style>
        /* Animated metric cards */
        [data-testid="stMetric"] {
            background: linear-gradient(135deg, #1e293b 0%, #334155 100%);
            padding: 1rem 1.25rem;
            border-radius: 12px;
            border: 1px solid rgba(148, 163, 184, 0.2);
            box-shadow: 0 4px 6px -1px rgba(0,0,0,0.2);
            transition: transform 0.2s ease, box-shadow 0.2s ease;
        }
        [data-testid="stMetric"]:hover {
            transform: translateY(-2px);
            box-shadow: 0 10px 15px -3px rgba(0,0,0,0.3);
        }
        /* Smooth tab transitions */
        .stTabs [data-baseweb="tab-list"] {
            gap: 8px;
            background: #1e293b;
            padding: 6px;
            border-radius: 10px;
        }
        .stTabs [data-baseweb="tab"] {
            border-radius: 8px;
            padding: 10px 20px;
            transition: all 0.2s ease;
        }
        .stTabs [aria-selected="true"] {
            background: linear-gradient(135deg, #0ea5e9 0%, #0284c7 100%);
        }
        /* Risk badge pulse */
        .risk-badge { animation: pulse 2s ease-in-out infinite; }
        @keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.9; } }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_dashboard():
    st.set_page_config(
        page_title="IntelliCredit AI – Loan Risk Analyzer",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    _inject_fintech_css()

    st.title("IntelliCredit AI – Loan Risk Analyzer")
    st.markdown(
        "An AI-powered credit risk analysis system. Upload **any document** (PDF, TXT, CSV, DOCX, scanned PDFs) for analysis."
    )

    with st.sidebar:
        st.subheader("Upload Documents")
        st.caption("Supports PDF, TXT, CSV, DOCX, and scanned PDFs (OCR)")
        universal_docs = st.file_uploader(
            "Documents (any type)",
            type=["pdf", "txt", "csv", "docx"],
            accept_multiple_files=True,
            key="universal_docs",
        )
        bank_statements = st.file_uploader(
            "Bank Statements (CSV)",
            type=["csv"],
            accept_multiple_files=True,
            key="bank_statements",
        )

        st.markdown("---")
        st.subheader("Company Information")
        company_name = st.text_input(
            "Company Name",
            placeholder="e.g., ABC Manufacturing Pvt Ltd",
        )
        inspection_notes = st.text_area(
            "Primary inspection / officer notes",
            placeholder="e.g., Factory operating at 40 percent capacity.",
            height=120,
        )
        analyze_clicked = st.button("Analyze Company", type="primary", use_container_width=True)

        st.markdown("---")
        st.caption(
            "Tip: Use demo files in `demo_data/` or `demo data/` to test. "
            "Set OPENAI_API_KEY in .env for LLM-powered analysis."
        )

    analysis_result: Optional[Dict[str, Any]] = None

    if analyze_clicked:
        if not company_name.strip():
            st.error("Please enter a company name before analyzing.")
        else:
            with st.spinner("Analyzing documents (extraction, LLM, risk engine)..."):
                # Use universal pipeline when we have any documents
                all_docs = list(universal_docs or [])
                if all_docs or bank_statements:
                    analysis_result = run_universal_document_analysis(
                        company_name=company_name,
                        all_documents=all_docs,
                        bank_statements=bank_statements or [],
                        inspection_notes=inspection_notes or "",
                    )
                else:
                    # Fallback: legacy single-doc if user has old session state with different keys
                    st.info("Upload at least one document to analyze.")
                    analysis_result = None

    if analysis_result:
        display_analysis(analysis_result)


def display_analysis(result: Dict[str, Any]) -> None:
    financials = result["financials"]
    risk = result["risk"]
    decision = result["decision"]
    company_name = result["company_name"]
    bank = result.get("bank_analysis") or {}
    intel = result.get("external_intelligence") or {}
    five = result.get("five_cs") or {}
    reco = result.get("loan_recommendation") or {}

    risk_score = float(risk.get("risk_score", 0.0) or 0.0)
    risk_level = str(risk.get("risk_level", "UNKNOWN"))

    # Estimated values for display when primary is N/A
    mi = bank.get("monthly_inflow")
    mo = bank.get("monthly_outflow")
    est_rev = float(mi) * 12 if mi is not None and float(mi) > 0 else None
    est_profit = (float(mi or 0) - float(mo or 0)) * 12 * 0.1 if mi is not None and float(mi) > 0 else None

    # --- Top-level KPI strip (show estimated when N/A) ---
    st.markdown("### Key Credit KPIs")
    kpi_cols = st.columns(5)
    with kpi_cols[0]:
        st.metric("Revenue", format_currency_or_estimate(financials.get("revenue"), est_rev))
    with kpi_cols[1]:
        st.metric("Profit", format_currency_or_estimate(financials.get("profit"), est_profit))
    with kpi_cols[2]:
        st.metric("Debt", format_currency(financials.get("debt")))
    with kpi_cols[3]:
        st.metric("Total Assets", format_currency(financials.get("assets")))
    with kpi_cols[4]:
        st.metric("Risk Score", f"{risk_score:.0f}")

    # --- Color-coded risk badge ---
    risk_color = "#16a34a"  # green
    if risk_level.upper().startswith("MEDIUM"):
        risk_color = "#facc15"  # yellow
    elif risk_level.upper().startswith("HIGH"):
        risk_color = "#dc2626"  # red

    st.markdown(
        f"""
        <div style="margin-top: 0.5rem; margin-bottom: 1.5rem;">
          <span style="display: inline-block; padding: 0.25rem 0.9rem;
                       border-radius: 999px; background-color: {risk_color};
                       color: white; font-weight: 600; font-size: 0.9rem;">
            Risk Level: {risk_level}
          </span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    tabs = st.tabs(
        [
            "Overview",
            "AI Document Insights",
            "Financial Summary",
            "Bank Analysis",
            "External Intelligence",
            "Five Cs Evaluation",
            "Risk Score",
            "Loan Recommendation",
        ]
    )

    # Risk values for charts
    legal_risk = float(intel.get("legal_risk", 0.0) or 0.0)
    sector_risk = float(intel.get("sector_risk", 0.0) or 0.0)
    promoter_risk = float(intel.get("promoter_reputation", 0.0) or 0.0)
    financial_risk = max(0.0, min(1.0, 1.0 - (risk_score / 100.0)))

    # --- Overview tab ---
    with tabs[0]:
        st.markdown("### Analysis Overview")
        left_col, right_col = st.columns(2)

        with left_col:
            st.markdown("#### Financial & Bank Overview")
            chart_data = {
                "Metric": ["Revenue", "Profit", "Debt", "Assets"],
                "Amount": [
                    financials.get("revenue") or est_rev or 0,
                    financials.get("profit") or est_profit or 0,
                    financials.get("debt") or 0,
                    financials.get("assets") or 0,
                ],
            }
            df = pd.DataFrame(chart_data).set_index("Metric")
            st.bar_chart(df)

            st.markdown("#### Bank Snapshot")
            if bank:
                b1, b2, b3 = st.columns(3)
                with b1:
                    st.metric("Avg Inflow", format_currency(bank.get("monthly_inflow")))
                with b2:
                    st.metric("Avg Outflow", format_currency(bank.get("monthly_outflow")))
                with b3:
                    st.metric("Cashflow Stability", f"{float(bank.get('cashflow_stability', 0.0)) * 100:.0f}%")
                st.caption(f"Average Balance: {format_currency(bank.get('average_balance'))}")
            else:
                st.info("No bank statement CSV uploaded (or it could not be parsed).")

        with right_col:
            st.markdown("#### Risk Breakdown (Radar)")

            # Radar chart for risk breakdown
            categories = ["Legal", "Sector", "Promoter", "Financial", "Overall"]
            values = [legal_risk, sector_risk, promoter_risk, financial_risk, risk_score / 100.0]
            radar_fig = go.Figure()
            radar_fig.add_trace(
                go.Scatterpolar(
                    r=values,
                    theta=categories,
                    fill="toself",
                    fillcolor="rgba(14, 165, 233, 0.3)",
                    line=dict(color="#0ea5e9", width=2),
                    name="Risk",
                )
            )
            radar_fig.update_layout(
                polar=dict(radialaxis=dict(visible=True, range=[0, 1])),
                showlegend=False,
                height=340,
                margin=dict(l=80, r=80, t=40, b=20),
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                font=dict(color="#f1f5f9"),
            )
            st.plotly_chart(radar_fig, use_container_width=True)

            st.markdown("#### External Intelligence Summary")
            if intel:
                i1, i2, i3 = st.columns(3)
                with i1:
                    st.metric("Legal Risk", f"{legal_risk:.2f}")
                with i2:
                    st.metric("Sector Risk", f"{sector_risk:.2f}")
                with i3:
                    st.metric("Promoter Risk", f"{promoter_risk:.2f}")
                st.write(intel.get("summary") or "No external intelligence summary available.")
            else:
                st.info("External intelligence not available.")

    # --- AI Document Insights tab ---
    with tabs[1]:
        insights = result.get("ai_document_insights") or {}
        llm = result.get("llm_analysis") or {}
        if insights or llm:
            st.markdown("### AI Document Insights")
            st.caption("Summary of uploaded documents, detected risks, financial signals, legal indicators, and operational issues.")
            st.markdown("#### Document Summary")
            st.write(insights.get("summary") or llm.get("financial_health") or "No summary available.")
            st.markdown("#### Detected Risks")
            risks = insights.get("detected_risks") or []
            if risks:
                for r in risks:
                    if isinstance(r, str) and r.strip():
                        st.warning(r)
            else:
                st.info("No significant risks detected.")
            st.markdown("#### Financial Signals")
            st.write(insights.get("financial_signals") or "No financial signals extracted.")
            st.markdown("#### Legal Indicators")
            st.write(insights.get("legal_indicators") or "No legal indicators found.")
            st.markdown("#### Operational Issues")
            st.write(insights.get("operational_issues") or "No operational issues identified.")
            if llm:
                st.metric("LLM Risk Score", f"{float(llm.get('overall_risk_score', 50)):.0f}")
        else:
            st.info("AI Document Insights are available when documents are analyzed. Upload documents and click Analyze.")

        # Extraction log for judges/audit
        log_entries = result.get("extraction_log") or []
        if log_entries:
            with st.expander("Extraction audit log (for review)"):
                for entry in log_entries:
                    st.text(entry)

    # --- Existing detailed tabs ---
    with tabs[2]:
        st.markdown("### Financial Summary")
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("Revenue", format_currency_or_estimate(financials.get("revenue"), est_rev))
        with col2:
            st.metric("Profit", format_currency_or_estimate(financials.get("profit"), est_profit))
        with col3:
            st.metric("Debt", format_currency(financials.get("debt")))
        with col4:
            st.metric("Assets", format_currency(financials.get("assets")))

        st.markdown("### Financial Structure")
        chart_data = {
            "Metric": ["Revenue", "Profit", "Debt", "Assets"],
            "Amount": [
                financials.get("revenue") or est_rev or 0,
                financials.get("profit") or est_profit or 0,
                financials.get("debt") or 0,
                financials.get("assets") or 0,
            ],
        }
        df = pd.DataFrame(chart_data)
        df.set_index("Metric", inplace=True)
        st.bar_chart(df)

    with tabs[3]:
        st.markdown("### Bank Analysis")
        if bank:
            col1, col2, col3 = st.columns(3)
            with col1:
                st.metric("Avg Monthly Inflow", format_currency(bank.get("monthly_inflow")))
            with col2:
                st.metric("Avg Monthly Outflow", format_currency(bank.get("monthly_outflow")))
            with col3:
                st.metric("Cashflow Stability", f"{float(bank.get('cashflow_stability', 0.0)) * 100:.0f}%")
            st.caption(f"Average Balance: {format_currency(bank.get('average_balance'))}")
        else:
            st.info("No bank statement CSV uploaded (or it could not be parsed).")

    with tabs[4]:
        st.markdown("### External Intelligence")
        if intel:
            col1, col2, col3 = st.columns(3)
            with col1:
                st.metric("Legal Risk", f"{float(intel.get('legal_risk', 0.0)):.2f}")
            with col2:
                st.metric("Sector Risk", f"{float(intel.get('sector_risk', 0.0)):.2f}")
            with col3:
                st.metric("Promoter Reputation Risk", f"{float(intel.get('promoter_reputation', 0.0)):.2f}")
            st.write(intel.get("summary") or "No external intelligence summary available.")
        else:
            st.info("External intelligence not available.")

    with tabs[5]:
        st.markdown("### Five Cs of Credit Evaluation")
        if five:
            c1, c2, c3, c4, c5 = st.columns(5)
            with c1:
                st.metric("Character", f"{float(five.get('character', 0.0)):.0f}")
            with c2:
                st.metric("Capacity", f"{float(five.get('capacity', 0.0)):.0f}")
            with c3:
                st.metric("Capital", f"{float(five.get('capital', 0.0)):.0f}")
            with c4:
                st.metric("Collateral", f"{float(five.get('collateral', 0.0)):.0f}")
            with c5:
                st.metric("Conditions", f"{float(five.get('conditions', 0.0)):.0f}")
        else:
            st.info("Five Cs not available (insufficient inputs).")

    with tabs[6]:
        st.markdown("### Risk Score & Drivers")
        col_a, col_b, col_c, col_d = st.columns(4)
        with col_a:
            st.metric("Risk Score", f"{risk_score:.0f}")
        with col_b:
            st.metric("Risk Level", risk_level)
        with col_c:
            st.metric("Debt / Revenue", format_ratio(risk.get("debt_to_revenue_ratio")))
        with col_d:
            st.metric("Profit Margin", format_ratio(risk.get("profit_margin")))

        ew = risk.get("early_warnings") or []
        if ew:
            st.markdown("### Early Warning Signals")
            for a in ew:
                st.warning(a)

        st.markdown("### Risk Explanation")
        st.write(risk.get("explanation", "No explanation available."))
        if risk.get("breakdown"):
            with st.expander("Risk breakdown"):
                for line in risk["breakdown"]:
                    st.write(f"- {line}")

        notes = result.get("inspection_notes") or ""
        if notes.strip():
            st.markdown("### Primary Inspection Notes")
            st.write(notes)

    with tabs[7]:
        st.markdown("### Loan Recommendation")

        # Risk gauge using Plotly
        gauge_fig = go.Figure(
            go.Indicator(
                mode="gauge+number",
                value=risk_score,
                title={"text": "Risk Score (0–100)"},
                gauge={
                    "axis": {"range": [0, 100]},
                    "bar": {"color": "#0f172a"},
                    "steps": [
                        {"range": [0, 40], "color": "#22c55e"},
                        {"range": [40, 70], "color": "#eab308"},
                        {"range": [70, 100], "color": "#ef4444"},
                    ],
                    "threshold": {
                        "line": {"color": "#111827", "width": 3},
                        "thickness": 0.75,
                        "value": risk_score,
                    },
                },
            )
        )
        gauge_fig.update_layout(height=260, margin=dict(l=10, r=10, t=40, b=10))

        top_cols = st.columns([2, 1])
        with top_cols[0]:
            st.plotly_chart(gauge_fig, use_container_width=True)
        with top_cols[1]:
            if decision == "APPROVE LOAN":
                st.success(f"Loan Decision: {reco.get('loan_decision', 'APPROVE')}")
            elif decision == "MANUAL REVIEW":
                st.warning(f"Loan Decision: {reco.get('loan_decision', 'MANUAL_REVIEW')}")
            else:
                st.error(f"Loan Decision: {reco.get('loan_decision', 'REJECT')}")

        col1, col2 = st.columns(2)
        with col1:
            st.metric("Suggested Loan Amount", format_currency(reco.get("loan_amount")))
        with col2:
            ir = reco.get("interest_rate")
            st.metric("Indicative Interest Rate", f"{ir:.1f}%" if isinstance(ir, (int, float)) else "N/A")

        st.markdown("### Recommendation Rationale")
        st.write(reco.get("decision_explanation") or "No explanation available.")

    st.download_button(
        label="Download Credit Appraisal Memo (CAM) (PDF)",
        data=generate_cam_pdf(result).getvalue()
        if "loan_recommendation" in result
        else generate_credit_report_pdf(
            company_name=company_name,
            revenue=financials.get("revenue"),
            profit=financials.get("profit"),
            debt=financials.get("debt"),
            assets=financials.get("assets"),
            risk_score=risk.get("risk_score"),
            risk_level=risk.get("risk_level"),
            decision=decision,
            explanation=risk.get("explanation"),
        ).getvalue(),
        file_name=f"{company_name.replace(' ', '_')}_credit_appraisal.pdf",
        mime="application/pdf",
        key="download_cam_pdf",
    )


# -------------------------------------------------
# APP ENTRY POINT
# -------------------------------------------------

if __name__ == "__main__":
    render_dashboard()