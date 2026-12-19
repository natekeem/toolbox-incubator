"""Unicode & delimiter normalizer with O(N) original code-point offset projection.

Portions adapted/inspired by `ChoHyeonChan/maskingtape` (`normalize.py`, Apache License 2.0):
- Selective character normalization (fullwidth ASCII, non-ASCII decimal digits, exotic hyphens/dashes,
  exotic horizontal spaces, zero-width & combining marks removal, NFD Hangul Jamo recomposition to NFC)
  without full-NFKC corruption of circled numbers (`①`) or corporate symbols (`㈜`).
- Compact `array('q')` index projection tables (`starts`, `ends`) restoring normalized `[start, end)`
  spans back to exact Python Unicode code-point offsets in `original`.
"""
from __future__ import annotations

import re
import unicodedata
from array import array
from dataclasses import dataclass

from services.masking_core.timeouts import set_timeout_for_length
from typing import Optional, Sequence, Tuple

_DASHES = (
    "\u2010\u2011\u2012\u2013\u2014\u2015\u2212\ufe58\ufe63\uff0d"
    "\u3161\u2043\u02d7\u30fc\u2500"
)
_SPACES = "\u00a0\u1680\u2000-\u200a\u202f\u205f\u3000\u2800\u3164\uffa0"
_DROP = (
    "\u00ad\u061c\u115f\u1160\u180b-\u180f\u200b-\u200f\u202a-\u202e\u2060-\u2064"
    "\u2066-\u206f\ufe00-\ufe0f\ufeff"
    "\u0300-\u036f\u1ab0-\u1aff\u1dc0-\u1dff\u20d0-\u20ff\ufe20-\ufe2f"
    "\U0001bca0-\U0001bca3\U0001d173-\U0001d17a\U000e0000-\U000e0fff"
)
_JAMO = "\u1100-\u11ff\ua960-\ua97f\ud7b0-\ud7ff"
_DIGIT_DOTS = (
    "\u00b7\u0387\u318d\u2027"
    "\u30fb\uff65\u2022\u2219\u22c5\u2024\ufe52\u2981\u25cf\u00b8\u02d9"
    "\u119e\u25e6\u3002\u2e31\ua78f\u00b0"
)
_DIGIT_DOT_RE = re.compile(r"(?:(?<=[0-9])|(?<=[0-9][ \t]))[" + _DIGIT_DOTS + r"](?=[ \t]?[0-9])")

_SAME_LENGTH_RE = re.compile("[" + _DASHES + _SPACES + "\uff01-\uff5e]|" + r"(?![0-9])\d")
_DROP_RE = re.compile("[" + _DROP + "]")
_NEEDS_MAP_RE = re.compile("[" + _DROP + _JAMO + "]")


def _replace_one(char: str) -> str:
    if char.isascii() or "가" <= char <= "힣":
        return char
    if _DROP_RE.match(char):
        return ""
    if not _SAME_LENGTH_RE.match(char):
        return char
    if char in _DASHES:
        return "-"
    if 0xFF01 <= ord(char) <= 0xFF5E:
        return chr(ord(char) - 0xFEE0)
    if unicodedata.category(char) == "Nd":
        return str(unicodedata.decimal(char))
    return " "


def _continues_cluster(char: str) -> bool:
    code = ord(char)
    return 0x1160 <= code <= 0x11FF or 0xD7B0 <= code <= 0xD7FF or _DROP_RE.match(char) is not None


@dataclass(frozen=True)
class NormalizedTextView:
    """Normalized text view with exact index projection back to `original`."""

    original: str
    text: str
    starts: Optional[Sequence[int]] = None
    ends: Optional[Sequence[int]] = None
    hyphenated: Optional[str] = None

    def to_original_span(self, norm_start: int, norm_end: int) -> Tuple[int, int]:
        """Project `[norm_start, norm_end)` on `self.text` (or `self.hyphenated`) onto `self.original`."""
        if self.starts is None or self.ends is None:
            s, e = norm_start, norm_end
        elif norm_start >= norm_end:
            pos = self.starts[norm_start] if norm_start < len(self.starts) else len(self.original)
            return pos, pos
        else:
            s = self.starts[norm_start]
            e = self.ends[norm_end - 1]

        # Trim outer leading/trailing dropped zero-width chars if they sat outside the matched visible token
        # while keeping ALL interior zero-width chars inside `[s, e)` covered.
        while s < e and _DROP_RE.match(self.original[s]):
            s += 1
        while e > s and _DROP_RE.match(self.original[e - 1]):
            e -= 1
        return s, e


def _same_length(text: str) -> str:
    return _SAME_LENGTH_RE.sub(lambda m: _replace_one(m.group(0)), text)


def _hyphenate_digit_dots(text: str) -> Optional[str]:
    hyphenated, count = _DIGIT_DOT_RE.subn("-", text)
    return hyphenated if count else None


def normalize_for_detection(text: str) -> NormalizedTextView:
    """Build normalized text and offset projection map in O(N) time."""
    set_timeout_for_length(len(text))
    if text.isascii():
        return NormalizedTextView(original=text, text=text)
    if not _NEEDS_MAP_RE.search(text):
        cleaned = _same_length(text)
        return NormalizedTextView(
            original=text,
            text=cleaned,
            hyphenated=_hyphenate_digit_dots(cleaned),
        )
    return _normalize_with_map(text)


def _normalize_with_map(text: str) -> NormalizedTextView:
    pieces: list[str] = []
    starts = array("q")
    ends = array("q")

    def add_plain(a: int, b: int) -> None:
        if a >= b:
            return
        pieces.append(_same_length(text[a:b]))
        starts.extend(range(a, b))
        ends.extend(range(a + 1, b + 1))

    n = len(text)
    done = 0
    for m in _NEEDS_MAP_RE.finditer(text):
        k = m.start()
        if k < done:
            continue
        i = k - 1 if (k > done and _continues_cluster(text[k])) else k
        add_plain(done, i)
        j = i + 1
        while j < n and _continues_cluster(text[j]):
            j += 1
        piece = "".join(_replace_one(c) for c in text[i:j])
        if len(piece) > 1:
            piece = unicodedata.normalize("NFC", piece)
        if piece:
            pieces.append(piece)
            starts.extend([i] * len(piece))
            ends.extend([j] * len(piece))
        done = j
    add_plain(done, n)
    cleaned = "".join(pieces)
    return NormalizedTextView(
        original=text,
        text=cleaned,
        starts=starts,
        ends=ends,
        hyphenated=_hyphenate_digit_dots(cleaned),
    )
