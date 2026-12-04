"""
Detection of implicit conditions: branching that is expressed without "if".

"Claims above 500 dollars are reviewed by the finance director." contains an exclusive choice, but a
sequential reading silently drops it and produces a wrong model. P1 cannot model choices, so it must
decline these texts (and the pipeline then escalates them to the AI) instead of flattening them.

The cues are deliberately lexical and conservative about *where* they apply: a qualifier such as
"complete" or "late" only counts as a condition when it restricts a sentence subject, so the
false-positive controls ("The applicant submits a complete application.") stay sequential.
"""

import re
from typing import List, Tuple

QUALIFIERS = r"(?:eligible|ineligible|incomplete|unverified|invalid|late|overdue|qualified|unqualified|expired|rejected|failed)"
COMPARATORS = r"(?:above|over|under|below|exceed(?:s|ing)?|more than|less than|greater than|at least|at most|up to)"
NUMBER = r"[$€£]?\d[\d,.]*"

_CUES: List[Tuple[str, "re.Pattern[str]"]] = [
    ("amount threshold", re.compile(rf"\b{COMPARATORS}\s+{NUMBER}", re.I)),
    ("size comparison", re.compile(r"\b(?:larger|smaller|bigger|higher|lower)\s+\w+s\b", re.I)),
    ("qualified subject", re.compile(rf"(?:^|[.!?]\s+)(?:the\s+|a\s+|an\s+)?{QUALIFIERS}\s+\w+", re.I)),
    ("restrictive clause", re.compile(
        r"\b\w+s\s+(?:without|who\s+(?:fail|do\s+not|are\s+not|have\s+not|don't)|that\s+(?:fail|exceed|lack)|"
        r"received\s+after|submitted\s+after|received\s+before|submitted\s+before)\b", re.I)),
    ("restrictive recipient", re.compile(r"\bto\s+(?:\w+\s+)?\w+s\s+with\s+(?:a|an)\s+\w+", re.I)),
    ("exclusivity", re.compile(r"\b\w+\s+only\b|\bonly\s+(?:to|for|if|when)\b", re.I)),
    ("remainder", re.compile(r"\b(?:all\s+other|the\s+rest|everyone\s+else|all\s+remaining|any\s+other)\b", re.I)),
    ("deadline", re.compile(r"\b(?:after|before)\s+the\s+\d+(?:st|nd|rd|th)\b", re.I)),
    ("late items", re.compile(r"\bto\s+late\s+\w+", re.I)),
]


def find_implicit_conditions(text: str) -> List[Tuple[str, int, int]]:
    """Returns (cue name, start, end) for every implicit-condition cue in the original text."""
    found: List[Tuple[str, int, int]] = []
    for name, pattern in _CUES:
        for m in pattern.finditer(text):
            start, end = m.start(), m.end()
            while start < end and text[start] in ".!? \n\t":
                start += 1
            if end > start:
                found.append((name, start, end))
    found.sort(key=lambda x: x[1])
    return found
