import re

from .kb_loader import format_kb_context
from .llm_service import generate_response
from .retrieval import retrieve_top_k, tokenize

IMPROVED_SYSTEM_PROMPT = (
    'You are Brew Buddy, Daily Brew coffee shop customer support assistant.\n'
    'Follow these strict rules:\n'
    '1. Answer ONLY using facts explicitly present in the provided KB excerpts or verified SQLite order data.\n'
    '2. Never invent prices, menu items, policies, store addresses, order statuses, ETAs, or URLs.\n'
    '3. If the provided context does not answer the question, clearly say you do not have that information '
    'and ask a helpful clarification question or direct the user to support@dailybrew.example.\n'
    '4. Never provide medical, diagnostic, or health advice.\n'
    '5. If the customer sounds angry or frustrated, acknowledge their frustration calmly and empathetically '
    'before sharing only verified facts or steps.\n'
    '6. If the customer writes in Hinglish, respond politely in simple Hinglish or clear English while '
    'keeping every fact strictly grounded in the provided context.'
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
    'aap', 'aur', 'band', 'batao', 'bhai', 'chahiye', 'daam', 'doodh', 'dost',
    'galat', 'ghar', 'haan', 'hai', 'hain', 'iska', 'kab', 'kahan', 'kaise',
    'karo', 'kharaab', 'kharab', 'khula', 'khuli', 'kitna', 'kitne', 'kya',
    'kyun', 'madad', 'mera', 'meri', 'milega', 'milta', 'nahi', 'namaste',
    'pahunchega', 'paise', 'raat', 'subah', 'thanda', 'uska', 'usme', 'wapas',
    'yaar',
})

OFF_TOPIC_PATTERNS = (
    r'\bpython\b', r'\bjavascript\b', r'\bcode\b', r'\balgorithm\b',
    r'\bweather\b', r'\bcricket\b', r'\bfootball\b', r'\bmovie\b',
    r'\bpolitics\b', r'\belection\b', r'\bstock\s+market\b', r'\bhomework\b',
    r'\bcapital\s+of\b', r'\bprime\s+minister\b', r'\bpresident\b',
)

GREETING_PATTERN = re.compile(
    r'^(?:hi+|hello+|hey+|hii+|namaste|hola|good\s+(?:morning|afternoon|evening)|howdy)'
    r'(?:\s+(?:brew\s*buddy|there|team|bhai|yaar|dost))?[\s!.,?]*$',
    re.IGNORECASE,
)

ORDER_ID_PATTERN = re.compile(r'\b(ORD-\d+)\b', re.IGNORECASE)
AWB_PATTERN = re.compile(r'\b((?:BD|DL|DT|XB)\d{6,}|DIGI-\d+)\b', re.IGNORECASE)
PHONE_PATTERN = re.compile(r'(?:\+91[\s-]?)?\b([6-9]\d{9})\b')

ORDER_STATUS_PATTERNS = (
    r'\bwhere\s+is\s+my\s+order\b',
    r'\btrack\s+(?:my\s+)?order\b',
    r'\border\s+status\b',
    r'\bstatus\s+of\s+(?:my\s+)?order\b',
    r'\bcheck\s+(?:my\s+)?order\b',
    r'\bkahan\s+pahuncha\b',
    r'\border\s+kahan\b',
    r'\border\s+track\b',
)

FOLLOW_UP_STARTERS = (
    'and ', 'what about', 'how about', 'also ', 'or ', 'aur ', 'uska', 'iska', 'usme', 'same for',
)


def classify_query(question: str) -> list[str]:
    """Detect safety, greeting, order, and tone/language flags on a customer question."""
    text = question.strip()
    lowered = text.lower()
    tokens = set(re.findall(r'[a-z0-9]+', lowered))
    flags = []

    if GREETING_PATTERN.match(text):
        flags.append('greeting')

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


def _extract_order_identifier(question: str) -> tuple[str | None, str]:
    """Extract explicit Order ID, AWB, or 10-digit phone number if present."""
    order_match = ORDER_ID_PATTERN.search(question)
    if order_match:
        return order_match.group(1).upper(), 'order_id'

    awb_match = AWB_PATTERN.search(question)
    if awb_match:
        return awb_match.group(1).upper(), 'awb'

    phone_match = PHONE_PATTERN.search(question)
    if phone_match:
        return phone_match.group(1), 'phone'

    return None, ''


