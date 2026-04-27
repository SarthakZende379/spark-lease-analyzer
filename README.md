# Lease Portfolio Analyzer

A Streamlit application that ingests commercial lease PDFs and produces structured extractions, a portfolio dashboard, deterministic risk flags, and natural-language Q&A — powered by Google Gemini 2.5 Flash.

Built by **Sarthak Zende** as a targeted demo for Spark Equity Group.

---

## Features

| Tab | What it does |
|-----|-------------|
| **Upload** | Accepts one or more commercial lease PDFs; extracts structured fields via Gemini in parallel |
| **Overview** | Portfolio KPIs (total rent, weighted avg remaining term, expiring count) + expiration timeline chart + rent roll table |
| **Comparison** | Side-by-side field comparison across all leases in a scrollable table |
| **Risk Flags** | Deterministic, rule-based flags (expiration proximity, missing personal guarantee, free assignment, low security deposit, missing critical fields) — no AI involved |
| **Ask Anything** | Natural-language Q&A over the extracted portfolio data via Gemini |

### Extraction schema

Each lease is parsed into a strongly-typed Pydantic model (`extraction/schema.py`) with fields covering:

- Parties (landlord, tenant, entity types)
- Term (commencement, expiration, months)
- Economics (base monthly rent, lease type enum, escalation type enum + detail, security deposit)
- Risk clauses (personal guarantee, assignment consent, permitted use, renewal options)
- Verbatim clause quotes for every risk-relevant field (traceability)
- Extractor notes + confidence level

---

## Architecture

```
app.py                        # Streamlit entry point — wires tabs and caches the Gemini client
│
├── extraction/
│   ├── schema.py             # Pydantic LeaseExtraction model + enums
│   ├── gemini_client.py      # Gemini API wrapper (extraction + Q&A) with retry logic
│   ├── pdf_parser.py         # PDF → text via pdfplumber / pypdf
│   └── pipeline.py           # Orchestrates multi-file extraction
│
├── analysis/
│   ├── risk_flags.py         # Deterministic risk rules — pure functions, no AI
│   └── aggregation.py        # Portfolio KPIs, expiration calendar, rent roll, comparison
│
├── ui/
│   ├── tab_upload.py         # Upload + extraction progress UI
│   ├── tab_overview.py       # Dashboard KPIs + charts
│   ├── tab_comparison.py     # Full comparison table
│   ├── tab_risks.py          # Risk flags display
│   └── tab_ask.py            # Q&A chat interface
│
├── prompts/
│   ├── extraction_system.txt # System prompt for structured lease extraction
│   └── qa_system.txt         # System prompt for portfolio Q&A
│
└── samples/                  # Sample lease PDFs for testing
```

**Design principles:**
- Schema-locked extraction — Gemini outputs directly into the Pydantic schema via `response_schema`, so the extraction is a typed object, not a free-form dump
- Deterministic risk rules are computed in pure Python over validated data — no AI in the risk pipeline
- Analysis functions have no Streamlit dependencies — they are independently testable
- Verbatim clause quotes are stored alongside boolean flags so every risk flag can be verified against the source lease language

---

## Quick start

### 1. Clone and install

```bash
git clone https://github.com/SarthakZende379/spark-lease-analyzer.git
cd spark-lease-analyzer
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Configure your Gemini API key

```bash
cp .streamlit/secrets.toml.example .streamlit/secrets.toml
```

Edit `.streamlit/secrets.toml` and replace the placeholder with your key:

```toml
GEMINI_API_KEY = "your-actual-key"
```

Get a free key at [aistudio.google.com](https://aistudio.google.com).

> **Note:** `secrets.toml` is gitignored — never commit it.

### 3. Run

```bash
streamlit run app.py
```

Open [http://localhost:8501](http://localhost:8501).

---

## Deploying to Streamlit Community Cloud

1. Push to a public (or private) GitHub repo.
2. Go to [streamlit.io/cloud](https://streamlit.io/cloud) → **New app** → select this repo.
3. Set the main file to `app.py`.
4. In **Settings → Secrets**, paste:
   ```toml
   GEMINI_API_KEY = "your-key"
   ```
5. Deploy. No `secrets.toml` file needed in the repo.

---

## Requirements

| Dependency | Purpose |
|-----------|---------|
| `streamlit >= 1.40` | UI framework |
| `google-genai >= 0.8` | Gemini API client |
| `pydantic >= 2.7` | Schema validation + typed extraction |
| `pdfplumber >= 0.11` | PDF text extraction (primary) |
| `pypdf >= 4.3` | PDF text extraction (fallback) |
| `plotly >= 5.20` | Interactive charts |
| `pandas >= 2.2` | Portfolio data tables |

Python 3.11+ required.

---

## API limits (free tier)

Gemini 2.5 Flash free tier: **10 RPM, 250 RPD, 250K TPM**.

The app has built-in exponential backoff (up to 6 retries, ~3-minute total budget) for rate-limit and server-busy errors. For portfolios larger than ~8–10 leases, consider a paid API tier.

---

## Project structure at a glance

```
.
├── app.py
├── requirements.txt
├── .streamlit/
│   ├── config.toml            # Theme + server config
│   └── secrets.toml.example   # API key template
├── extraction/
├── analysis/
├── ui/
├── prompts/
└── samples/                   # Sample PDFs for testing
```

---

## License

This project is a private demo. All rights reserved — Sarthak Zende.
