import os
import time
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_MODEL = 'gemini-3.5-flash-lite'
PLACEHOLDER_KEYS = frozenset({
    '',
    'replace-with-your-gemini-api-key',
    'your-gemini-api-key-here',
    'your_api_key_here',
})


def get_gemini_api_key() -> str:
    """Load and return GEMINI_API_KEY from .env or environment."""
    load_dotenv(BASE_DIR / '.env', override=False)
    return os.getenv('GEMINI_API_KEY', '').strip()


def get_gemini_model() -> str:
    """Load and return the configured Gemini model name."""
    load_dotenv(BASE_DIR / '.env', override=False)
    return os.getenv('GEMINI_MODEL', DEFAULT_MODEL).strip() or DEFAULT_MODEL


def is_api_configured(api_key: str | None = None) -> bool:
    """Return True when a non-placeholder GEMINI_API_KEY is available."""
    key = (api_key if api_key is not None else get_gemini_api_key()).strip()
    return bool(key) and key not in PLACEHOLDER_KEYS


def _build_mock_answer(
    user_prompt: str,
    retrieved_entries: list[dict] | None,
    flags: list[str] | None,
) -> str:
    """Build a strictly KB-grounded deterministic response in MOCK mode."""
    entries = retrieved_entries or []
    flag_set = set(flags or [])

    if not entries:
        prefix = ''
        if 'angry' in flag_set:
            prefix = "I'm sorry for the frustration you're experiencing. "
        if 'hinglish' in flag_set:
            return (
                f"{prefix}[MOCK] Maaf kijiye, is sawal ki jankari hamare Daily Brew knowledge base mein "
                'available nahi hai. Kripya support@dailybrew.example par email karein ya '
                '+91-80-4000-2739 par call karein.'
            )
        return (
            f"{prefix}[MOCK] I don't have that information in the Daily Brew knowledge base. "
            'Please contact support@dailybrew.example or call +91-80-4000-2739 for assistance.'
        )

    parts = []
    if 'angry' in flag_set:
        parts.append("I'm really sorry for the trouble you've had. Here is what I can share from our policy:")
    elif 'hinglish' in flag_set:
        parts.append('Ji bilkul, Daily Brew knowledge base ke mutabiq:')

    for entry in entries[:3]:
        parts.append(f"{entry['title']}: {entry['content']}")

    return '[MOCK] ' + ' '.join(parts)


def generate_response(
    system_prompt: str,
    user_prompt: str,
    retrieved_entries: list[dict] | None = None,
    flags: list[str] | None = None,
    force_mock: bool = False,
    api_key: str | None = None,
    model_name: str | None = None,
    client=None,
) -> dict:
    """Generate a response via Gemini API or MOCK mode when API key is unavailable."""
    resolved_key = (api_key if api_key is not None else get_gemini_api_key()).strip()
    resolved_model = (model_name if model_name is not None else get_gemini_model()).strip()

    if force_mock or (client is None and not is_api_configured(resolved_key)):
        start = time.perf_counter()
        mock_text = _build_mock_answer(user_prompt, retrieved_entries, flags)
        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
        return {
            'text': mock_text,
            'mode': 'MOCK',
            'model': 'mock',
            'input_tokens': None,
            'output_tokens': None,
            'latency_ms': latency_ms,
            'error': None,
        }

    start = time.perf_counter()
    try:
        from google import genai
        from google.genai import types

        active_client = client if client is not None else genai.Client(api_key=resolved_key)
        config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=0.2,
        )
        response = active_client.models.generate_content(
            model=resolved_model,
            contents=user_prompt,
            config=config,
        )
        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)

        usage = getattr(response, 'usage_metadata', None)
        input_tokens = getattr(usage, 'prompt_token_count', None) if usage is not None else None
        output_tokens = getattr(usage, 'candidates_token_count', None) if usage is not None else None
        text = (getattr(response, 'text', None) or '').strip()

        return {
            'text': text or 'No response text was returned by the model.',
            'mode': 'API',
            'model': resolved_model,
            'input_tokens': input_tokens,
            'output_tokens': output_tokens,
            'latency_ms': latency_ms,
            'error': None,
        }
    except Exception as exc:
        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
        err_msg = str(exc)
        if resolved_key:
            err_msg = err_msg.replace(resolved_key, '[REDACTED]')
        return {
            'text': 'Unable to complete the Gemini API request right now. Please check your API key or try again.',
            'mode': 'API_ERROR',
            'model': resolved_model,
            'input_tokens': None,
            'output_tokens': None,
            'latency_ms': latency_ms,
            'error': err_msg,
        }
