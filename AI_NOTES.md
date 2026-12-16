# AI_NOTES.md

This document records verified AI mistakes, one genuine human product/engineering decision, and workflow reflections backed by actual project files and session logs in [ai-logs/antigravity_transcript.md](ai-logs/antigravity_transcript.md).

---

## A. Three Genuine AI Mistakes / Suboptimal Suggestions

### 1. Weak Single-Token Content Overlap Bypassing Unknown-Question Guardrail (`brew_buddy/retrieval.py`)
- **What the AI suggested or implemented:** The initial keyword retrieval implementation accepted any KB article with `score > 0`, adding `+0.75` for a single content-word match.
- **Why it was incorrect or suboptimal:** Generic English words such as `"sell"` matched unrelated coffee-bean guides (`13_beans_brewing_guide.json`, `score = 0.75`) for completely unsupported product questions like *"Do you sell branded ceramic travel mugs with solar chargers?"*. That caused the LLM pipeline to trigger instead of admitting the information was unavailable.
- **How the issue was discovered:** Failing unit test `test_unknown_question_triggers_guardrail` (recorded in session `Step 125`), and further manual inspection of top-3 scores across `eval/questions.txt` where low-scoring secondary articles leaked into prompts.
- **How it was tested:** Tested with `python manage.py test brew_buddy.tests` (`test_unknown_question_triggers_guardrail`, `test_retrieval_confidence_filters_unrelated_entries`, and `test_retrieve_top_k_off_topic_returns_empty`).
- **What correction was made:** Introduced an absolute relevance floor (`MIN_RELEVANCE_SCORE = 1.5`, later strengthened to `3.0`) plus a relative drop-off filter (`RELATIVE_SCORE_RATIO = 0.40`) in `brew_buddy/retrieval.py` so only genuinely relevant KB entries enter the prompt and unsupported questions receive an honest clarification fallback.
- **What was learned:** Even simple keyword retrieval needs both an absolute score floor and a relative score ratio; otherwise top-k selection forces irrelevant noise into the LLM context window.

### 2. Unpaced Sequential Gemini Calls Triggering Free-Tier `429` Quota Errors (`eval/run_eval.py`)
- **What the AI suggested or implemented:** The initial `eval/run_eval.py` script looped over all 15 questions back-to-back with no delay between live API calls and no retry handling for transient quota or capacity errors.
- **Why it was incorrect or suboptimal:** The configured Gemini Free Tier (`gemini-3.5-flash-lite`) enforces a `15` requests/minute (`RPM`) limit. Running 15 baseline calls followed immediately by improved calls exceeded the per-minute limit.
- **How the issue was discovered:** During live evaluation execution (`Step 534`, `2026-12-16T15:14:32+05:30`), Question 15 failed with `API_ERROR`: `429 RESOURCE_EXHAUSTED ... limit: 15, model: gemini-3.5-flash-lite ... generate_content_free_tier_requests`. Earlier unpaced runs also saw occasional `503` failures (`14/15` and `11/15` API completions).
- **How it was tested:** Re-ran `python eval/run_eval.py`, verified all 15 baseline calls (`15 API`, `0 errors`) and all 12 improved API calls (`12 API + 3 GUARDRAIL`, `0 errors`), and inspected `eval/results_baseline.json` and `eval/results_improved.json`.
- **What correction was made:** Added pacing between live API calls (`4.2s` delay when `is_api_configured()` is active) and transient retry handling for `429`/`503` responses in `eval/run_eval.py`.
- **What was learned:** Evaluation harnesses running against free-tier LLM APIs must account for rate limits cleanly instead of assuming unlimited burst throughput.

