# Daily Brew — Brew Buddy AI & Customer Support Suite

## Project Overview
Daily Brew is a Django-based customer operations platform combining **Brew Buddy AI** (an AI-powered customer support assistant grounded in a JSON knowledge base and live SQLite order data), **Order Tracking** (order search and shipment delay monitoring), and **Customer Support** (complaint ticket management and editable suggested reply drafts).

## Features
- **Operations Dashboard (`/`):** Live SQLite metrics (`Total Orders`, `Delivered Orders`, `Pending Orders`, `Support Tickets`), Customer Support Overview, Recent Orders table, and quick access to all modules.
- **Brew Buddy AI (`/brew-buddy/`):**
  - Separate `baseline.py` (full-KB prompt) and `improved.py` (top-3 keyword/alias retrieval with absolute and relative confidence thresholds).
  - Natural greetings, clarification fallbacks for unknown/ambiguous queries, session follow-up context, Hinglish support, and live SQLite order lookup (`ORD-xxxx`, AWB, or phone).
  - Guardrails for `medical`, `off_topic`, `unknown`, and `angry` customer queries.
- **Order Tracking (`/order-tracking/`):** Search by customer phone, Order ID, or AWB; newest-first customer order history; shipment status badges (`PACKED`, `SHIPPED`, `DELIVERED`, `RETURNED`); and date-calculated `>7` day delay alerts.
- **Customer Support (`/customer-support/`):** Create support tickets, filter and update ticket statuses (`Open`, `Pending`, `Resolved`), view multiple-open-ticket alerts (`>1` open ticket per customer), and edit/copy status-based suggested customer reply drafts (draft-only; no automatic email/SMS sending).

## Technology Stack
- **Backend:** Python 3.14, Django 4.2.30, SQLite
- **AI SDK:** Google GenAI (`google-genai` 2.21.0, `gemini-3.5-flash-lite`)
- **Configuration:** `python-dotenv` 1.2.3
- **Frontend:** Server-rendered Django templates, HTML, CSS, vanilla JavaScript

## Installation Instructions

```powershell
# 1. Clone the repository and enter the project folder
cd daily-brew-intern-assignment

# 2. Create and activate a virtual environment (recommended)
python -m venv .venv
.venv\Scripts\Activate.ps1

# 3. Install Python dependencies
pip install -r requirements.txt
```

## Environment Variable Setup
Copy `.env.example` to `.env` and configure your keys (`.env` is gitignored and never committed):

```powershell
Copy-Item .env.example .env
```

Variables in `.env`:
- `DJANGO_SECRET_KEY`: Django secret key for local/prod sessions.
- `DEBUG`: `True` for local development.
- `ALLOWED_HOSTS`: Comma-separated allowed hosts (`127.0.0.1,localhost`).
- `GEMINI_API_KEY`: Google AI Studio Gemini API key. If omitted or left as placeholder, Brew Buddy automatically runs in `MOCK` mode.

## How to Run the Application

```powershell
# 1. Apply SQLite database migrations
python manage.py migrate

# 2. Generate ~1,000 reproducible orders & tickets and import into SQLite
python order_tracking/generate_data.py
python manage.py import_csv

# 3. Start the Django development server
python manage.py runserver
```

Open `http://127.0.0.1:8000/` in your browser:
- **Dashboard:** `http://127.0.0.1:8000/`
- **Brew Buddy AI:** `http://127.0.0.1:8000/brew-buddy/`
- **Order Tracking:** `http://127.0.0.1:8000/order-tracking/`
- **Customer Support:** `http://127.0.0.1:8000/customer-support/`

### Useful Commands
- System check: `python manage.py check`
- Automated tests: `python manage.py test -v 2`
- Part B 15-question evaluation: `python eval/run_eval.py`
- Manual grading & summary: `python eval/run_eval.py --grade` and `python eval/run_eval.py --summarize`

