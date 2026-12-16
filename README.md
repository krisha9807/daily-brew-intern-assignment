# Daily Brew — Brew Buddy AI & Customer Support Suite

Daily Brew is a Django-based customer operations platform combining **Brew Buddy AI** (a grounded customer support assistant powered by a 15-article JSON knowledge base, deterministic safety guardrails, live SQLite order lookup, and Gemini API integration) with **Order Tracking** and **Customer Support** modules backed by SQLite and Django ORM.

---

## Key Features

- **Operations Dashboard (`/`):** Real-time SQLite KPIs (`Total Orders`, `Delivered Orders`, `Pending Orders`, `Support Tickets`), revenue breakdown by order status, recent daily sales bars, support ticket summary, priority delayed-shipment list, and quick module launch cards.
- **Brew Buddy AI (`/brew-buddy/`):**
  - Strictly separated `brew_buddy/baseline.py` (full-KB prompt) and `brew_buddy/improved.py` (top-3 keyword/Hinglish retrieval + guardrails).
  - Relevance gating (`MIN_RELEVANCE_SCORE = 3.0`, `RELATIVE_SCORE_RATIO = 0.40`) prevents unrelated KB context injection and returns clarification fallbacks when information is missing.
  - Safe handling for `medical`, `off_topic`, `unknown`, `angry`, `greeting`, Hinglish queries, follow-up `previous_question` context, and live SQLite order status lookups (`ORD-xxxx`, AWB, or 10-digit phone).
  - Live Gemini token & latency tracking via `google-genai`, with deterministic `MOCK` fallback when `GEMINI_API_KEY` is absent or placeholder.
- **Order Tracking (`/order-tracking/`):** Search by customer phone, Order ID, or AWB; customer order history sorted newest first; shipment status badges (`PACKED`, `SHIPPED`, `DELIVERED`, `RETURNED`); date-calculated `>7`-day delayed shipment alerts; and editable status-based reply drafts.
- **Customer Support (`/customer-support/`):** Create support tickets linked to customer orders, filter/update ticket statuses (`Open`, `Pending`, `Resolved`), view multiple-open-ticket escalation alerts (`>1` open ticket per customer), and edit/copy draft customer replies (draft-only; no automatic email or SMS transmission).
- **Management Views (`/knowledge-base/`, `/analytics/`, `/products/`, `/settings/`):** Read-only operational views showing loaded KB articles, ORM analytics, catalog summaries, and environment configuration state.

---

## Technology Stack

- **Backend:** Python `3.14.7`, Django `4.2.30`, SQLite (`db.sqlite3`)
- **AI SDK:** `google-genai==2.21.0` (`gemini-3.5-flash-lite`)
- **Environment:** `python-dotenv==1.2.3`
- **Frontend:** Server-rendered Django templates, plain CSS (`static/css/styles.css`), vanilla JavaScript (`static/js/main.js`)

---

## Prerequisites

- **Python 3.11+** (verified on Python `3.14.7`) and `pip`
- **Git** (optional if cloning)
- **Gemini API Key** from Google AI Studio (optional — Brew Buddy works in deterministic `MOCK` mode without an API key)

---

## Quick Setup (< 5 Minutes)

### 1. Clone & Install Dependencies

```powershell
cd daily-brew-intern-assignment

# Create and activate virtual environment
python -m venv .venv
.venv\Scripts\Activate.ps1

# Install exact dependencies
pip install -r requirements.txt
```

### 2. Configure Environment Variables (`.env.example`)

Copy `.env.example` to `.env` (`.env` is gitignored and must never be committed):

```powershell
Copy-Item .env.example .env
```

Edit `.env`:

```env
DJANGO_SECRET_KEY=replace-with-a-secure-secret-key
DEBUG=True
ALLOWED_HOSTS=127.0.0.1,localhost
GEMINI_API_KEY=replace-with-your-gemini-api-key
```

- Set `GEMINI_API_KEY` to a valid Google AI Studio key for live Gemini responses (`API` mode).
- Leave `GEMINI_API_KEY` blank or as the placeholder to run offline in `MOCK` mode.
- Optional: set `GEMINI_MODEL=gemini-3.5-flash-lite` to override the default model.

### 3. Run Database Migrations & Seed Data

