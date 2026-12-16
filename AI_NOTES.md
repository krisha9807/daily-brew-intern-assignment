# AI_NOTES.md

Notes on AI-assisted development during the Daily Brew internship assignment, documenting three genuine mistakes caught and resolved during implementation and one independent engineering decision.

## Three Genuine AI Mistakes Caught and Fixed

### 1. Weak Single-Word Content Overlap Bypassing Unknown-Question Guardrail
- **What went wrong:** The first version of `brew_buddy/retrieval.py` returned any KB entry with `score > 0`. During testing, the unknown-product query `"Do you sell branded ceramic travel mugs with solar chargers?"` matched `13_beans_brewing_guide.json` (`score = 0.75`) purely on the generic verb `"sell"` inside the content text.
- **Impact:** `test_unknown_question_triggers_guardrail` failed because `ask_improved` returned `MOCK` with a coffee-bean entry instead of triggering the `unknown` guardrail.
- **Fix:** Added `MIN_RELEVANCE_SCORE = 1.5` in `brew_buddy/retrieval.py` so a lone weak content-token overlap no longer qualifies as a match, while keyword (`+3.0`), title (`+2.0`), category (`+1.5`), and multi-token content matches still pass.

### 2. Django 4.2 `test.Client` Failure on Python 3.14 Template Rendering
- **What went wrong:** `BrewBuddyViewsTests.test_chatbot_page_get_and_post` initially used Django's `Client().get()` and `assertContains()` to test HTML views.
- **Impact:** On Python 3.14.7 with Django 4.2.30, Django's `store_rendered_templates` test signal calls `copy(context)` on `RequestContext`, raising `AttributeError: 'super' object has no attribute 'dicts' and no __dict__ for setting new attributes`.
- **Fix:** Switched HTML view tests in `brew_buddy/tests.py` and `order_tracking/tests.py` to invoke view functions directly via `RequestFactory` (which bypasses the `Client` template-copy hook), kept `Client` for JSON endpoints, and verified rendered HTML routes against `manage.py runserver` directly.

### 3. Windows PowerShell & Sandbox Assumptions During Server Verification
- **What went wrong:** Two environment assumptions failed during verification:
  1. Initial server verification used `Start-Process` with a fixed `Start-Sleep -Seconds 2` inside the sandbox, causing `Invoke-WebRequest : Unable to connect to the remote server` because sandboxed loopback binding was isolated/unready.
  2. Secret scanning initially invoked `rg` (`ripgrep`), which is not installed in the Windows environment.
- **Impact:** Both verification commands exited with code `1`.
- **Fix:** Replaced the fixed sleep with a polling HTTP readiness loop (`--noreload` with explicit `WorkingDirectory`) run outside the sandbox for port binding, and replaced `rg` with a standard Python `pathlib` + `re` scanner across all tracked files.

## One Genuine Independent Engineering Decision

### Separating Deterministic Guardrails & Non-Fabricated MOCK Metrics from LLM Calls
- **Decision:** Instead of routing every query—including `medical`, `off_topic`, and `unknown` queries—through the LLM prompt and estimating fake token counts or latency in `MOCK` mode, I implemented deterministic pre-retrieval/empty-retrieval guardrails in `brew_buddy/improved.py` (`mode="GUARDRAIL"`) and explicit `None` (`null` in JSON) token/cost reporting in `brew_buddy/llm_service.py` and `eval/run_eval.py` whenever `MOCK` mode is active.
- **Why:**
  1. Deterministic guardrails guarantee zero hallucination on medical dosage questions and out-of-KB queries even before an LLM call is made.
  2. Returning `null` for unavailable token/cost/latency metrics in `MOCK` mode ensures `eval/evaluation_summary.json` and `README.md` never fabricate provider usage or cost savings.
  3. Similarly, `order_tracking/generate_data.py` writes to `generated_orders.csv` and `generated_tickets.csv` rather than overwriting `orders.csv` and `tickets.csv`, keeping original sample records immutable on disk.
