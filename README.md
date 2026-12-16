# Daily Brew — Customer Support & Order Tracking

Django web application featuring **Brew Buddy** (AI customer support chatbot with keyword retrieval, guardrails, and Gemini/MOCK support) and **Order Tracking** (customer lookup, date-based delay alerts, open-ticket alerts, and editable reply drafts), backed by SQLite, HTML, CSS, and vanilla JavaScript.

## Features

### Part B — Brew Buddy (`brew_buddy/`)
- **Knowledge Base (`brew_buddy/kb/`):** 15 validated JSON knowledge base files loaded and checked via `brew_buddy/kb_loader.py`.
- **Separate Baseline vs. Improved Prompts:**
  - `brew_buddy/baseline.py`: Full-KB prompt approach preserved separately.
  - `brew_buddy/improved.py`: Top-3 keyword retrieval (`brew_buddy/retrieval.py`) with Hinglish term expansion and guardrails for `medical`, `off_topic`, `unknown`, `angry`, and `hinglish` queries.
- **Gemini & MOCK Integration (`brew_buddy/llm_service.py`):** Uses the `google-genai` SDK with `GEMINI_API_KEY` from `.env`, tracks actual `prompt_token_count`, `candidates_token_count`, and latency in API mode, and falls back to `MOCK` mode (with `null` token metrics) when no key is configured.
- **Web UI:** Server-rendered chatbot page at `/brew-buddy/` with progressive-enhancement JSON endpoint `/brew-buddy/ask/`.

### Part C — Order Tracking (`order_tracking/`)
- **SQLite Models & Indexes (`order_tracking/models.py`):** `Order` and `Ticket` models with database indexes on `customer_phone`, `order_id`, `awb`, and ticket `customer_phone`.
- **Reproducible Data & Safe CSV Import:** `order_tracking/generate_data.py` generates 1,000 orders and 160 tickets (`generated_orders.csv`, `generated_tickets.csv`) while preserving the base `orders.csv` and `tickets.csv` samples. `python manage.py import_csv` skips duplicates and invalid CSV rows safely.
- **Search & Order History (`order_tracking/services.py`):** Search by phone, order ID, or AWB (resolving order ID / AWB to the customer's phone) and display all customer orders sorted newest first.
- **Editable Suggested Replies:** Generates status-specific drafts (`packed`, `shipped`, `delivered`, `returned`) with courier/AWB details in an editable `<textarea>`, explicitly marked as a draft without fake message sending.
- **Dynamic Alerts & Live Dashboard:** Computes `>7` day undelivered shipped orders via date arithmetic and flags customers with `>1` open tickets using live ORM queries at `/order-tracking/` and `/order-tracking/api/*`.

## Installation & Setup

```powershell
# 1. Create and activate a virtual environment (recommended)
python -m venv .venv
.venv\Scripts\Activate.ps1

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure environment variables
Copy-Item .env.example .env
# Edit .env and set DJANGO_SECRET_KEY and GEMINI_API_KEY (optional; runs in MOCK mode without a key)

# 4. Run database migrations
python manage.py migrate

# 5. Generate ~1,000 orders and import CSV data into SQLite
python order_tracking/generate_data.py
python manage.py import_csv

# 6. Start the development server
python manage.py runserver
```

Open `http://127.0.0.1:8000/` to navigate between **Brew Buddy** (`/brew-buddy/`) and **Order Tracking** (`/order-tracking/`).

## Useful Commands
- Run all automated tests: `python manage.py test -v 2`
- Run Django system checks: `python manage.py check`
- Run Part B evaluation: `python eval/run_eval.py`
- Interactive manual grading against `eval/expected.md`: `python eval/run_eval.py --grade`
- Recompute evaluation summary after grading: `python eval/run_eval.py --summarize`
- Import custom CSVs: `python manage.py import_csv --orders path\to\orders.csv --tickets path\to\tickets.csv`

## Part B Evaluation Results

Evaluation runs the 15 questions in `eval/questions.txt` through both `brew_buddy/baseline.py` and `brew_buddy/improved.py`, generating `eval/results_baseline.json`, `eval/results_improved.json`, and `eval/evaluation_summary.json`.

### Current Run Status: MOCK Mode
No `GEMINI_API_KEY` is configured in `.env`, so all LLM calls ran in `MOCK` mode (`api_configured: false`). All LLM token, cost, and latency metrics are marked unavailable rather than estimated, and quality scores remain pending manual grading against `eval/expected.md`.

| Metric | Baseline (`baseline.py`) | Improved (`improved.py`) |
|---|---|---|
| Questions Evaluated | 15 | 15 |
| Execution Breakdown | 15 `MOCK` | 12 `MOCK`, 3 `GUARDRAIL` |
| Average Input Tokens | Unavailable (`MOCK` mode) | Unavailable (`MOCK` mode) |
| Average Output Tokens | Unavailable (`MOCK` mode) | Unavailable (`MOCK` mode) |
| Estimated Cost / 1,000 Questions (`gemini-2.5-flash` @ \$0.30/1M in, \$2.50/1M out) | Unavailable (`MOCK` mode) | Unavailable (`MOCK` mode) |
| Average Latency (ms) | Unavailable (`MOCK` mode) | Unavailable (`MOCK` mode) |
| Good Answers (out of 15) | Pending manual grading | Pending manual grading |

## Known Limitations
- **MOCK Mode Active:** Live Gemini API calls and live token/cost/latency measurements were not collected because `GEMINI_API_KEY` is not set in `.env`. API token/latency tracking was tested using a mocked `google-genai` client.
- **Unverified Assignment Reference Files:** Neither the assignment PDF nor original `orders.csv` / `tickets.csv` files were present in the workspace, so standard sample Daily Brew KB entries, baseline prompt wording, and sample CSV datasets were authored to match all stated requirements.
- **Keyword Retrieval Scope:** `brew_buddy/retrieval.py` uses deterministic keyword/alias scoring rather than vector embeddings; unseen Hinglish slang not in `HINGLISH_ALIASES` relies on shared English nouns or the LLM when API mode is enabled.
- **Python 3.14 + Django 4.2.30 Test Client Note:** Django's `test.Client` template signal hits a Python 3.14 `copy(super())` bug on HTML renders, so HTML view tests use `RequestFactory` while JSON API tests use `Client` and live routes are verified against `runserver`.
