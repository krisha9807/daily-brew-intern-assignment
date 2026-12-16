from .kb_loader import format_kb_context, load_kb_entries
from .llm_service import generate_response

BASELINE_SYSTEM_PROMPT = (
    'You are Brew Buddy, a helpful customer support assistant for Daily Brew coffee shop. '
    'Answer the customer question using the full Daily Brew knowledge base provided below.'
)


def build_baseline_prompt(question: str, kb_entries: list[dict] | None = None) -> tuple[str, str, list[dict]]:
    """Build the full-KB baseline prompt without retrieval filtering or guardrails."""
    entries = kb_entries if kb_entries is not None else load_kb_entries()
    kb_context = format_kb_context(entries)
    user_prompt = (
        f'Knowledge Base:\n{kb_context}\n\n'
        f'Customer Question: {question.strip()}\n\n'
        'Answer:'
    )
    return BASELINE_SYSTEM_PROMPT, user_prompt, entries


def ask_baseline(question: str, kb_entries: list[dict] | None = None, force_mock: bool = False) -> dict:
    """Answer a question using the original full-KB baseline prompt approach."""
    if not question or not question.strip():
        return {
            'question': question,
            'answer': 'Please enter a question for Brew Buddy.',
            'mode': 'GUARDRAIL',
            'approach': 'baseline',
            'retrieved_entries': [],
            'input_tokens': None,
            'output_tokens': None,
            'latency_ms': 0.0,
            'flags': ['empty'],
        }

    system_prompt, user_prompt, entries = build_baseline_prompt(question, kb_entries=kb_entries)
    llm_result = generate_response(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        retrieved_entries=entries,
        flags=[],
        force_mock=force_mock,
    )
    return {
        'question': question.strip(),
        'answer': llm_result['text'],
        'mode': llm_result['mode'],
        'approach': 'baseline',
        'retrieved_entries': entries,
        'input_tokens': llm_result['input_tokens'],
        'output_tokens': llm_result['output_tokens'],
        'latency_ms': llm_result['latency_ms'],
        'flags': [],
        'error': llm_result.get('error'),
    }
