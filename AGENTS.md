# AGENTS.md

## Project Overview
Daily Brew is a Django web application using SQLite, HTML, CSS, vanilla JavaScript, and the Google Gemini API (`google-genai`).

## Repository Layout
- `daily_brew/`: Django project package (`settings.py`, `urls.py`, `views.py`, `wsgi.py`, `asgi.py`).
- `brew_buddy/`: Part B AI customer support module:
  - `kb/`: 15 JSON knowledge base entries.
  - `kb_loader.py`: JSON loading, schema validation, and context formatting.
  - `retrieval.py`: Keyword-based top-3 retrieval (`retrieve_top_k`) with Hinglish aliases.
  - `baseline.py`: Original full-KB baseline prompt pipeline (kept separate).
  - `improved.py`: Top-3 retrieval + safety/tone/language guardrails (`ask_improved`).
  - `llm_service.py`: `google-genai` integration reading `GEMINI_API_KEY` from `.env`, with `MOCK` fallback.
- `eval/`: Part B evaluation suite (`questions.txt`, `expected.md`, `run_eval.py`, generated JSON results).
- `order_tracking/`: Part C order tracking & support module:
  - `models.py`: `Order` and `Ticket` models with database indexes (`customer_phone`, `order_id`, `awb`, ticket `customer_phone`).
  - `services.py`: Search, suggested reply drafts, date-based delay alerts, and live ORM dashboard metrics.
  - `generate_data.py`: Reproducible ~1,000-order CSV generator preserving base sample rows.
  - `management/commands/import_csv.py`: Safe CSV importer skipping duplicates and invalid rows.
  - `data/`: Sample `orders.csv`, `tickets.csv`, and generated CSVs.
- `templates/` & `static/`: Server-rendered HTML templates, plain CSS (`static/css/styles.css`), and vanilla JS (`static/js/main.js`).
- `ai-logs/` & `AI_NOTES.md`: AI collaboration logs, mistakes fixed, and independent engineering decisions.
- `.env.example`: Environment variable template (`DJANGO_SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, `GEMINI_API_KEY`).

## Architecture & Conventions
- Keep the architecture simple and server-rendered with Django templates.
- Use standard HTML, CSS, and vanilla JavaScript only (no frontend build step or JS frameworks).
- Keep `brew_buddy/baseline.py` and `brew_buddy/improved.py` strictly separate.
- Never invent API usage, token counts, costs, or dashboard statistics; mark unavailable LLM metrics as `null` in `MOCK` mode.
- Store operational data in SQLite (`db.sqlite3`) via Django ORM models and migrations; compute delay alerts from dates.
- Keep secrets in `.env` (loaded via `python-dotenv`); never commit `.env` or `db.sqlite3`.

## Common Commands
- Install dependencies: `pip install -r requirements.txt`
- Create/apply migrations: `python manage.py makemigrations` and `python manage.py migrate`
- Generate & import data: `python order_tracking/generate_data.py` and `python manage.py import_csv`
- Run Part B evaluation: `python eval/run_eval.py`
- Grade & summarize evaluation: `python eval/run_eval.py --grade` and `python eval/run_eval.py --summarize`
- Run development server: `python manage.py runserver`
- Run Django checks/tests: `python manage.py check` and `python manage.py test -v 2`
