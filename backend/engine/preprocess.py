"""
Offset-preserving text preparation.

Every transformation replaces characters one-for-one, so the normalized text always
has exactly the same length as the original and position i in one is position i in
the other. Evidence spans can therefore be computed on the normalized text and read
back from the original text without any remapping.

Transformations:
- Typographic quotes and apostrophes become ASCII quotes.
- Non-breaking, zero-width and tab characters become spaces.
- List markers at the start of a line ("1.", "2)", "a.", "-", "*", "•") become spaces,
  and each list item is its own segment.
- A single line break inside a paragraph (e.g. from PDF extraction) becomes a space.
- Blank lines separate segments.

Segments are hard boundaries: a sentence never spans two segments.
"""

import re
from dataclasses import dataclass
from typing import List, Tuple

from engine.ir import Span


_CHAR_MAP = {
    "‘": "'", "’": "'", "‛": "'", "′": "'",
    "“": '"', "”": '"', "„": '"', "″": '"',
    " ": " ", " ": " ", " ": " ", "​": " ", "﻿": " ",
    "\t": " ", "\r": " ",
}

_LIST_MARKER = re.compile(r"^[ ]*(\d{1,3}[.)]|[a-zA-Z][.)]|[-*•‣◦▪])[ ]+(?=\S)")


@dataclass(frozen=True)
class Substitution:
    start: int
    end: int
    original: str
    replacement: str
    reason: str


@dataclass(frozen=True)
class PreparedText:
    original: str
    normalized: str
    segments: Tuple[Span, ...]
    substitutions: Tuple[Substitution, ...]


def _line_ranges(text: str) -> List[Tuple[int, int]]:
    ranges, start = [], 0
    for i, ch in enumerate(text):
        if ch == "\n":
            ranges.append((start, i))
            start = i + 1
    ranges.append((start, len(text)))
    return ranges


def _trimmed(text: str, start: int, end: int) -> Tuple[int, int]:
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    return start, end


def preprocess(original: str) -> PreparedText:
    chars = list(original)
    substitutions: List[Substitution] = []

    def substitute(start: int, end: int, replacement: str, reason: str) -> None:
        assert len(replacement) == end - start, "substitutions must preserve length"
        substitutions.append(Substitution(start, end, original[start:end], replacement, reason))
        chars[start:end] = list(replacement)

    for i, ch in enumerate(original):
        if ch in _CHAR_MAP:
            substitute(i, i + 1, _CHAR_MAP[ch], "character normalization")

    text = "".join(chars)
    segments: List[Tuple[int, int]] = []
    current: List[int] = []  # [start, end] of the open segment

    def close() -> None:
        if current:
            s, e = _trimmed("".join(chars), current[0], current[1])
            if s < e:
                segments.append((s, e))
            current.clear()

    for line_start, line_end in _line_ranges(text):
        line = text[line_start:line_end]
        if not line.strip():
            close()
            continue
        marker = _LIST_MARKER.match(line)
        if marker:
            close()
            m_start, m_end = line_start + marker.start(1), line_start + marker.end(1)
            substitute(m_start, m_end, " " * (m_end - m_start), "list marker")
            current[:] = [line_start, line_end]
        elif current:
            substitute(current[1], current[1] + 1, " ", "line break inside paragraph")
            current[1] = line_end
        else:
            current[:] = [line_start, line_end]
    close()

    normalized = "".join(chars)
    assert len(normalized) == len(original)
    return PreparedText(
        original=original,
        normalized=normalized,
        segments=tuple(Span.of(original, s, e) for s, e in segments),
        substitutions=tuple(sorted(substitutions, key=lambda sub: sub.start)),
    )
