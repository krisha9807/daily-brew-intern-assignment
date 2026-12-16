# AGENTS.md — AI Coding Guidelines for Daily Brew

## 1. Project Overview & Objectives
**Daily Brew** (`daily-brew-intern-assignment`) is a Django customer operations and AI support web application built for the Daily Brew internship assignment. It combines:
1. **Part B — Brew Buddy AI (`brew_buddy`):** Grounded customer support assistant backed by a 15-article JSON knowledge base, keyword/Hinglish retrieval, deterministic safety guardrails, live SQLite order lookup, Gemini API integration, and a 15-question comparative evaluation suite (`baseline` vs. `improved`).
2. **Part C — Order Tracking & Customer Support (`order_tracking`):** Live SQLite order search (customer phone, Order ID, AWB), date-based shipment delay detection (`>7` days), multi-open-ticket escalation detection, ticket lifecycle management (`Open`, `Pending`, `Resolved`), and editable, copy-only customer reply drafts.

## 2. Technology Stack
- **Language & Framework:** Python `3.14.7`, Django `4.2.30`
- **Database:** SQLite (`db.sqlite3`) via Django ORM
- **AI SDK:** `google-genai==2.21.0` (default model: `gemini-3.5-flash-lite`)
- **Environment Config:** `python-dotenv==1.2.3`
- **Frontend:** Server-rendered Django templates (`templates/`), CSS (`static/css/styles.css`), vanilla JavaScript (`static/js/main.js`) — no Node/Webpack/React build step

## 3. Project Folder Structure
```text
daily-brew-intern-assignment/
├── manage.py
├── requirements.txt
├── .env.example
├── .gitignore
├── AGENTS.md
├── AI_NOTES.md
├── README.md
├── ai-logs/                        # Machine-exported & scrubbed session logs + summary index
├── daily_brew/                     # Django project package (settings, URLs, dashboard & sidebar views)
├── brew_buddy/                     # Part B AI assistant app
│   ├── kb/                         # 15 standalone JSON KB documents (01..15)
│   ├── kb_loader.py                # JSON loading, schema validation, full-KB formatting
│   ├── retrieval.py                # Tokenization, Hinglish aliases, relevance-thresholded top-k search
│   ├── baseline.py                 # Original full-KB prompt pipeline (kept isolated)
│   ├── improved.py                 # Top-3 retrieval + guardrails + SQLite order lookup
│   ├── llm_service.py              # google-genai SDK wrapper + MOCK mode fallback
│   ├── views.py / urls.py          # /brew-buddy/ HTML view & JSON /brew-buddy/ask/ endpoint
│   └── tests.py                    # Unit tests for KB, retrieval, guardrails, LLM, eval
├── eval/                           # 15-question Part B evaluation harness
│   ├── questions.txt               # Exactly 15 test questions (incl. Hinglish, angry, medical, unknown)
│   ├── expected.md                 # Grading rubric criteria
│   ├── run_eval.py                 # Live/MOCK evaluation runner, --grade, --summarize
│   ├── results_baseline.json       # Generated baseline outputs & real usage metadata
│   ├── results_improved.json       # Generated improved outputs & real usage metadata
│   └── evaluation_summary.json     # Computed comparison summary
├── order_tracking/                 # Part C ORM & operations module
│   ├── models.py                   # Order & Ticket models with SQLite indexes
│   ├── services.py                 # Search, date-based delay alerts, ticket alerts, reply drafts
│   ├── views.py / urls.py          # Tracking APIs, Customer Support UI & ticket POST endpoints
│   ├── generate_data.py            # Reproducible ~1,000-order dataset generator
│   ├── data/                       # Immutable orders.csv & tickets.csv + generated_*.csv
│   ├── management/commands/import_csv.py
│   ├── migrations/
│   └── tests.py                    # ORM, CSV importer, API, delay, ticket & view tests
├── templates/                      # base.html, home.html, brew_buddy/, order_tracking/, pages/
├── static/                         # css/styles.css and js/main.js (no build pipeline)
└── screenshots/                    # Captured UI reference PNGs
```

## 4. Backend & Frontend Architecture
- **Routing (`daily_brew/urls.py`):**
  - `/` (`daily_brew.views.home`): Operations Dashboard with live SQLite KPIs, revenue bars, daily sales, recent orders/tickets.
  - `/order-tracking/` + `/order-tracking/api/{search,dashboard,suggest-reply}/`: Order lookup UI and JSON APIs. Keep separate from Customer Support.
  - `/customer-support/` + `/customer-support/tickets/create/` + `/customer-support/tickets/<ticket_id>/status/`: Ticket queue, multiple-open-ticket alerts, and editable draft responses.
  - `/brew-buddy/` + `/brew-buddy/ask/`: Chatbot UI and JSON endpoint supporting `improved` and `baseline` pipelines plus follow-up `previous_question` state.
  - `/knowledge-base/`, `/analytics/`, `/products/`, `/settings/`: Read-only operational views backed by live KB files, ORM aggregates, and environment configuration status.
  - Global context processor (`daily_brew/context_processors.py:nav_alerts`) injects live SQLite open ticket & delay alert counts into the top navigation bar across all templates.
