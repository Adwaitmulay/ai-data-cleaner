# AI Data Cleaning Assistant
Upload a messy CSV/XLSX, review the detected problems and suggested fixes, approve or reject each, then download the cleaned data and a report.

**Live demo:** https://ai-data-cleaner-oyby.onrender.com (free plan: first load can take about a minute).
Try it with `data/sample_messy.csv`.

## Features
- Upload CSV/XLSX: preview, row and column counts, data types
- Detects missing values, duplicates, invalid email/phone/number/date, extra spaces, inconsistent categories, mixed date formats, outliers (IQR)
- Explanation per suggestion (OpenAI, with rule-based fallback), approve/reject
- Before/after comparison with highlights
- Quality report; export cleaned CSV/Excel, report and change log

## Safety rules
- The original upload is never modified.
- No invented data: missing non-numeric values go to manual review; numeric ones get the median only if approved.
- Outliers are flagged, never deleted.
- Every changed value is logged.

## Quality score
`100 - (weighted issue cells / total cells x 100)`. Weights: invalid, missing, duplicate = 1.0; format = 0.5; outlier = 0.25. Each cell counts once, at its highest weight.

## Run locally
    pip install -r requirements.txt
    uvicorn app.main:app --reload
Open http://127.0.0.1:8000. Tests (need `httpx`): `python -m tests.test_api`

## AI setup
Set `OPENAI_API_KEY` (and optionally `OPENAI_MODEL`). Only issue type, column name, count, action and rule are sent, never cell values. Detection and cleaning are rule-based; the model writes the explanations.

## Structure
`app/engine.py` analysis and cleaning, `app/ai.py` explanations, `app/main.py` API, `static/index.html` UI (Bootstrap).

## Limitations
- Sessions are held in memory, so upload again after a server restart. 10 MB file limit.
- `dd/mm/yyyy` is read day-first; phone rule is Indian 10-digit.
- The optional PostgreSQL, Great Expectations and scikit-learn recommendations are not used.