## Knowledge Base Explanation
- Stored as **15** individual JSON files under `brew_buddy/kb/` (`01_store_hours.json` through `15_contact_escalation.json`).
- Loaded and schema-validated on startup/query by `brew_buddy/kb_loader.py` (`id`, `title`, `category`, `keywords`, `content`, unique IDs).
- `brew_buddy/retrieval.py` scores entries using phrase matches, keyword matches, title/category hits, and Hinglish aliases (`HINGLISH_ALIASES`), then filters with `MIN_RELEVANCE_SCORE = 3.0` and `RELATIVE_SCORE_RATIO = 0.40` (max top 3 entries) so unrelated KB entries are excluded.

## Gemini API Integration
- Handled exclusively through `brew_buddy/llm_service.py` using `google.genai.Client` (`gemini-3.5-flash-lite` default).
- Reads `GEMINI_API_KEY` via `python-dotenv` and extracts actual `prompt_token_count`, `candidates_token_count`, and elapsed `latency_ms` from live API responses.
- Automatically switches to `MOCK` mode (`input_tokens: None`, `output_tokens: None`) when no API key is configured, never fabricating usage metrics.

## Evaluation Results
Evaluation runs the 15 questions in `eval/questions.txt` through both `brew_buddy/baseline.py` (full KB) and `brew_buddy/improved.py` (top-3 retrieval + guardrails), graded against `eval/expected.md`.

| Metric | Baseline (`baseline.py`) | Improved — Before | Improved — After |
|---|---|---|---|
| Questions Evaluated | 15 | 15 | 15 |
| Execution Breakdown | 15 `API`, 0 errors | 11 `API`, 3 `GUARDRAIL`, 1 `API_ERROR` | 12 `API`, 3 `GUARDRAIL`, 0 errors |
| Average Input Tokens | 1,346.60 | 310.13 | 273.27 |
| Average Output Tokens | 59.93 | 43.00 | 46.33 |
| Estimated Cost / 1,000 Questions (`gemini-3.5-flash-lite` @ \$0.30/1M in, \$2.50/1M out) | \$0.5538 | \$0.2005 | \$0.1978 |
| Average API Latency (ms) | 7,206.98 | 3,367.68 | 6,807.15 *(0 ms on 3 guardrails)* |
| Good Answers (`eval/expected.md`) | 15/15 | 14/15 (1 transient `503`) | 15/15 |

## Limitations
- **No Automated Email/SMS Sending:** Suggested customer replies in `/customer-support/` are editable drafts with a **Copy Response** button; no SMTP or SMS gateway is configured.
- **Free Tier Rate Limits:** Gemini free tier (`gemini-3.5-flash-lite`) enforces 15 requests/minute, so `eval/run_eval.py` paces live API calls by `4.2s` with retry on transient `429`/`503` responses.
- **Stateless Single-Turn Backend:** `brew_buddy` does not persist multi-turn chat threads in SQLite; session follow-up context uses the client's `previous_question` within the active page.
- **Unverified Original Assignment Artifacts:** Neither the original assignment PDF nor original `orders.csv`/`tickets.csv` files were present in the repository directory, so standard Daily Brew sample KB entries, baseline prompt, and sample CSV datasets were created to match all assignment requirements.
- **Python 3.14 + Django 4.2.30 Test Client:** Django's `test.Client` template-copy signal hits a Python 3.14 `copy(super())` bug on HTML renders, so HTML view tests use `RequestFactory` while JSON APIs use `Client` and live routes are verified against `runserver`.

## Screenshots
Run `python manage.py runserver` and capture screenshots of the live UI pages if needed for your submission:
- **Operations Dashboard:** `http://127.0.0.1:8000/`
- **Brew Buddy AI:** `http://127.0.0.1:8000/brew-buddy/`
- **Order Tracking:** `http://127.0.0.1:8000/order-tracking/`
- **Customer Support:** `http://127.0.0.1:8000/customer-support/`
