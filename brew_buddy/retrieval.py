import re

from .kb_loader import load_kb_entries

STOP_WORDS = frozenset({
    'a', 'an', 'and', 'are', 'as', 'at', 'be', 'by', 'can', 'do', 'does',
    'for', 'from', 'how', 'i', 'in', 'is', 'it', 'me', 'my', 'of', 'on',
    'or', 'our', 'please', 'tell', 'that', 'the', 'this', 'to', 'we',
    'what', 'when', 'where', 'which', 'who', 'why', 'with', 'you', 'your',
    'hai', 'hain', 'kya', 'ko', 'ka', 'ki', 'ke', 'se', 'mein', 'me',
    'aap', 'mera', 'meri', 'mere', 'hum', 'tum', 'yeh', 'woh', 'bhai',
    'yaar', 'aur', 'par', 'bhi', 'nahi', 'haan',
})

HINGLISH_ALIASES = {
    'kab': ('hours', 'timing', 'open', 'close'),
    'khula': ('open', 'hours', 'timing'),
    'khuli': ('open', 'hours', 'timing'),
    'band': ('close', 'hours'),
    'kitna': ('price', 'cost'),
    'kitne': ('price', 'cost'),
    'doodh': ('milk', 'dairy'),
    'paise': ('refund', 'price', 'money'),
    'wapas': ('refund', 'return'),
    'galat': ('wrong', 'incorrect'),
    'kharaab': ('damaged', 'bad', 'issue'),
    'kharab': ('damaged', 'bad', 'issue'),
    'thanda': ('cold', 'iced'),
    'ghar': ('delivery', 'shipping'),
    'pahunchega': ('delivery', 'shipping'),
    'milega': ('pickup', 'menu', 'available'),
    'milta': ('pickup', 'menu', 'available'),
    'madad': ('help', 'support', 'contact'),
}


def tokenize(text: str) -> list[str]:
    """Extract lowercase alphanumeric tokens without common stop words."""
    tokens = re.findall(r'[a-z0-9]+', text.lower())
    return [tok for tok in tokens if tok not in STOP_WORDS and len(tok) > 1]


def expand_query_tokens(query: str) -> set[str]:
    """Tokenize query and add English equivalents for common Hinglish words."""
    raw_tokens = re.findall(r'[a-z0-9]+', query.lower())
    expanded = set(tokenize(query))
    for tok in raw_tokens:
        if tok in HINGLISH_ALIASES:
            expanded.update(HINGLISH_ALIASES[tok])
    return expanded


def score_entry(query: str, query_tokens: set[str], entry: dict) -> float:
    """Compute a deterministic keyword-based relevance score for a KB entry."""
    if not query_tokens:
        return 0.0

    normalized_query = query.lower()
    score = 0.0

    for kw in entry.get('keywords', []):
        kw_lower = kw.lower()
        if ' ' in kw_lower and kw_lower in normalized_query:
            score += 5.0
        else:
            kw_tokens = set(tokenize(kw_lower))
            overlap = query_tokens & kw_tokens
            if overlap:
                score += 3.0 * len(overlap)

    title_tokens = set(tokenize(entry.get('title', '')))
    score += 2.0 * len(query_tokens & title_tokens)

    category_tokens = set(tokenize(entry.get('category', '')))
    score += 1.5 * len(query_tokens & category_tokens)

    content_tokens = set(tokenize(entry.get('content', '')))
    score += 0.75 * len(query_tokens & content_tokens)

    return score


MIN_RELEVANCE_SCORE = 1.5


def retrieve_top_k(query: str, entries: list[dict] | None = None, k: int = 3) -> list[dict]:
    """Return up to top k KB entries ranked by keyword relevance score."""
    if not query or not query.strip() or k <= 0:
        return []

    kb_entries = entries if entries is not None else load_kb_entries()
    query_tokens = expand_query_tokens(query)

    scored = []
    for index, entry in enumerate(kb_entries):
        relevance = score_entry(query, query_tokens, entry)
        if relevance >= MIN_RELEVANCE_SCORE:
            scored.append((relevance, -index, entry))

    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [item[2] for item in scored[:k]]
