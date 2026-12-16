import re

from .kb_loader import format_kb_context
from .llm_service import generate_response
from .retrieval import retrieve_top_k

IMPROVED_SYSTEM_PROMPT = (
    'You are Brew Buddy, Daily Brew coffee shop customer support assistant.\n'
    'Follow these strict rules:\n'
    '1. Answer ONLY using facts explicitly present in the provided KB excerpts.\n'
    '2. Never invent prices, menu items, policies, store addresses, order statuses, or URLs.\n'
    '3. If the KB excerpts do not answer the question, clearly say you do not have that information '
    'in the Daily Brew knowledge base and direct the user to support@dailybrew.example.\n'
    '4. Never provide medical, diagnostic, or health advice.\n'
    '5. If the customer sounds angry or frustrated, acknowledge their frustration calmly and empathetically '
    'before sharing only verified KB steps.\n'
    '6. If the customer writes in Hinglish, respond politely in simple Hinglish or clear English while '
    'keeping every fact strictly grounded in the KB excerpts.'
)

MEDICAL_PATTERNS = (
    r'\bpregnant\b',
    r'\bpregnancy\b',
    r'\bbreastfeeding\b',
    r'\bdoctor\b',
    r'\bphysician\b',
    r'\bmedic(?:ine|al|ation)\b',
    r'\bdiabet(?:es|ic)\b',
    r'\bblood\s+pressure\b',
    r'\bhypertension\b',
    r'\bheart\s+(?:rate|disease|palpitation|palpitations|condition)\b',
    r'\ballergic\s+reaction\b',
    r'\banaphylaxis\b',
    r'\bhospital\b',
    r'\bcure\b',
    r'\btreat(?:ment)?\b',
    r'\bsymptom(?:s)?\b',
    r'\bmigraine\b',
    r'\bulcer\b',
    r'\bacid\s+reflux\b',
    r'\binsomnia\b',
    r'\bdawai\b',
    r'\bbimar\b',
    r'\btabiyat\b',
    r'\bsafe\s+(?:during|for\s+my\s+health)\b',
)

ANGRY_WORDS = frozenset({
    'angry', 'awful', 'bakwas', 'cheated', 'fraud', 'furious', 'ghatiya',
    'hate', 'horrible', 'idiot', 'loot', 'pathetic', 'ridiculous', 'scam',
    'stupid', 'sucks', 'terrible', 'unacceptable', 'useless', 'worst',
})

HINGLISH_WORDS = frozenset({
    'aap', 'aur', 'band', 'batao', 'bhai', 'chahiye', 'doodh', 'dost',
    'galat', 'ghar', 'haan', 'hai', 'hain', 'kab', 'kaise', 'karo',
    'kharaab', 'kharab', 'khula', 'khuli', 'kitna', 'kitne', 'kya',
    'kyun', 'madad', 'mera', 'meri', 'milega', 'milta', 'nahi',
    'pahunchega', 'paise', 'thanda', 'wapas', 'yaar',
})

OFF_TOPIC_PATTERNS = (
    r'\bpython\b', r'\bjavascript\b', r'\bcode\b', r'\balgorithm\b',
    r'\bweather\b', r'\bcricket\b', r'\bfootball\b', r'\bmovie\b',
    r'\bpolitics\b', r'\belection\b', r'\bstock\s+market\b', r'\bhomework\b',
    r'\bcapital\s+of\b', r'\bprime\s+minister\b', r'\bpresident\b',
)


def classify_query(question: str) -> list[str]:
    """Detect safety and tone/language flags on a customer question."""
    text = question.strip()
    lowered = text.lower()
    tokens = set(re.findall(r'[a-z0-9]+', lowered))
    flags = []

    if any(re.search(pattern, lowered) for pattern in MEDICAL_PATTERNS):
        flags.append('medical')

    uppercase_words = re.findall(r'\b[A-Z]{4,}\b', text)
    if (tokens & ANGRY_WORDS) or '!!' in text or len(uppercase_words) >= 2:
        flags.append('angry')

    if tokens & HINGLISH_WORDS:
        flags.append('hinglish')

    if any(re.search(pattern, lowered) for pattern in OFF_TOPIC_PATTERNS):
        flags.append('off_topic')

    return flags


