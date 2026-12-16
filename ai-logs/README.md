# AI Development Logs

This directory documents the AI coding tools used while building and auditing the Daily Brew project (`daily-brew-intern-assignment`).

## Contents and Sources

1. **[antigravity_transcript.md](antigravity_transcript.md)** *(Primary Exported Session Log)*
   - **Source:** Programmatically exported from the Google Antigravity raw session log (`.system_generated/logs/transcript.jsonl`, Conversation ID `d7a10d9c-435c-44d4-a6d1-21df42a906cf`).
   - **Date Range:** `2026-12-16` (`05:54:54Z` to ongoing audit turns on `2026-12-16`).
   - **Scope:** Preserves verbatim user prompts (Turns `1–39`), tool call traces, non-zero command exit errors, and assistant replies. Secrets and API key patterns were automatically scrubbed (`[REDACTED_SECRET]` / `[REDACTED_API_KEY]`).
   - **Authenticity Note:** Generated directly from machine-recorded JSONL session logs rather than rewritten from memory.

2. **[session_log.md](session_log.md)** *(Reconstructed Chronological Index — NOT an Original Export)*
   - **Source:** Human/agent-compiled milestone summary referencing the Antigravity transcript, Git commit history (`6d6f6dd`, `f737192`, `5666288`), and `REDESIGN_REPORT.md` (`2026-12-16`).
   - **External Tool Note:** An interface redesign and headless Chromium screenshot pass documented in `../REDESIGN_REPORT.md` ran in a separate external Linux/container workspace (`/home/ubuntu/brew-buddy/`); its raw chat export was not available in the workspace and is **not** fabricated here.

## Hygiene Policy
- No `.env` values, `GEMINI_API_KEY` tokens, or raw credentials are stored in `ai-logs/`.
- Do not treat reconstructed summary notes as raw model transcripts.
