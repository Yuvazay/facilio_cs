"""Small text helpers shared by stages."""

from __future__ import annotations

import re

NUM_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")
STOPWORDS = frozenset(
    [
        "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "had", "has", "have",
        "in", "into", "is", "it", "its", "of", "on", "or", "our", "the", "their", "them",
        "they", "this", "to", "was", "were", "with", "without",
    ]
)


def numbers(text: str) -> set[str]:
    """Every number in the text, normalised: commas and trailing dots removed."""
    out = set()
    for m in NUM_RE.findall(text):
        n = m.replace(",", "").rstrip(".")
        if n:
            out.add(n)
    return out


WORD_NUMBERS = {
    w: str(i) for i, w in enumerate(
        ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
         "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen",
         "nineteen", "twenty"])
} | {"thirty": "30", "forty": "40", "fifty": "50", "sixty": "60", "seventy": "70", "eighty": "80",
     "ninety": "90", "hundred": "100", "dozen": "12"}


def numbers_with_words(text: str) -> set[str]:
    """numbers() plus spelled-out ones: the brief may say 'sixty and thirty days'."""
    words = {WORD_NUMBERS[w] for w in re.findall(r"[a-z]+", text.lower()) if w in WORD_NUMBERS}
    return numbers(text) | words


def sentences(text: str) -> list[str]:
    """Split prose into sentences. Keeps 'e.g.' and decimals intact."""
    text = re.sub(r"\s+", " ", text.strip())
    if not text:
        return []
    # Also split after a closing quote or bracket: 'said "use it." The finance lead...'
    parts = re.split(r"(?:(?<=[.!?;])|(?<=[.!?;][\"”’)]))\s+(?=[A-Z0-9\"“(])", text)
    merged: list[str] = []
    for p in parts:
        if merged and re.search(r"\b(e\.g|i\.e|etc|vs|approx)\.$", merged[-1], re.I):
            merged[-1] += " " + p
        else:
            merged.append(p)
    return [p.strip() for p in merged if p.strip()]


def content_words(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9][a-z0-9'\-]*", text.lower())
    return {w.strip("'-") for w in words if w not in STOPWORDS and len(w) > 2}


def slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return s or "customer"