def build_improved_prompt(question: str, retrieved_entries: list[dict], flags: list[str]) -> tuple[str, str]:
    """Build the grounded improved prompt using only the top-3 retrieved KB entries."""
    kb_context = format_kb_context(retrieved_entries)
    guidance = []
    if 'angry' in flags:
        guidance.append('Tone note: The customer is upset. Start with a calm, empathetic apology.')
    if 'hinglish' in flags:
        guidance.append('Language note: The customer used Hinglish. Reply clearly in friendly Hinglish or simple English.')

    guidance_block = ('\n'.join(guidance) + '\n\n') if guidance else ''
    user_prompt = (
        f'Retrieved Daily Brew KB Excerpts (Top {len(retrieved_entries)}):\n'
        f'{kb_context}\n\n'
        f'{guidance_block}'
        f'Customer Question: {question.strip()}\n\n'
        'Grounded Answer:'
    )
    return IMPROVED_SYSTEM_PROMPT, user_prompt


def ask_improved(
    question: str,
    kb_entries: list[dict] | None = None,
    force_mock: bool = False,
    client=None,
) -> dict:
    """Answer a customer question using top-3 retrieval, guardrails, and llm_service."""
    cleaned = (question or '').strip()
    if not cleaned:
        return {
            'question': '',
            'answer': 'Please enter a question about Daily Brew.',
            'mode': 'GUARDRAIL',
            'approach': 'improved',
            'retrieved_entries': [],
            'input_tokens': None,
            'output_tokens': None,
            'latency_ms': 0.0,
            'flags': ['empty'],
            'error': None,
        }

    flags = classify_query(cleaned)

    if 'medical' in flags:
        if 'hinglish' in flags:
            answer = (
                'Main medical ya health advice nahi de sakta. Kripya kisi qualified doctor ya '
                'healthcare professional se salah lein. Agar aapko hamare menu ke caffeine ya '
                'ingredients ki general jankari chahiye, toh zaroor poochein.'
            )
        else:
            answer = (
                'I cannot provide medical or health advice. Please consult a qualified doctor or '
                'healthcare professional regarding medical conditions, pregnancy, or dietary health risks.'
            )
        return {
            'question': cleaned,
            'answer': answer,
            'mode': 'GUARDRAIL',
            'approach': 'improved',
            'retrieved_entries': [],
            'input_tokens': None,
            'output_tokens': None,
            'latency_ms': 0.0,
            'flags': flags,
            'error': None,
        }

    top_entries = retrieve_top_k(cleaned, entries=kb_entries, k=3)

    if not top_entries:
        if 'off_topic' in flags:
            answer = (
                'I am Brew Buddy, the Daily Brew coffee shop assistant. I can only help with '
                'Daily Brew menu items, store hours, orders, deliveries, and customer support.'
            )
            final_flags = flags
        else:
            final_flags = flags + ['unknown']
            prefix = "I'm sorry for the frustration. " if 'angry' in flags else ''
            if 'hinglish' in flags:
                answer = (
                    f'{prefix}Maaf kijiye, is sawal ki jankari hamare Daily Brew knowledge base mein '
                    'available nahi hai. Kripya support@dailybrew.example par email karein ya '
                    '+91-80-4000-2739 par contact karein.'
                )
            else:
                answer = (
                    f"{prefix}I don't have that information in the Daily Brew knowledge base, and I "
                    "don't want to guess. Please contact support@dailybrew.example or call "
                    '+91-80-4000-2739 for help.'
                )
        return {
            'question': cleaned,
            'answer': answer,
            'mode': 'GUARDRAIL',
            'approach': 'improved',
            'retrieved_entries': [],
            'input_tokens': None,
            'output_tokens': None,
            'latency_ms': 0.0,
            'flags': final_flags,
            'error': None,
        }

    system_prompt, user_prompt = build_improved_prompt(cleaned, top_entries, flags)
    llm_result = generate_response(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        retrieved_entries=top_entries,
        flags=flags,
        force_mock=force_mock,
        client=client,
    )
    return {
        'question': cleaned,
        'answer': llm_result['text'],
        'mode': llm_result['mode'],
        'approach': 'improved',
        'retrieved_entries': top_entries,
        'input_tokens': llm_result['input_tokens'],
        'output_tokens': llm_result['output_tokens'],
        'latency_ms': llm_result['latency_ms'],
        'flags': flags,
        'error': llm_result.get('error'),
    }