### 3. `innerHTML` DOM Rendering Sink & Unredacted Exception Text (`static/js/main.js`, `brew_buddy/llm_service.py`)
- **What the AI suggested or implemented:** When rendering Brew Buddy answer metadata in `static/js/main.js`, the frontend used `meta.innerHTML = ...`, and `brew_buddy/llm_service.py` returned `str(exc)` verbatim inside `API_ERROR['error']`.
- **Why it was incorrect or suboptimal:** Building metadata via `innerHTML` creates an avoidable DOM XSS pattern if rendered metadata ever includes unsanitized strings, and raw HTTP client exception messages in Python SDKs can sometimes echo request URLs or auth tokens if left unscrubbed.
- **How the issue was discovered:** Identified during the Phase 8 security & static code audit against `static/js/main.js` and `brew_buddy/llm_service.py`.
- **How it was tested:** Verified JavaScript syntax with `node --check static/js/main.js` and extended `GuardrailAndLLMServiceTests.test_api_error_surfaces_cleanly` in `brew_buddy/tests.py` to inject a fake secret (`secret-key-123`) inside a simulated exception and assert `[REDACTED]` replacement.
- **What correction was made:** Replaced `meta.innerHTML` with `document.createElement` + `textContent` nodes in `static/js/main.js` (bumping `main.js?v=16` in `templates/base.html`), and added `err_msg.replace(resolved_key, '[REDACTED]')` in `brew_buddy/llm_service.py`.
- **What was learned:** Automated static security checks should inspect frontend `innerHTML` sinks and exception reflection paths—not only `.env` files and SQL queries.

---

## B. One Independent Human Decision

### Keeping Order Tracking and Customer Support as Separate Operational Modules
- **What the AI suggested (implemented in Turn 31, `Step 465`):** Following an earlier request to unify views, the UI was structured as one merged `"Order & Customer Support"` page combining order lookup, ticket management, and suggested customer replies in a single workflow.
- **What decision the developer made instead (Turn 32, `Step 495`, `2026-12-16T09:17:17Z`):** The developer explicitly directed reverting the merge and maintaining **Order Tracking** (`/order-tracking/`) and **Customer Support** (`/customer-support/`) as **two separate sidebar modules and interfaces** backed by shared `Order` and `Ticket` SQLite records.
- **Why the alternative was better:**
  1. Logistics/tracking lookups (searching by phone, Order ID, or AWB and spotting `>7`-day delayed shipments) and support queue triage (filtering `Open`/`Pending`/`Resolved` tickets, handling customers with `>1` open ticket, and drafting status-based replies) serve distinct operational workflows.
  2. Keeping them separate avoids an overloaded single template while letting tickets link directly to their customer orders (`View Order` -> Order Tracking) through the shared database.
- **What trade-offs were considered:**
  - *Con:* Requires clicking between two sidebar pages instead of scrolling one long view.
  - *Pro:* Cleaner visual hierarchy, focused responsive layouts on desktop/mobile, independent Django view tests (`test_order_tracking_views_and_apis` and `test_customer_support_module_independently`), and shared relational consistency via SQLite foreign keys.

---

## C. Reflection

- **Where AI saved development time:** Quickly scaffolding the Django project layout (`daily_brew`, `brew_buddy`, `order_tracking`), authoring the 15 structured KB JSON entries, building reproducible CSV generation (`1,000` orders / `160` tickets), and generating repetitive unit test fixtures.
- **Where AI output required careful review:** Retrieval relevance edge cases (`MIN_RELEVANCE_SCORE`), Windows + Python 3.14 compatibility (`django.test.Client` template-context bug requiring `RequestFactory` for HTML views), rate-limit handling (`429`), frontend `innerHTML` safety, and verifying that `MOCK` metrics stayed strictly `null` instead of being estimated.
- **How functionality was tested independently:**
  - Ran `python manage.py check`, `python manage.py makemigrations --check --dry-run`, and `python manage.py test -v 2` (`41` passing tests).
  - Verified live HTTP `200` status codes, SQLite count parity (`1,000` orders, `160` tickets), JSON search/ticket mutations, guardrail triggers, and real `gemini-3.5-flash-lite` API token telemetry against a running `manage.py runserver`.
- **What could be improved in the development workflow:** Keep raw session logs continuously exported per tool/session (the external container UI redesign pass documented in `REDESIGN_REPORT.md` lacked an exported transcript), run headless browser console checks alongside HTTP checks on Windows by keeping Chrome debugging active, and enforce pre-commit security/JS checks automatically.
