import re

STOPWORDS = {
    'a', 'an', 'and', 'are', 'as', 'at', 'be', 'by', 'can', 'do', 'does', 'event',
    'events', 'for', 'from', 'get', 'have', 'how', 'i', 'if', 'in', 'is', 'it',
    'me', 'my', 'of', 'on', 'or', 'our', 'please', 'tell', 'that', 'the', 'their',
    'there', 'this', 'to', 'us', 'we', 'what', 'which', 'will', 'with', 'you',
    'your', 'about',
}

SYNONYM_GROUPS = [
    {'date', 'day', 'when', 'calendar', 'schedule'},
    {'time', 'timing', 'timings', 'start', 'starts', 'begin', 'begins', 'end', 'ends', 'hours', 'open', 'opens'},
    {'venue', 'location', 'where', 'place', 'address', 'hall', 'auditorium', 'room', 'building'},
    {'accessibility', 'accessible', 'wheelchair', 'elevator', 'lift', 'ramp', 'mobility'},
    {'register', 'registration', 'signup', 'sign', 'enroll', 'ticket', 'pass', 'fee', 'fees', 'cost', 'price', 'capacity', 'seat', 'seats'},
    {'certificate', 'certificates', 'certification', 'completion', 'participation', 'document', 'proof'},
    {'entry', 'checkin', 'check', 'bring', 'carry', 'required', 'requirements', 'badge', 'id', 'card', 'verification'},
]

TOKEN_TO_SYNONYMS: dict[str, set[str]] = {}
for group in SYNONYM_GROUPS:
    for word in group:
        TOKEN_TO_SYNONYMS[word] = group


def _tokenize(text: str) -> set[str]:
    words = re.findall(r'[a-z0-9]+', (text or '').lower())
    return {w for w in words if len(w) >= 2 and w not in STOPWORDS}


def _expand_tokens(tokens: set[str]) -> set[str]:
    expanded = set(tokens)
    for token in tokens:
        if token in TOKEN_TO_SYNONYMS:
            expanded.update(TOKEN_TO_SYNONYMS[token])
        elif token.endswith('s') and token[:-1] in TOKEN_TO_SYNONYMS:
            expanded.update(TOKEN_TO_SYNONYMS[token[:-1]])
    return expanded


def retrieve_relevant_faqs(
    approved_faqs: list[dict],
    *,
    user_message: str,
    recent_turns: list[dict] | None = None,
    top_k: int = 5,
) -> list[dict]:
    """
    Score and retrieve only relevant approved & active FAQ entries for the event.
    Combines current query tokens with recent user-turn context for short follow-ups.
    """
    if not approved_faqs:
        return []

    query_tokens = _tokenize(user_message)
    expanded_query = _expand_tokens(query_tokens)

    # For short follow-up questions (e.g., "What about the timing?"), include recent user context
    context_tokens: set[str] = set()
    if recent_turns and len(query_tokens) <= 5:
        for turn in recent_turns:
            if turn.get('role') == 'user':
                context_tokens.update(_tokenize(turn.get('content', '')))
    expanded_context = _expand_tokens(context_tokens)

    scored: list[tuple[float, int, dict]] = []
    for faq in approved_faqs:
        q_tokens = _tokenize(faq.get('question', ''))
        kw_tokens = _tokenize(faq.get('keywords', '') or '')
        cat_tokens = _tokenize(faq.get('category', ''))
        ans_tokens = _tokenize(faq.get('answer', ''))

        score = 0.0
        for tok in expanded_query:
            if tok in kw_tokens:
                score += 3.0
            if tok in q_tokens:
                score += 2.5
            if tok in cat_tokens:
                score += 2.0
            if tok in ans_tokens:
                score += 1.0

        # Direct exact keyword bonus
        for tok in query_tokens:
            if tok in kw_tokens or tok in q_tokens:
                score += 1.5

        # Gentle context tie-breaker only if current query has at least minimal relevance or follow-up phrasing
        if score > 0 and expanded_context:
            for tok in expanded_context:
                if tok in kw_tokens or tok in cat_tokens:
                    score += 0.5

        if score > 0:
            scored.append((score, -int(faq.get('display_order', 0)), faq))

    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [item[2] for item in scored[:top_k]]
