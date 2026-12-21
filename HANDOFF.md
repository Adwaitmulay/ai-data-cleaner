# HANDOFF - AI Data Cleaning Assistant (read this first)
Owner: Adwait (Hinglish, wants short/direct, new distinct filename on every file sent). Deadline: submit 2026-12-22 night (shift 6-11 pm).
Roles: Claude = all code/docs. GPT = git push + Render deploy (has access). Adwait = paste errors, add OPENAI_API_KEY on Render, final submit.
Stack: FastAPI + Pandas + OpenPyXL, HTML + Bootstrap, OpenAI (explanations) + rule-based fallback, JSON log, GitHub + Render.

## DONE
- Step 1 engine (app/engine.py): load, summary, analyze (missing, duplicates, email/phone, spaces, category, dates, numbers, outliers), apply_cleaning, build_report, score. Tested.
- Step 2 API (app/main.py): POST /api/upload, POST /api/analyze/{sid}, POST /api/apply/{sid} {approved:[issue ids]}, GET /api/compare/{sid}, GET /api/export/{sid}/csv|xlsx|report|log, /health. Tested (tests/test_api.py). render.yaml included.
- data/sample_messy.csv (62 rows) for demo/testing.

## RULES (spec)
Original never modified (copy saved as original_* in DATA_DIR); no invented data (missing non-numeric -> manual review; numeric -> median only if approved); outliers flagged never deleted; every change logged; score = 100 - weighted issue cells/total cells*100 (invalid/missing/duplicate 1.0, format 0.5, outlier 0.25, each cell once at highest weight).

## REMAINING
3. Frontend static/index.html (Bootstrap): upload+preview, issues list with approve/reject checkboxes + reason, apply, before/after side-by-side (status/changed_columns highlight), report, download buttons.
4. OpenAI explanations (optional env OPENAI_API_KEY) with fallback to the rule-based `reason`; add `explanation` field in analyze output.
5. README (setup, architecture, score formula, optional PostgreSQL/Great Expectations note), screenshots, demo dataset.
6. GPT: push to GitHub, deploy on Render (render.yaml), set OPENAI_API_KEY. Final deploy check + submit.

## NOTES
Sessions are in-memory (lost on Render restart/sleep) - re-upload if 404. Dates: dd/mm/yyyy assumed day-first. Phone: Indian 10-digit rule.
