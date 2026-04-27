# Contributing

## Development setup

```bash
git clone https://github.com/SarthakZende379/spark-lease-analyzer.git
cd spark-lease-analyzer
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .streamlit/secrets.toml.example .streamlit/secrets.toml
# fill in GEMINI_API_KEY in secrets.toml
streamlit run app.py
```

## Code map

| Layer | Location | Rule |
|-------|----------|------|
| Schema | `extraction/schema.py` | Pydantic only — no Streamlit, no AI calls |
| AI client | `extraction/gemini_client.py` | Wraps Gemini; raises `LeaseExtractionError` |
| PDF parsing | `extraction/pdf_parser.py` | Returns plain text string |
| Pipeline | `extraction/pipeline.py` | Orchestrates parse → extract → validate |
| Risk rules | `analysis/risk_flags.py` | Pure functions, no AI, no Streamlit |
| Aggregation | `analysis/aggregation.py` | Pure functions returning DataFrames/dicts |
| UI tabs | `ui/tab_*.py` | Streamlit rendering only — call analysis, not AI |
| Entry point | `app.py` | Tab wiring, session state, Gemini client init |

## Key conventions

- Analysis functions (`analysis/`) have zero Streamlit dependencies. Keep it that way — it keeps them independently testable.
- AI calls live only in `extraction/gemini_client.py`. UI tabs call analysis functions, not Gemini directly. The one exception is `tab_ask.py`, which passes through to `client.answer_portfolio_question`.
- All extraction errors must be `LeaseExtractionError` with a meaningful `category` attribute. The UI uses `category` to display a context-appropriate error message.
- Session state keys are defined in `app.py:init_state()`. Don't introduce new keys without adding them there.

## Adding a new risk flag

1. Open `analysis/risk_flags.py`.
2. Add a new block inside `evaluate_lease()` that appends a `RiskFlag` dataclass.
3. Use an existing `code` string if extending a rule; otherwise choose a new stable snake_case code.
4. Valid severities: `"high"`, `"medium"`, `"low"`, `"info"`.
5. If the flag corresponds to a verbatim clause in `KeyClauses`, pass `clause_quote=kc.<field>` so reviewers can verify against the source language.

## Adding a new extraction field

1. Add the field to `extraction/schema.py` (`LeaseExtraction` or a nested model). Use `Optional[T] = None` unless it is always present.
2. Update `prompts/extraction_system.txt` if the field needs guidance for the model.
3. Expose the field in `analysis/aggregation.py` (comparison table and/or rent roll) as needed.
4. Update the UI tab that should display it.

## Prompts

System prompts live in `prompts/`. They are loaded from disk at startup — editing them does not require a code change, just restart the app. Keep extraction rules in `extraction_system.txt` strictly schema-focused. Keep Q&A rules in `qa_system.txt` focused on answer format and data grounding.
