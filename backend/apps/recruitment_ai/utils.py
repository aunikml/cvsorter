"""Shared constants, bounds and lightweight text/number helpers for Recruitment AI."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Iterable

from django.conf import settings

MIN_RESULT_LIMIT = 10

WORD_NUMBERS: dict[str, int] = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20,
}

STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "have", "will", "are",
    "our", "your", "you", "all", "can", "who", "best", "top", "show", "find",
    "candidates", "candidate", "cvs", "position", "role", "also", "well", "into",
}

DATE_SPAN_RE = re.compile(
    r"(19\d{2}|20\d{2})\s*(?:[-–—to]+)\s*(19\d{2}|20\d{2}|present|current|till\s*date|now)",
    re.I,
)
YEARS_MENTION_RE = re.compile(
    r"\b(\d{1,2}(?:\.\d)?)\+?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:experience|work)",
    re.I,
)

_QUERY_TOKEN_RE = re.compile(r"[A-Za-z0-9+#.-]+")


def get_default_result_limit() -> int:
    return int(getattr(settings, "RECRUITMENT_AI_DEFAULT_LIMIT", 10))


def get_max_result_limit() -> int:
    return int(getattr(settings, "RECRUITMENT_AI_MAX_LIMIT", 30))


def clamp_result_limit(raw_limit: Any, fallback: int | None = None) -> int:
    """Clamp result limits to the supported 10..RECRUITMENT_AI_MAX_LIMIT range."""
    default_limit = get_default_result_limit()
    try:
        val = int(raw_limit)
    except (TypeError, ValueError):
        val = fallback if fallback is not None else default_limit
    if val < MIN_RESULT_LIMIT:
        return MIN_RESULT_LIMIT
    return min(val, get_max_result_limit())


def parse_number_token(token: str) -> float | None:
    """Parse a digit string or supported number word (e.g. 'five') into a float."""
    cleaned = (token or "").strip().lower()
    if cleaned.isdigit():
        return float(cleaned)
    if cleaned in WORD_NUMBERS:
        return float(WORD_NUMBERS[cleaned])
    return None


def parse_top_count(text: str, default: int = 4) -> int:
    """Extract the requested comparison count (2..10) from phrases like 'top five' or 'top 3'."""
    lower = (text or "").lower()
    digit_match = re.search(r"\btop\s+(\d+)\b", lower)
    if digit_match:
        return max(2, min(10, int(digit_match.group(1))))
    word_match = re.search(r"\btop\s+([a-z]+)\b", lower)
    if word_match:
        parsed = parse_number_token(word_match.group(1))
        if parsed is not None:
            return max(2, min(10, int(parsed)))
    if "five" in lower:
        return 5
    if "three" in lower:
        return 3
    return default


def extract_terms(
    text: str,
    *,
    min_length: int = 2,
    limit: int | None = None,
    extra_stopwords: Iterable[str] = (),
) -> list[str]:
    """Lowercase, deduplicated, stopword-filtered term extraction shared across AI services."""
    stop = STOPWORDS | set(extra_stopwords)
    seen: set[str] = set()
    terms: list[str] = []
    for token in _QUERY_TOKEN_RE.findall((text or "").lower()):
        if len(token) < min_length or token in stop or token in seen:
            continue
        seen.add(token)
        terms.append(token)
        if limit is not None and len(terms) >= limit:
            break
    return terms


def estimate_years_from_text(text: str) -> float | None:
    """Estimate years of experience from explicit mentions or date ranges in CV text."""
    explicit = [float(m.group(1)) for m in YEARS_MENTION_RE.finditer(text or "")]
    if explicit:
        return round(max(explicit), 1)
    now_year = datetime.now().year
    spans: list[tuple[int, int]] = []
    for match in DATE_SPAN_RE.finditer(text or ""):
        start_y = int(match.group(1))
        end_raw = match.group(2).lower()
        end_y = now_year if not end_raw.isdigit() else int(end_raw)
        if 1970 <= start_y <= end_y <= now_year + 1:
            spans.append((start_y, end_y))
    if not spans:
        return None
    min_y = min(span[0] for span in spans)
    max_y = max(span[1] for span in spans)
    return float(min(max(max_y - min_y, 0), 45))
