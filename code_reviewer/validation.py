"""Cheap, local input checks that run before any API call is made."""

from __future__ import annotations

import re

_CODE_CHARS = frozenset("{}[]();=<>|&\\$@#")
_COMMENT_PREFIXES = ("#", "//", "--", "/*", "*", "<!--")
_SENTENCE_END = re.compile(r"[.?!](\s|$)")


class InputError(ValueError):
    """Raised for input we should reject; the message is safe to show to users."""


def validate_input(code: str, *, min_chars: int, max_chars: int) -> str:
    """Normalise newlines and enforce size limits. Returns the cleaned code."""
    cleaned = code.replace("\r\n", "\n").replace("\r", "\n")
    if "\x00" in cleaned:
        raise InputError("That looks like a binary file. Please paste or upload source code.")
    if not cleaned.strip():
        raise InputError("Nothing to review yet. Paste some code or upload a file.")
    if len(cleaned.strip()) < min_chars:
        raise InputError("That's too short to review. Paste a function, file, or snippet.")
    if len(cleaned) > max_chars:
        raise InputError(
            f"Input is {len(cleaned):,} characters; the limit is {max_chars:,}. "
            "Paste a smaller section (a file or a few functions works best)."
        )
    # Keep leading indentation of the first line, drop surrounding blank lines/trailing space.
    return cleaned.strip("\n").rstrip()


def looks_like_prose(code: str) -> bool:
    """Conservative check for obvious plain-English input.

    Deliberately biased toward false negatives: anything ambiguous goes to the model, which
    makes the final is-this-code call. This only saves an API call on clear-cut prose.
    """
    lines = [ln.strip() for ln in code.splitlines() if ln.strip()]
    if not lines or not _SENTENCE_END.search(code):
        return False

    def prose_line(line: str) -> bool:
        if line.startswith(_COMMENT_PREFIXES):
            return False
        if any(ch in _CODE_CHARS for ch in line):
            return False
        return len(line.split()) >= 6

    return sum(prose_line(ln) for ln in lines) / len(lines) >= 0.8
