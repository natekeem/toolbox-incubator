"""Portable text rule evaluator (parity with `masking-kit/app/services/masking_rules.py`).

Offsets are Python Unicode code points, end-exclusive `[start, end)`.
Uses C-level `regex` matching timeout (50 ms per rule) to prevent ReDoS.
No executable user code is ever evaluated.
"""
from __future__ import annotations

from typing import List, Sequence, Tuple

import regex

from models.masking_policy import Rule

MAX_TEXT_LENGTH = 200_000
MAX_RULE_HITS = 10_000
REGEX_TIMEOUT_SECONDS = 0.05

BUILTINS: List[Rule] = [
    Rule(
        id="builtin.email",
        type="regex",
        category="email",
        pattern=r"(?i)[\w.+-]+@[\w.-]+\.[a-z]{2,}",
    ),
    Rule(
        id="builtin.phone",
        type="regex",
        category="phone",
        pattern=r"(?<!\d)(?:\+82[- ]?|0)1[016789][- ]?\d{3,4}[- ]?\d{4}(?!\d)",
    ),
    Rule(
        id="builtin.ip",
        type="regex",
        category="ip_address",
        pattern=r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])",
    ),
    Rule(
        id="builtin.identity",
        type="regex",
        category="identity_number",
        pattern=r"(?<!\d)\d{6}[- ]?[1-8]\d{6}(?!\d)",
    ),
    Rule(
        id="builtin.credential",
        type="regex",
        category="credential",
        pattern=r"(?i)(?:password|api[_ -]?key|token|secret)\s*[:=]\s*[^\s,;]+",
    ),
    Rule(
        id="builtin.person",
        type="semantic",
        category="person_name",
        instruction="Select personal names, not field labels.",
    ),
    Rule(
        id="builtin.employee",
        type="semantic",
        category="employee_id",
        instruction="Select employee identifiers, not field labels.",
    ),
]


def spans(text: str, rules: Sequence[Rule]) -> List[Tuple[int, int, str, str]]:
    """Evaluate deterministic (`keyword`, `regex`, `context`) rules and return `(start, end, rule_id, category)`.

    Maintains 100% behavioral parity with `masking-kit/app/services/masking_rules.py`.
    """
    if len(text) > MAX_TEXT_LENGTH:
        raise ValueError("text limit")
    hits: List[Tuple[int, int, str, str]] = []
    for r in rules:
        if r.type == "semantic":
            continue
        if r.type == "regex":
            pattern = r.pattern
        else:
            pattern = "|".join(regex.escape(v) for v in sorted(r.values, key=len, reverse=True))
        if not pattern:
            continue
        for m in regex.finditer(pattern, text, flags=regex.IGNORECASE, timeout=REGEX_TIMEOUT_SECONDS):
            if m.start() == m.end():
                continue
            start, end = m.span()
            if r.type == "context":
                start = text.rfind("\n", 0, start) + 1
                end = text.find("\n", end)
                if end < 0:
                    end = len(text)
            hits.append((start, end, r.id, r.category))
            if len(hits) > MAX_RULE_HITS:
                raise ValueError("hit limit")
    return hits
