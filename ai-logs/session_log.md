# Chronological AI Development Summary (Reconstructed Index)

> **Important Source Note:** This file is a reconstructed milestone index summarizing recorded engineering events across tools. For the authentic chronological prompt-and-tool transcript, see [antigravity_transcript.md](antigravity_transcript.md).

- **Project:** `daily-brew-intern-assignment`
- **Primary Development Date:** `2026-12-16`
- **Git Commits Verified in Repo:** `6d6f6dd` (`11:15:48 +0530`), `f737192` (`13:49:05 +0530`), `5666288` (version 1)

## Recorded Milestones

1. **Django Project & Dual-App Scaffolding** *(Antigravity, ~05:54–05:59 UTC)*
   - Created `daily_brew`, `brew_buddy`, `order_tracking`, `requirements.txt`, `.env.example`, `.gitignore`, `AGENTS.md`, and initial home routing.
   - Configured SQLite (`db.sqlite3`) and initial migrations.

2. **Part B — Knowledge Base, Retrieval, Guardrails & Gemini SDK** *(Antigravity, ~05:59–06:03 UTC & ~09:30 UTC)*
   - Authored 15 structured JSON KB articles in `brew_buddy/kb/` (`01_store_hours.json` through `15_contact_escalation.json`).
   - Built separate `brew_buddy/baseline.py` (full KB prompt) and `brew_buddy/improved.py` (top-3 keyword/alias retrieval + guardrails), plus `brew_buddy/llm_service.py` using `google-genai` (`gemini-3.5-flash-lite`) with `MOCK` fallback.
   - Added relevance thresholding (`MIN_RELEVANCE_SCORE = 3.0`, `RELATIVE_SCORE_RATIO = 0.40`), Hinglish aliases, SQLite live order lookup (`ORD-xxxx`, AWB, phone), and follow-up question context.

3. **Part B — 15-Question Evaluation & Cost/Latency Measurement** *(Antigravity, ~06:03 UTC, ~09:40 UTC, ~10:12 UTC)*
   - Built `eval/questions.txt` (15 prompts), `eval/expected.md`, and `eval/run_eval.py`.
   - Caught a `429 RESOURCE_EXHAUSTED` Free Tier quota failure (`15 RPM` limit) when blasting baseline requests without pacing; added rate-limit pacing (`4.2s`) and `429`/`503` retry logic.
   - Executed initial (`14/15` baseline, `11/15` improved) and clean (`15/15` baseline, `12 API + 3 GUARDRAIL` improved) live Gemini runs; recorded metrics in `eval/results_baseline.json`, `eval/results_improved.json`, and `eval/evaluation_summary.json`.

4. **Part C — ORM Models, Reproducible Data & Order/Support Modules** *(Antigravity, ~06:05–06:10 UTC & ~09:12–09:17 UTC)*
   - Defined `Order` and `Ticket` models with 4 explicit SQLite indexes (`customer_phone`, `order_id`, `awb`, ticket `customer_phone`).
   - Built `order_tracking/generate_data.py` (`1,000` orders, `160` tickets preserving sample records) and safe `import_csv` management command.
   - Implemented `order_tracking/services.py` (newest-first lookup, `>7`-day date-calculated shipment delay alerts, `>1` open ticket alerts, 4 draft-only reply generators).
   - User directed keeping **Order Tracking** (`/order-tracking/`) and **Customer Support** (`/customer-support/`) as separate modules rather than merging them.

5. **UI/UX Redesign & Responsive Polish** *(Antigravity ~08:24–08:55 UTC + External UI Redesign Session in `../REDESIGN_REPORT.md` ~16:39 IST)*
   - Upgraded from bare templates to a responsive SaaS dashboard layout with persistent sidebar navigation (`8` routes), KPI cards, charts, ticket queues, and `Brew Buddy` chat bubbles.
   - An external container session documented in `../REDESIGN_REPORT.md` applied the slate/teal (`#172A3A` / `#22B8A6` / `#F2F6F8`) palette and captured 4 PNG screenshots under `../screenshots/` (no raw chat log from that external tool was supplied).

6. **End-to-End Testing, Security Fixes & Final Audit** *(Antigravity, ~10:22–11:50 UTC)*
   - Audited all routes (`200`), Django checks (`0 issues`), `41` unit tests (`OK`), JS XSS (`meta.innerHTML` -> `textContent`), and exception key redaction (`[REDACTED]` in `brew_buddy/llm_service.py`).
   - Expanded `AGENTS.md`, `AI_NOTES.md`, `ai-logs/`, and `README.md` with verified repository facts and transparent API cost accounting.
