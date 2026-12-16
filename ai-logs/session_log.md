# AI-Assisted Development Session Log

- **Project:** `daily-brew-intern-assignment`
- **Date:** 2026-12-16
- **Stack:** Python 3.14.7, Django 4.2.30, SQLite, HTML/CSS/vanilla JavaScript, `google-genai` 2.21.0

## Work Log
1. **Project Setup:** Created Django project `daily_brew` and apps `brew_buddy` and `order_tracking`, configured `.env` loading via `python-dotenv`, added `requirements.txt`, `.env.example`, `.gitignore`, and `AGENTS.md`, ran initial migrations, and verified HTTP `200` on `/` and static assets.
2. **Part B — Brew Buddy:** Checked workspace for assignment PDF (not present); implemented 15 sample KB JSON files under `brew_buddy/kb/`, schema loader/validator (`kb_loader.py`), top-3 keyword retrieval (`retrieval.py`), separate `baseline.py` and `improved.py` pipelines, `llm_service.py` with `MOCK` fallback, `/brew-buddy/` UI, and 18 unit tests. Caught and fixed `MIN_RELEVANCE_SCORE` threshold bug (`test_unknown_question_triggers_guardrail`) and Python 3.14 `test.Client` template-copy error (`RequestFactory` fix).
3. **Part B — Evaluation:** Verified `gemini-2.5-flash` standard paid-tier pricing (`$0.30` / 1M input, `$2.50` / 1M output) from `ai.google.dev`; created `eval/questions.txt` (15 questions), `eval/expected.md`, and `eval/run_eval.py` with `--grade` and `--summarize` support. Generated `results_baseline.json`, `results_improved.json`, and `evaluation_summary.json` with LLM metrics marked unavailable in `MOCK` mode.
4. **Part C — Database, Backend & Frontend:** Checked workspace for `orders.csv` / `tickets.csv` (not present); created `Order` and `Ticket` models with 4 SQLite indexes, sample CSVs, reproducible `generate_data.py` (1,000 orders, 160 tickets), safe `import_csv` command, `services.py` (phone/order ID/AWB search sorted newest first, 4 editable suggested reply drafts, date-based >7-day delay alerts, >1 open ticket alerts, live ORM dashboard metrics), responsive Support Dashboard UI, and 11 `order_tracking` tests.
5. **Final Audit:** Scanned 69 workspace files for exposed API keys/secrets (0 exposed secrets found), completed `README.md`, `AGENTS.md`, `AI_NOTES.md`, and `ai-logs/`.