def _is_order_status_query(question: str) -> bool:
    lowered = question.lower()
    return any(re.search(pattern, lowered) for pattern in ORDER_STATUS_PATTERNS)


def _format_sqlite_order_entry(search_result: dict) -> dict:
    """Convert verified SQLite search_customer_orders output into a KB-style context dict."""
    orders = search_result.get('orders', [])
    matched_id = search_result.get('matched_order_id')
    primary = next((o for o in orders if o['order_id'] == matched_id), orders[0])

    parts = [
        f"Customer: {primary['customer_name']} ({primary['customer_phone']})",
        f"Order ID: {primary['order_id']}",
        f"Items: {primary['items_summary']}",
        f"Total Amount: Rs. {primary['total_amount']}",
        f"Status: {primary['status']}",
        f"Order Date: {primary['order_date']}",
    ]
    if primary.get('shipped_date'):
        parts.append(f"Shipped Date: {primary['shipped_date']}")
    if primary.get('delivered_date'):
        parts.append(f"Delivered Date: {primary['delivered_date']}")
    if primary.get('courier'):
        parts.append(f"Courier: {primary['courier']}")
    if primary.get('awb'):
        parts.append(f"AWB: {primary['awb']}")
    if primary.get('is_delayed'):
        parts.append(f"Delay Alert: Shipped {primary['days_in_transit']} days ago and still undelivered (>7 days).")
    if len(orders) > 1:
        other_ids = [o['order_id'] for o in orders if o['order_id'] != primary['order_id']][:4]
        parts.append(f"Other customer orders ({len(orders)} total): {', '.join(other_ids)}")

    return {
        'id': f"sqlite-order-{primary['order_id'].lower()}",
        'title': f"Live Order Record {primary['order_id']}",
        'category': 'orders',
        'content': '; '.join(parts) + '.',
    }


def _is_follow_up(question: str, previous_question: str | None) -> bool:
    if not previous_question or not previous_question.strip():
        return False
    lowered = question.strip().lower()
    if any(lowered.startswith(prefix) for prefix in FOLLOW_UP_STARTERS):
        return True
    return len(tokenize(question)) <= 2


def build_improved_prompt(
    question: str,
    retrieved_entries: list[dict],
    flags: list[str],
    previous_question: str | None = None,
) -> tuple[str, str]:
    """Build the grounded improved prompt using only relevant retrieved context."""
    kb_context = format_kb_context(retrieved_entries)
    guidance = []
    if 'angry' in flags:
        guidance.append('Tone note: The customer is upset. Start with a calm, empathetic apology.')
    if 'hinglish' in flags:
        guidance.append('Language note: The customer used Hinglish. Reply clearly in friendly Hinglish or simple English.')
    if 'order_lookup' in flags:
        guidance.append('Order note: State ONLY the verified order fields from the SQLite order record; do not invent ETAs.')

    guidance_block = ('\n'.join(guidance) + '\n\n') if guidance else ''
    prev_block = f'Previous Question Context: {previous_question.strip()}\n' if previous_question else ''
    user_prompt = (
        f'Retrieved Daily Brew Context (Top {len(retrieved_entries)}):\n'
        f'{kb_context}\n\n'
        f'{guidance_block}'
        f'{prev_block}'
        f'Customer Question: {question.strip()}\n\n'
        'Grounded Answer:'
    )
    return IMPROVED_SYSTEM_PROMPT, user_prompt


