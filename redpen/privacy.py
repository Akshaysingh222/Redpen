"""Hide personal and payment details before any text reaches the AI.

Order matters: the more specific patterns (UPI IDs, PAN, card numbers, Aadhaar)
run before the general phone pattern, so each is counted under the right name.
"""

from __future__ import annotations

import re

EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
UPI = re.compile(r"(?<![\w.@-])[\w.-]{2,}@[A-Za-z][A-Za-z0-9]{1,20}(?![\w@-]|\.\w)")       # name@okaxis, 98450xxxxx@ybl
PAN = re.compile(r"(?<![A-Za-z0-9])[A-Z]{5}\d{4}[A-Z](?![A-Za-z0-9])")
IFSC = re.compile(r"(?<![A-Za-z0-9])[A-Z]{4}0[A-Z0-9]{6}(?![A-Za-z0-9])")
ACCOUNT = re.compile(r"(?i)\b(?:a/?c|acc(?:ount)?)(?:\s*(?:no\.?|number|#))?\s*[:\-]?\s*(\d[\d\s-]{7,20}\d)")
CARD = re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)")
AADHAAR = re.compile(r"(?<![\d+])[2-9]\d{3}[ -]?\d{4}[ -]?\d{4}(?!\d)")
PHONE = re.compile(r"(?<![\w@])\+?\d[\d\s().-]{7,}\d(?!\w)")

KINDS = ("emails", "phones", "upi", "pan", "aadhaar", "cards", "bank")


def _luhn(digits: str) -> bool:
    total, alt = 0, False
    for ch in reversed(digits):
        d = int(ch)
        if alt:
            d = d * 2 - 9 if d > 4 else d * 2
        total += d
        alt = not alt
    return total % 10 == 0


def mask(text: str) -> tuple[str, dict[str, int]]:
    """Replace emails, phones, UPI IDs, PAN, Aadhaar, card and bank details with placeholders."""
    counts = {k: 0 for k in KINDS}

    def sub(pattern, kind, label, check=None, group=0):
        nonlocal text

        def _r(m: re.Match) -> str:
            if check and not check(m):
                return m.group(0)
            counts[kind] += 1
            if group:
                return m.group(0)[: m.start(group) - m.start(0)] + label
            return label
        text = pattern.sub(_r, text)

    digits = lambda m: re.sub(r"\D", "", m.group(0))
    sub(EMAIL, "emails", "[email hidden]")
    sub(UPI, "upi", "[UPI ID hidden]")
    sub(PAN, "pan", "[PAN hidden]")
    sub(IFSC, "bank", "[IFSC hidden]")
    sub(ACCOUNT, "bank", "[account number hidden]", group=1)
    sub(CARD, "cards", "[card number hidden]", check=lambda m: 13 <= len(digits(m)) <= 19 and _luhn(digits(m)))
    sub(AADHAAR, "aadhaar", "[Aadhaar hidden]")
    # short numbers are prices, counts or dates, not phones
    sub(PHONE, "phones", "[phone hidden]", check=lambda m: len(digits(m)) >= 9)
    return text, counts
