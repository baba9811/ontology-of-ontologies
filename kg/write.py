"""Validated writes: apply a change set of note creations and key edits only if the whole vault stays clean."""

import re

# 이름·값 노출 없이 패턴 이름만 보고 — 사람 이름은 못 잡음
SENSITIVE = (
    ("email address", re.compile(r"(?<![\w.+-])[\w.+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")),
    ("phone number", re.compile(
        r"(?<![\d+])(?:0\d{1,2}[- .]\d{3,4}[- .]\d{4}|\+\d{1,3}[- ]?\d{1,4}[- ]\d{3,4}[- ]\d{4})(?!\d)"
    )),
    ("resident registration number", re.compile(r"(?<!\d)\d{6}-[1-4]\d{6}(?!\d)")),
    ("card number", re.compile(r"(?<!\d)(?:\d{4}[- ]){3}\d{4}(?!\d)|(?<!\d)\d{16}(?!\d)")),
    ("access key", re.compile(
        r"AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{36,}|github_pat_\w{22,}|sk-[\w-]{20,}|xox[abprs]-[A-Za-z0-9-]{10,}"
    )),
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("credential assignment", re.compile(r"(?i)\b(?:password|passwd|secret|token|api[_ -]?key)\s*[:=]\s*\S+")),
)


def find_sensitive(text: str) -> list[str]:
    """Names of the personal-data or secret patterns found in text."""
    return [name for name, pattern in SENSITIVE if pattern.search(text)]