- **Frontend:** Server-rendered templates extend `templates/base.html` with a persistent dark sidebar, topbar search/notifications, responsive breakpoints (`1180px`, `940px`, `768px`, `520px`), and vanilla JS modules (`initNavigation`, `initBrewBuddy`, `initOrderTracking`, `initCustomerSupport`) in `static/js/main.js`.

## 5. Important Files & Responsibilities
- `daily_brew/settings.py`: Loads `.env` via `python-dotenv`, registers `brew_buddy` and `order_tracking`, configures SQLite and `CsrfViewMiddleware`.
- `brew_buddy/baseline.py` vs. `brew_buddy/improved.py`: Must remain strictly separate so evaluation compares full-KB vs. top-3 + guardrail approaches cleanly.
- `brew_buddy/llm_service.py`: Sole gateway to `google.genai.Client`; captures `prompt_token_count`, `candidates_token_count`, and `latency_ms`; falls back to `MOCK` when key is missing; scrubs keys from caught exception strings.
- `order_tracking/services.py`: Implements `search_orders` (newest-first via `-order_date`, `-id`), `build_suggested_reply` (4 statuses + explicit non-sent disclaimer), `get_dashboard_data`, and date-based `>7`-day delay logic.

## 6. Coding Conventions
- Keep views thin; place reusable lookup, alert, and formatting logic in `services.py`, `retrieval.py`, and `kb_loader.py`.
- Use Django ORM parameterized queries only—never write raw SQL string interpolation.
- In frontend JavaScript (`static/js/main.js`), construct dynamic DOM elements via `document.createElement` and `textContent`; avoid `innerHTML` with user- or API-supplied strings.
- Include concise docstrings on public functions/classes and avoid unnecessary external JS/CSS frameworks.
- Note for Windows + Python `3.14` + Django `4.2.30`: `django.test.Client` hits a known `copy(super())` `AttributeError` when capturing HTML template contexts; test HTML views via `RequestFactory` and JSON endpoints via `Client`.

## 7. Installation, Running & Testing Commands
- **Install dependencies:** `pip install -r requirements.txt`
- **Migrate SQLite database:** `python manage.py migrate`
- **Generate & import dataset:**
  - `python order_tracking/generate_data.py`
  - `python manage.py import_csv`
- **Start local server:** `python manage.py runserver` (open `http://127.0.0.1:8000/`)
- **Validate system & migrations:**
  - `python manage.py check`
  - `python manage.py makemigrations --check --dry-run`
- **Run test suite:** `python manage.py test -v 2` (`41` tests across `brew_buddy` and `order_tracking`)
- **Verify JS syntax (if Node is installed):** `node --check static/js/main.js`
- **Run Part B evaluation:**
  - `python eval/run_eval.py`
  - `python eval/run_eval.py --grade`
  - `python eval/run_eval.py --summarize`

## 8. Gemini API Configuration
- Read from `.env`:
  - `GEMINI_API_KEY`: Real Google AI Studio key for live calls. If unset or matching `PLACEHOLDER_KEYS` in `brew_buddy/llm_service.py`, Brew Buddy runs in `MOCK` mode (`input_tokens: None`, `output_tokens: None`).
  - `GEMINI_MODEL` (optional): Defaults to `gemini-3.5-flash-lite`.
- Free tier enforces `15` requests/minute (`RPM`), so `eval/run_eval.py` paces live requests by `4.2s` and retries transient `429`/`503` errors.

## 9. Database Information
- SQLite file: `db.sqlite3` (gitignored).
- Current seeded dataset: `1,000` `Order` rows and `160` `Ticket` rows.
- Required DB indexes defined in `order_tracking/models.py` (`0001_initial.py`):
  - `order_customer_phone_idx` (`Order.customer_phone`)
  - `order_id_idx` (`Order.order_id`)
  - `order_awb_idx` (`Order.awb`)
  - `ticket_customer_phone_idx` (`Ticket.customer_phone`)

## 10. Instructions for AI Coding Tools & Protected Artifacts
- **Do NOT modify or delete:**
  - Original sample CSVs: `order_tracking/data/orders.csv` and `order_tracking/data/tickets.csv`.
  - Baseline isolation: never merge `brew_buddy/baseline.py` into `improved.py`.
  - Module separation: keep **Order Tracking** (`/order-tracking/`) and **Customer Support** (`/customer-support/`) as separate sidebar modules per user direction.
  - Existing SQLite records (`1,000` orders, `160` tickets) and existing user UI styling (`static/css/styles.css`) unless explicitly asked.
  - Never invent token counts, latencies, billing costs, or hardcoded dashboard statistics. Always preserve real `null` values in `MOCK` mode.

## 11. Security Rules (Mandatory)
- **Never commit, log, or paste `.env` or any real `GEMINI_API_KEY` / `DJANGO_SECRET_KEY`** into code, JSON evaluation artifacts, README, screenshots, or `ai-logs/`.
- Keep `.env` and `db.sqlite3` listed in `.gitignore`.
- Preserve `CsrfViewMiddleware` on all `POST` endpoints (`brew-buddy/ask/`, `customer-support/tickets/create/`, `customer-support/tickets/<id>/status/`). Do not add `@csrf_exempt`.
- Preserve `resolved_key` scrubbing inside `brew_buddy/llm_service.py` error handling so SDK network exceptions cannot reflect the API key back to the UI.