```powershell
# Apply SQLite migrations (creates tables and 4 search indexes)
python manage.py migrate

# Optional: regenerate ~1,000 reproducible orders & tickets (sample CSVs remain preserved)
python order_tracking/generate_data.py

# Import CSV records into SQLite safely (skips duplicates and invalid rows)
python manage.py import_csv
```

> Note: A populated `db.sqlite3` (`1,000` orders, `160` tickets) or CSV pipeline regenerates cleanly from `generate_data.py` + `import_csv`. Original sample rows in `order_tracking/data/orders.csv` and `order_tracking/data/tickets.csv` remain untouched.

### 4. Start the Application

```powershell
python manage.py runserver
```

Open in your browser:
- **Operations Dashboard:** `http://127.0.0.1:8000/`
- **Order Tracking:** `http://127.0.0.1:8000/order-tracking/`
- **Customer Support:** `http://127.0.0.1:8000/customer-support/`
- **Brew Buddy AI:** `http://127.0.0.1:8000/brew-buddy/`

---

## Running Tests & Evaluation

### System & Automated Test Suite (`41` Tests)

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test -v 2
```

### 15-Question Part B Evaluation

```powershell
# Run all 15 questions (eval/questions.txt) through baseline & improved pipelines
python eval/run_eval.py

# Grade answers manually against eval/expected.md and update eval/evaluation_summary.json
python eval/run_eval.py --grade
python eval/run_eval.py --summarize
```

---

## Knowledge Base & Gemini Integration

- **Knowledge Base (`brew_buddy/kb/`):** `15` validated JSON files (`01_store_hours.json` to `15_contact_escalation.json`) loaded via `brew_buddy/kb_loader.py`.
- **Retrieval (`brew_buddy/retrieval.py`):** Scores articles on exact phrases, keywords, title/category hits, content overlap, and `HINGLISH_ALIASES`, enforcing `MIN_RELEVANCE_SCORE = 3.0` and `RELATIVE_SCORE_RATIO = 0.40` (top `3` max) so out-of-scope questions fall back cleanly instead of stuffing irrelevant context.
- **Gemini SDK (`brew_buddy/llm_service.py`):** Uses `google.genai.Client` (`gemini-3.5-flash-lite`, `temperature=0.2`), extracts actual `prompt_token_count`, `candidates_token_count`, and elapsed `latency_ms`, scrubs API keys from caught error messages (`[REDACTED]`), and reports `null` token/cost metrics in `MOCK` mode rather than fabricating usage.

---

## Evaluation Results (Baseline vs. Improved)

Measured across the 15 prompts in `eval/questions.txt` using `gemini-3.5-flash-lite` (pricing basis in `eval/run_eval.py`: `\$0.30 / 1M` input tokens, `\$2.50 / 1M` output tokens; recorded in `eval/evaluation_summary.json`):

| Metric | Baseline (`baseline.py`) | Improved — Run 1 (Before Tuning) | Improved — Run 2 (Final Verified) |
|---|---|---|---|
| Questions Evaluated | 15 | 15 | 15 |
| Execution Breakdown | 15 `API`, 0 errors | 11 `API`, 3 `GUARDRAIL`, 1 `API_ERROR` | 12 `API`, 3 `GUARDRAIL`, 0 errors |
| Average Input Tokens / Question | `1,346.60` | `310.13` | `273.27` |
| Average Output Tokens / Question | `59.93` | `43.00` | `46.33` |
| Est. Cost / 1,000 Questions (USD) | `\$0.5538` | `\$0.2005` | `\$0.1978` |
| Average API Latency (ms) | `7,206.98` | `3,367.68` | `6,807.15` *(0 ms on 3 guardrails)* |
| Answer Quality (`eval/expected.md`) | `15/15` | `14/15` (1 transient `503`) | `15/15` |

- Improved retrieval + deterministic guardrails reduced average input tokens by **79.7%** (`1,346.60` -> `273.27`) and estimated per-1,000-question paid-tier cost by **64.3%** (`\$0.5538` -> `\$0.1978`).

---

## API Cost Audit (Target Budget: Under ₹200 Total)

### 1. Verified Logged Token Consumption
From saved JSON evaluation runs (`eval/results_baseline.json`, `eval/results_improved.json`, earlier commit `f737192`) and recorded interactive verification logs (`4` calls logged during session checks):

| Recorded Source | Live API Calls | Input Tokens | Output Tokens | Paid-Tier Equiv. (`\$0.30/1M` in, `\$2.50/1M` out) |
|---|---:|---:|---:|---:|
| Eval Run 1 (`f737192`, Baseline 14 + Improved 11) | 25 | 23,502 | 1,493 | `\$0.01078` |
| Eval Run 2 (`eval/results_*.json`, Baseline 15 + Improved 12) | 27 | 24,298 | 1,594 | `\$0.01127` |
| Recorded Interactive Smoke Tests (4 logged queries) | 4 | 1,643 | 168 | `\$0.00091` |
| **Combined Verified Logged API Usage** | **56** | **49,443** | **3,255** | **`\$0.02297`** (~**₹1.95–₹2.07** at ₹85–₹90/USD) |

### 2. Spend Classification
- **Verified Billing Tier Evidence:** During unpaced evaluation testing (`Step 534`), the Gemini API returned `429 RESOURCE_EXHAUSTED` citing quota metric `generativelanguage.googleapis.com/generate_content_free_tier_requests` (`limit: 15`, `gemini-3.5-flash-lite`). This verifies the project ran on the **Gemini API Free Tier**, where per-token API charges are **₹0**.
- **Estimated Equivalent Spend (if billed at paid rates):** The `49,443` logged input tokens and `3,255` logged output tokens equal **`\$0.02297`** (~**₹1.95–₹2.07**). Even accounting for multiple test runs, the per-token cost magnitude is under **₹5**.
- **Unknown / Unavailable Spend:** Ad-hoc manual browser queries run outside the logged evaluation sweeps and the external Google AI Studio billing console invoice itself were not exported into this workspace. Because the external billing dashboard is unverified here, total billed account spend is reported transparently as **verified Free Tier (`₹0` quota) + `\$0.023` logged-token equivalent (~₹2), with external AI Studio billing ledger marked unavailable/unverified**.

---

## Screenshots

Captured UI screenshots from the implemented slate/teal workspace (`screenshots/`):

### Operations Dashboard (Desktop)
![Operations Dashboard Desktop](screenshots/dashboard-desktop.png)

### Brew Buddy AI (Desktop)
![Brew Buddy AI Desktop](screenshots/brew-buddy-desktop.png)

### Customer Support & Reply Drafts (Desktop)
![Customer Support Desktop](screenshots/support-desktop.png)

### Operations Dashboard (Mobile)
![Operations Dashboard Mobile](screenshots/dashboard-mobile.png)

---

## Known Limitations

- **Draft-Only Customer Replies:** `/customer-support/` generates editable customer replies with a **Copy Response** button; no SMTP email or SMS provider is connected, so messages are never automatically sent.
- **Gemini Free Tier RPM Limit:** Free-tier `gemini-3.5-flash-lite` limits bursts to `15` RPM; `eval/run_eval.py` inserts a `4.2s` delay between live calls to prevent `429` quota errors.
- **Single-Turn Backend Storage for Brew Buddy:** Follow-up context (`previous_question`) is carried in client session state rather than persisted conversation history tables in SQLite.
- **Sample Data Origin:** Because original assignment CSV/PDF files were absent from the initial directory, realistic sample KB articles and reproducible CSV seeds were created to satisfy all schema, indexing, and functional constraints.
- **Python 3.14 + Django 4.2.30 `test.Client` Signal Bug:** HTML view tests use `RequestFactory` alongside `Client` JSON endpoint tests and live `runserver` verification.
- **Internal Support Desk Access:** Core support/operations pages are open for local desk use without user login walls (while `/admin/` uses Django authentication and all `POST` endpoints enforce CSRF tokens).

---

## What I Would Improve With Another Week of Development

1. **Role-Based Authentication & Audit Trail:** Add staff login (`@login_required`) and persist ticket status changes + edited reply audit logs with staff timestamps.
2. **Real Email/WhatsApp/SMS Draft Dispatch Adapter:** Add a configurable SMTP or webhook notification service (behind explicit human confirmation) alongside an opt-in sandbox queue.
3. **Persistent Multi-Turn Chat Sessions & Semantic Embeddings:** Store Brew Buddy conversation threads in SQLite and upgrade keyword retrieval with lightweight hybrid BM25 / embedding re-ranking while preserving deterministic safety guardrails.
4. **CI Pipeline & Automated Browser Tests:** Add GitHub Actions running `manage.py check`, `manage.py test`, `node --check`, static secret scanning, and Playwright desktop/mobile E2E checks on every commit.
