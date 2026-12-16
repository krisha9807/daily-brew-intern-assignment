import re

from .kb_loader import load_kb_entries

STOP_WORDS = frozenset({
    'a', 'an', 'and', 'are', 'as', 'at', 'be', 'by', 'can', 'do', 'does',
    'for', 'from', 'how', 'i', 'in', 'is', 'it', 'me', 'my', 'of', 'on',
    'or', 'our', 'please', 'tell', 'that', 'the', 'this', 'to', 'we',
    'what', 'when', 'where', 'which', 'who', 'why', 'with', 'you', 'your',
    'daily', 'brew', 'available', 'offer', 'have', 'has', 'get', 'want',
    'hai', 'hain', 'kya', 'ko', 'ka', 'ki', 'ke', 'se', 'mein', 'me',
    'aap', 'mera', 'meri', 'mere', 'hum', 'tum', 'yeh', 'woh', 'bhai',
    'yaar', 'aur', 'par', 'bhi', 'nahi', 'haan', 'toh', 'ho',
})

HINGLISH_ALIASES = {
    'kab': ('hours', 'timing'),
    'khula': ('open',),
    'khuli': ('open',),
    'band': ('close',),
    'subah': ('hours',),
    'raat': ('hours',),
    'kitna': ('price',),
    'kitne': ('price',),
    'daam': ('price',),
    'doodh': ('milk',),
    'paise': ('refund',),
    'wapas': ('refund',),
    'galat': ('wrong',),
    'kharaab': ('damaged',),
    'kharab': ('damaged',),
    'thanda': ('cold',),
    'ghar': ('delivery',),
    'pahunchega': ('delivery',),
    'milega': ('available',),
    'milta': ('available',),
    'madad': ('support',),
    'batao': ('menu',),
}

MIN_RELEVANCE_SCORE = 3.0
RELATIVE_SCORE_RATIO = 0.40


def tokenize(text: str) -> list[str]:
    """Extract lowercase alphanumeric tokens without common stop words."""
    tokens = re.findall(r'[a-z0-9]+', text.lower())
    return [tok for tok in tokens if tok not in STOP_WORDS and len(tok) > 1]


def expand_query_tokens(query: str) -> set[str]:
    """Tokenize query and add English equivalents for common Hinglish words."""
    lowered = query.lower()
    raw_tokens = re.findall(r'[a-z0-9]+', lowered)
    expanded = set(tokenize(query))
    for tok in raw_tokens:
        if tok in ('kitna', 'kitne') and re.search(r'\bkitn[ae]\s+(?:din|time|samay|minutes?)\b', lowered):
            expanded.update(('delivery', 'shipping', 'days'))
            continue
        if tok in HINGLISH_ALIASES:
            expanded.update(HINGLISH_ALIASES[tok])
    return expanded


def score_entry(query: str, query_tokens: set[str], entry: dict) -> float:
    """Compute a deterministic keyword-based relevance score for a KB entry."""
    if not query_tokens:
        return 0.0

    normalized_query = query.lower()
    score = 0.0
    matched_kw_tokens = set()

    for kw in entry.get('keywords', []):
        kw_lower = kw.lower()
        if ' ' in kw_lower and kw_lower in normalized_query:
            score += 5.5
            matched_kw_tokens.update(tokenize(kw_lower))
        else:
            kw_tokens = set(tokenize(kw_lower))
            overlap = query_tokens & kw_tokens
            if overlap:
                fresh = overlap - matched_kw_tokens
                if fresh:
                    score += 3.0 * len(fresh)
                    matched_kw_tokens.update(fresh)

    title_tokens = set(tokenize(entry.get('title', '')))
    score += 2.0 * len(query_tokens & title_tokens)

    category_tokens = set(tokenize(entry.get('category', '')))
    score += 1.5 * len(query_tokens & category_tokens)

    # Only add light content overlap when at least one keyword/title/category matched
    if score > 0:
        content_tokens = set(tokenize(entry.get('content', '')))
        score += 0.5 * len(query_tokens & content_tokens)

    return round(score, 2)


def retrieve_with_scores(
    query: str,
    entries: list[dict] | None = None,
    k: int = 3,
    min_score: float = MIN_RELEVANCE_SCORE,
    relative_ratio: float = RELATIVE_SCORE_RATIO,
) -> list[tuple[float, dict]]:
    """Return up to top k (score, entry) pairs that pass absolute and relative confidence thresholds."""
    if not query or not query.strip() or k <= 0:
        return []

    kb_entries = entries if entries is not None else load_kb_entries()
    query_tokens = expand_query_tokens(query)

    scored = []
    for index, entry in enumerate(kb_entries):
        relevance = score_entry(query, query_tokens, entry)
        if relevance >= min_score:
            scored.append((relevance, -index, entry))

    if not scored:
        return []

    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    top_score = scored[0][0]
    cutoff = max(min_score, top_score * relative_ratio)

    filtered = [(rel, entry) for rel, _, entry in scored if rel >= cutoff]
    return filtered[:k]


def retrieve_top_k(query: str, entries: list[dict] | None = None, k: int = 3) -> list[dict]:
    """Return up to top k relevant KB entries filtered by absolute and relative confidence thresholds."""
    return [entry for _, entry in retrieve_with_scores(query, entries=entries, k=k)]