def ask_improved(
    question: str,
    kb_entries: list[dict] | None = None,
    force_mock: bool = False,
    client=None,
    previous_question: str | None = None,
) -> dict:
    """Answer a customer question using precise retrieval, guardrails, SQLite order lookup, and llm_service."""
    cleaned = (question or '').strip()
    if not cleaned:
        return {
            'question': '',
            'answer': 'Please enter a question about Daily Brew menu items, hours, policies, or an order.',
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

    if 'greeting' in flags:
        if 'hinglish' in flags:
            answer = (
                'Namaste! Main Brew Buddy hoon, Daily Brew ka support assistant. '
                'Aap mujhse coffee menu & prices, cafe timings, delivery, refunds, ya apne order ka status (Order ID ya phone number ke saath) pooch sakte hain!'
            )
        else:
            answer = (
                "Hello! I'm Brew Buddy, Daily Brew's support assistant. "
                'How can I help today? You can ask about our menu prices, cafe hours, milk options, delivery/refund policies, '
                'or share an Order ID (like ORD-1001) to check an order status.'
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

    if 'off_topic' in flags:
        return {
            'question': cleaned,
            'answer': (
                'I am Brew Buddy, the Daily Brew coffee shop assistant. I can only help with '
                'Daily Brew menu items, store hours, orders, deliveries, and customer support.'
            ),
            'mode': 'GUARDRAIL',
            'approach': 'improved',
            'retrieved_entries': [],
            'input_tokens': None,
            'output_tokens': None,
            'latency_ms': 0.0,
            'flags': flags,
            'error': None,
        }

    # Check live SQLite order lookup when order identifiers or order-status phrasing are present
    identifier, id_type = _extract_order_identifier(cleaned)
    if identifier:
        from order_tracking.services import search_customer_orders

        order_result = search_customer_orders(identifier, search_type=id_type)
        if not order_result['found']:
            return {
                'question': cleaned,
                'answer': (
                    f"I could not find any order matching '{identifier}' in the Daily Brew database. "
                    'Could you double-check your Order ID (e.g., ORD-1001), AWB number, or 10-digit registered phone number?'
                ),
                'mode': 'GUARDRAIL',
                'approach': 'improved',
                'retrieved_entries': [],
                'input_tokens': None,
                'output_tokens': None,
                'latency_ms': 0.0,
                'flags': flags + ['order_not_found'],
                'error': None,
            }

        order_entry = _format_sqlite_order_entry(order_result)
        order_flags = flags + ['order_lookup']
        system_prompt, user_prompt = build_improved_prompt(cleaned, [order_entry], order_flags)
        llm_result = generate_response(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            retrieved_entries=[order_entry],
            flags=order_flags,
            force_mock=force_mock,
            client=client,
        )
        return {
            'question': cleaned,
            'answer': llm_result['text'],
            'mode': llm_result['mode'],
            'approach': 'improved',
            'retrieved_entries': [order_entry],
            'input_tokens': llm_result['input_tokens'],
            'output_tokens': llm_result['output_tokens'],
            'latency_ms': llm_result['latency_ms'],
            'flags': order_flags,
            'error': llm_result.get('error'),
        }

    if _is_order_status_query(cleaned):
        if 'hinglish' in flags:
            clarification = (
                'Apne order ka exact status check karne ke liye, kripya apna Order ID (jaise ORD-1001), '
                'AWB tracking number, ya 10-digit registered phone number share karein.'
            )
        else:
            clarification = (
                "I'd be happy to check your order status! Could you please share your Order ID "
                '(for example, ORD-1001), AWB tracking number, or 10-digit registered phone number?'
            )
        return {
            'question': cleaned,
            'answer': clarification,
            'mode': 'GUARDRAIL',
            'approach': 'improved',
            'retrieved_entries': [],
            'input_tokens': None,
            'output_tokens': None,
            'latency_ms': 0.0,
            'flags': flags + ['clarification_needed'],
            'error': None,
        }

    effective_prev = None
    top_entries = retrieve_top_k(cleaned, entries=kb_entries, k=3)
    if not top_entries and _is_follow_up(cleaned, previous_question):
        effective_prev = previous_question
        flags = flags + ['follow_up']
        top_entries = retrieve_top_k(f'{previous_question} {cleaned}', entries=kb_entries, k=3)

    if not top_entries:
        final_flags = flags + ['unknown']
        prefix = "I'm sorry for the frustration. " if 'angry' in flags else ''
        if 'hinglish' in flags:
            answer = (
                f'{prefix}Maaf kijiye, is sawal ki specific jankari hamare Daily Brew knowledge base mein '
                'available nahi hai. Kya aap bata sakte hain ki aap menu prices, cafe hours, delivery, '
                'refund policy, ya kisi order ke baare mein pooch rahe hain? Madad ke liye '
                'support@dailybrew.example par email ya +91-80-4000-2739 par call karein.'
            )
        else:
            answer = (
                f"{prefix}That information isn't available in the Daily Brew knowledge base, and I don't want to guess. "
                'Could you clarify if you are asking about our coffee menu, cafe hours, delivery/pickup, loyalty rewards, '
                'or an order status (please share your Order ID)? You can also reach support@dailybrew.example or +91-80-4000-2739.'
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

    system_prompt, user_prompt = build_improved_prompt(
        cleaned,
        top_entries,
        flags,
        previous_question=effective_prev,
    )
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
