"""Remove personal identifiers from complaint text before it reaches any AI model.

Covers e-mail addresses, Sri Lankan phone and NIC numbers and vehicle numbers. Names are not detected.
"""

import re
import unicodedata

_PATTERNS = (
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "[email]"),
    (re.compile(r"\b\d{9}[vVxX]\b|\b\d{12}\b"), "[id number]"),
    (re.compile(r"(?<![\w+])(?:\+?94|0)[\s-]?\d{2}[\s-]?\d{3}[\s-]?\d{4}(?!\d)"), "[phone]"),
    # letter plates (NB-1234) and hyphenated number plates (250-1234); dates such as 10-2026 are left alone
    (re.compile(r"\b[A-Za-z]{2,3}[\s-]\d{4}\b|\b\d{2,3}-(?!(?:19|20)\d\d\b)\d{4}\b"), "[vehicle number]"),
)


def _ascii_digits(text: str) -> str:
    """Sinhala, Tamil and other digits become 0-9 so the patterns below see them."""
    return "".join(str(unicodedata.decimal(char)) if char.isdecimal() else char for char in text)


def strip_pii(text: str) -> str:
    text = _ascii_digits(text)
    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)
    return text
