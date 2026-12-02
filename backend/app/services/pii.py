"""Remove personal identifiers from complaint text before it reaches any AI model.

Covers e-mail addresses, Sri Lankan phone and NIC numbers and vehicle numbers. Names are not detected.
"""

import re

_PATTERNS = (
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "[email]"),
    (re.compile(r"\b\d{9}[vVxX]\b|\b\d{12}\b"), "[id number]"),
    (re.compile(r"(?<![\w+])(?:\+?94|0)[\s-]?\d{2}[\s-]?\d{3}[\s-]?\d{4}(?!\d)"), "[phone]"),
    (re.compile(r"\b[A-Za-z]{2,3}[\s-]\d{4}\b|\b\d{2,3}[\s-]\d{4}\b"), "[vehicle number]"),
)


def strip_pii(text: str) -> str:
    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)
    return text
