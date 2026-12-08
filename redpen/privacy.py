"""Hide contact details before any text leaves the server."""

from __future__ import annotations

import re

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE = re.compile(r"(?<![\w@])\+?\d[\d\s().-]{7,}\d(?!\w)")


def mask(text: str) -> tuple[str, dict[str, int]]:
    """Replace email addresses and phone numbers with placeholders."""
    counts = {"emails": 0, "phones": 0}

    def _email(_m: re.Match) -> str:
        counts["emails"] += 1
        return "[email hidden]"

    def _phone(m: re.Match) -> str:
        digits = sum(ch.isdigit() for ch in m.group(0))
        if digits < 9:  # short numbers are prices, counts or dates, not phones
            return m.group(0)
        counts["phones"] += 1
        return "[phone hidden]"

    text = EMAIL.sub(_email, text)
    text = PHONE.sub(_phone, text)
    return text, counts
