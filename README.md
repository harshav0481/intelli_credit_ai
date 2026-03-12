## IntelliCredit AI – Loan Risk Analyzer

IntelliCredit AI is an AI-powered credit risk analysis system for banks and financial institutions.  
It analyzes company financial reports, extracts key metrics, computes a credit risk score, and recommends whether a loan should be approved.  
The app provides a professional Streamlit dashboard and generates a downloadable Credit Appraisal Report in PDF format.

### Features

- **Streamlit dashboard**: Clean, professional UI with file upload, company name input, and "Analyze Company" button.
- **Document parsing**: Reads PDF and text-based financial reports using `pdfplumber` (for PDFs) and text decoding.
- **Financial extraction**: Uses regex-based text processing to extract Revenue, Profit, Debt, and Assets.
- **AI-style risk agent**: Evaluates debt-to-revenue ratio, profit margin, and asset strength to compute a 0–100 risk score.
- **Risk engine**: Maps scores to LOW / MEDIUM / HIGH risk categories.
- **Credit decision engine**: Approve, Manual Review, or Reject based on risk level.
- **PDF report generation**: Creates a professional Credit Appraisal Report using `reportlab`, including AI explanation.
- **Demo data**: Sample company report for quick testing.

### Project Structure

- `app.py` – Main Streamlit application.
- `modules/document_parser.py` – PDF/text parsing and raw text extraction.
- `modules/financial_extractor.py` – Regex-based financial field extraction.
- `modules/ai_risk_agent.py` – AI-style risk analysis and explanation.
- `modules/risk_engine.py` – Numeric risk score computation and categorization.
- `reports/report_generator.py` – PDF credit appraisal report generator.
- `utils/helpers.py` – Formatting helpers (currency, ratios).
- `demo_data/sample_company_report.txt` – Sample financial report text file.
- `uploads/` – Directory used to store uploaded files (created automatically).

### Installation

1. **Clone or create the project**

Ensure you are in the project root directory (where `app.py` and `requirements.txt` live).

2. **Create and activate a virtual environment (recommended)**

```bash
python -m venv .venv
.venv\Scripts\activate  # On Windows
# source .venv/bin/activate  # On macOS/Linux
```

3. **Install dependencies**

```bash
pip install -r requirements.txt
```

### Running the Application

From the project root directory, run:

```bash
streamlit run app.py
```

Then open the URL shown in the terminal (usually `http://localhost:8501`) in your browser.

### Usage

1. **Upload a company financial report**
   - Supported formats: PDF (`.pdf`) or text (`.txt`).
2. **Enter the company name** in the input field.
3. **Click "Analyze Company"**
   - The app will:
     - Parse the document.
     - Extract Revenue, Profit, Debt, and Assets.
     - Compute risk metrics and a 0–100 risk score.
     - Assign a risk level (LOW / MEDIUM / HIGH).
     - Provide an AI-style risk explanation.
     - Determine a loan decision:
       - LOW RISK → Approve Loan
       - MEDIUM RISK → Manual Review
       - HIGH RISK → Reject Loan
4. **Review results on the dashboard**
   - View key financial metrics, risk score, risk level, and explanation.
   - Inspect a simple chart of the financial structure.
5. **Download the Credit Appraisal Report**
   - Click the download button to save a PDF report containing:
     - Company Name
     - Revenue, Profit, Debt, Assets
     - Risk Score and Risk Level
     - Loan Decision
     - AI Explanation

### Notes

- This project is designed as a production-quality hackathon prototype; it is modular and easy to extend with real machine-learning models or additional financial ratios.
- Always validate and adapt the heuristic rules and thresholds to your institution’s credit policy before using it in a real production environment.

"# intelli_credit_ai" 
