"""Remove contact and payment details before any text is sent to an external
model. The model does not need them to triage a claim, so it never sees them."""

from __future__ import annotations

import re

PATTERNS = {
    "EMAIL": re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"),
    "PHONE": re.compile(r"(?:\+44\s?7\d{3}|\b07\d{3})\s?\d{3}\s?\d{3}\b"),
    "POSTCODE": re.compile(r"\b[A-Z]{1,2}\d[A-Z\d]?\s?\d[A-Z]{2}\b"),
    # 12+ digits, so ISO dates such as 2026-03-14 (8 digits) are left alone.
    "CARD_NUMBER": re.compile(r"\b(?:\d[ -]?){12,19}\b"),
}


def redact(text: str) -> tuple[str, dict[str, int]]:
    """Return the redacted text and how many items of each kind were removed."""
    counts: dict[str, int] = {}
    for label, pattern in PATTERNS.items():
        text, n = pattern.subn(f"[REDACTED {label}]", text)
        if n:
            counts[label] = n
    return text, counts
