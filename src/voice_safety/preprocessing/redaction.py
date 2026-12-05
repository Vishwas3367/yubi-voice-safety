from __future__ import annotations

import re
from dataclasses import dataclass

PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("PAN", re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b", re.I)),
    ("ACCOUNT", re.compile(r"\b(?:acct|account|a/c)(?:\s+number|\s+no\.?)?(?:\s+is)?[\s:#-]*\d{6,18}\b", re.I)),
    ("AADHAAR", re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\b")),
    ("CARD", re.compile(r"\b(?:\d[ -]*?){13,19}\b")),
    ("EMAIL", re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I)),
    ("PHONE", re.compile(r"\b(?:\+91[-\s]?)?[6-9]\d{9}\b")),
    ("IFSC", re.compile(r"\b[A-Z]{4}0[A-Z0-9]{6}\b", re.I)),
]


@dataclass
class RedactionResult:
    redacted: str
    contains_pii: bool
    labels: list[str]


def redact_text(text: str) -> RedactionResult:
    labels: list[str] = []
    redacted = text
    for label, pattern in PATTERNS:
        if pattern.search(redacted):
            labels.append(label)
            redacted = pattern.sub(f"[{label}]", redacted)
    return RedactionResult(redacted=redacted, contains_pii=bool(labels), labels=labels)
