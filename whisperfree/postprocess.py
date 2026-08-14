"""Smart formatting and command parsing — the "Wispr-like" text brain.

Turns raw Whisper output like
    "hello comma this is a test period my email is jasper at example dot com"
into
    "Hello, this is a test. My email is jasper@example.com"
and recognises spoken command phrases like "press enter" / "undo".
"""

from __future__ import annotations

import re

# --------------------------------------------------------------------------- #
# Punctuation words -> symbols
# Matching is longest-token-first so "question mark" wins over "mark".
# --------------------------------------------------------------------------- #

PUNCTUATION_MAP: dict[str, str] = {
    "question mark": "?",
    "exclamation point": "!",
    "exclamation mark": "!",
    "open quote": '"',
    "open quotes": '"',
    "close quote": '"',
    "close quotes": '"',
    "open parenthesis": "(",
    "open paren": "(",
    "close parenthesis": ")",
    "close paren": ")",
    "open bracket": "[",
    "close bracket": "]",
    "open brace": "{",
    "open curly brace": "{",
    "close brace": "}",
    "close curly brace": "}",
    "new paragraph": "\n\n",
    "new line": "\n",
    "newline": "\n",
    "semicolon": ";",
    "colon": ":",
    "period": ".",
    "comma": ",",
    "apostrophe": "'",
    "backslash": "\\",
    "slash": "/",
    "underscore": "_",
    "hyphen": "-",
    "dash": "-",
    "equals sign": "=",
    "equals": "=",
    "plus sign": "+",
    "minus sign": "-",
    "times sign": "*",
    "asterisk": "*",
    "star": "*",
    "percent sign": "%",
    "dollar sign": "$",
    "at sign": "@",
    "hash tag": "#",
    "hashtag": "#",
    "hash": "#",
    "dot": ".",  # context-dependent; see email handling below
    "point": ".",
}

# openers keep the following space; closers attach to the previous word.
# Quotes are handled positionally below (not in these classes).
_OPENERS = {'"', "(", "[", "{", "'"}
_CLOSERS = {".", ",", "?", "!", ":", ";", ")", "]", "}", "…"}

# Number words -> digits (longest first)
_NUMBERS: dict[str, str] = {
    "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4",
    "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
}
_NUMBER_PATTERN = re.compile(
    r"\b(" + "|".join(sorted(_NUMBERS, key=len, reverse=True)) + r")\b",
    re.IGNORECASE,
)

# email: "jasper at example dot com" -> "jasper@example.com"
_EMAIL_PATTERN = re.compile(
    r"\b([a-z0-9._%+-]+)\s+at\s+([a-z0-9-]+)\s+dot\s+([a-z]{2,})\b",
    re.IGNORECASE,
)
# whisper sometimes merges the domain: "jasper at example.com" -> jasper@example.com
_EMAIL_PATTERN2 = re.compile(
    r"\b([a-z0-9._%+-]+)\s+at\s+([a-z0-9-]+)\.([a-z]{2,})\b",
    re.IGNORECASE,
)

# consecutive digits -> light phone formatting
_PHONE10 = re.compile(r"\b(\d{3})(\d{3})(\d{4})\b")
_PHONE7 = re.compile(r"\b(\d{3})(\d{4})\b")
_DIGITS = re.compile(r"\d")


def _strip_punctuation_words(text: str) -> str:
    """Replace spoken punctuation words with symbols (longest match first)."""
    tokens = sorted(PUNCTUATION_MAP, key=len, reverse=True)
    pattern = re.compile(
        r"\b(" + "|".join(re.escape(t) for t in tokens) + r")\b", re.IGNORECASE
    )

    def repl(match: re.Match) -> str:
        return PUNCTUATION_MAP[match.group(1).lower()]

    return pattern.sub(repl, text)


def _normalize_spaces(text: str) -> str:
    """Collapse whitespace and re-flow punctuation spacing.

    "hello , world"  -> "hello, world"
    "open quote hello close quote" -> '"hello"'
    Newlines (\n / \n\n) are preserved.
    """
    # Protect newlines from the whitespace collapse
    text = text.replace("\n\n", "\x00P\x00").replace("\n", "\x00L\x00")
    text = re.sub(r"\s+", " ", text).strip()
    closers = "".join(re.escape(c) for c in sorted(_CLOSERS, key=len, reverse=True))
    openers = "".join(re.escape(c) for c in sorted(_OPENERS, key=len, reverse=True))
    # Attach closers to the previous word
    text = re.sub(rf"\s+([{closers}])", r"\1", text)
    # Drop the space after an opener
    text = re.sub(rf"([{openers}])\s+", r"\1", text)
    # A quote preceded by a non-space char AND followed by space/end is a
    # closer -> drop the space before it ("said \"hello \"" -> '"hello"')
    text = re.sub(r"(\S)\s+([\"'])(?=\s|$)", r"\1\2", text)
    text = text.replace("\x00P\x00", "\n\n").replace("\x00L\x00", "\n")
    # Strip spaces hugging newlines
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n[ \t]+", "\n", text)
    return text


# consecutive digits -> light phone formatting
_PHONE10 = re.compile(r"\b(\d{3})(\d{3})(\d{4})\b")
_PHONE7 = re.compile(r"\b(\d{3})(\d{4})\b")


def format_emails(text: str) -> str:
    """Format "x at y dot z" (or "x at y.z") as an address. Must run BEFORE
    punctuation substitution turns "dot" into "."""
    text = _EMAIL_PATTERN.sub(
        lambda m: f"{m.group(1)}@{m.group(2)}.{m.group(3)}", text
    )
    return _EMAIL_PATTERN2.sub(
        lambda m: f"{m.group(1)}@{m.group(2)}.{m.group(3)}", text
    )


def format_phones(text: str) -> str:
    """Group runs of digits like phone numbers."""
    text = _PHONE10.sub(r"(\1) \2-\3", text)
    return _PHONE7.sub(r"\1-\2", text)


def format_email_phones(text: str) -> str:
    """Convenience: emails first, then phone grouping."""
    return format_phones(format_emails(text))


def words_to_digits(text: str) -> str:
    """five five five one two three four -> 5551234"""
    text = _NUMBER_PATTERN.sub(lambda m: _NUMBERS[m.group(1).lower()], text)
    # Remove spaces between adjacent digits ("5 5 5" -> "555")
    return re.sub(r"(?<=\d) (?=\d)", "", text)


def capitalize_sentences(text: str) -> str:
    """Capitalize the first letter of every sentence and standalone 'i'."""
    text = re.sub(r"\bi\b", "I", text)

    def cap(match: re.Match) -> str:
        return match.group(1) + match.group(2).upper()

    # Start of string
    text = re.sub(r"^(\s*)([a-z])", cap, text)
    # After sentence enders, optional quotes/brackets, then a letter
    text = re.sub(r"([.!?]\s*['\")\]]*\s+)([a-z])", cap, text)
    # After new paragraph (double newline), also capitalize
    text = re.sub(r"(\n\n\s*)([a-z])", cap, text)
    return text


def _dedupe_punctuation(text: str) -> str:
    """Collapse doubled punctuation (whisper often adds its own around
    spoken punctuation words): '..' -> '.', '?.' -> '?', '!!' -> '!'."""
    text = re.sub(r"\.{3,}", "…", text)   # ... (spoken "dot dot dot") -> ellipsis
    text = re.sub(r"\.{2}", ".", text)    # exactly two dots -> one
    text = re.sub(r"([!?])\.", r"\1", text)     # ?. or !. -> ? or !
    text = re.sub(r"([!?])\1+", r"\1", text)    # !! -> !, ?? -> ?
    text = re.sub(r"([,;:])\1+", r"\1", text)   # ,, -> ,
    return text


def smart_format(text: str, auto_period: bool = True) -> str:
    """Full pipeline: emails -> punctuation words -> spaces -> digits ->
    phones -> dedupe punctuation -> capitalization -> optional period."""
    text = text.strip()
    if not text:
        return text
    text = format_emails(text)  # before "dot" becomes "."
    text = _strip_punctuation_words(text)
    text = _normalize_spaces(text)
    text = words_to_digits(text)
    text = format_phones(text)
    text = _dedupe_punctuation(text)
    text = capitalize_sentences(text)
    if auto_period and text and text[-1] not in ".!?…\n":
        text += "."
    return text


# --------------------------------------------------------------------------- #
# Command mode
# --------------------------------------------------------------------------- #

_COMMAND_ALIASES: dict[str, list[str]] = {
    "enter": ["press enter", "hit enter", "press return", "hit return", "enter"],
    "tab": ["press tab", "hit tab", "tab"],
    "escape": ["press escape", "press esc", "hit escape", "hit esc", "escape"],
    "space": ["press space", "hit space", "space bar", "press spacebar"],
    "backspace": ["press backspace", "hit backspace", "backspace", "delete character", "delete char"],
    "delete": ["press delete", "hit delete", "delete"],
    "arrow_up": ["press up", "press up arrow", "arrow up", "go up"],
    "arrow_down": ["press down", "press down arrow", "arrow down", "go down"],
    "arrow_left": ["press left", "press left arrow", "arrow left", "go left"],
    "arrow_right": ["press right", "press right arrow", "arrow right", "go right"],
    "undo": ["undo", "undo that"],
    "redo": ["redo", "redo that"],
    "copy": ["copy", "copy that", "copy selection"],
    "paste": ["paste", "paste that"],
    "select_all": ["select all", "select everything"],
    "delete_last": ["delete that", "scratch that", "undo last dictation", "delete last dictation"],
    "new_line": ["new line", "newline"],
    "new_paragraph": ["new paragraph"],
    "save": ["save", "save file", "save document"],
    "find": ["search", "find", "find in page"],
    "capitalize_word": [],  # reserved
}

# canonical command name -> display description
COMMAND_LABELS: dict[str, str] = {
    "enter": "Press Enter",
    "tab": "Press Tab",
    "escape": "Press Escape",
    "space": "Press Space",
    "backspace": "Press Backspace",
    "delete": "Press Delete",
    "arrow_up": "Arrow up",
    "arrow_down": "Arrow down",
    "arrow_left": "Arrow left",
    "arrow_right": "Arrow right",
    "undo": "Undo (Ctrl+Z)",
    "redo": "Redo (Ctrl+Y)",
    "copy": "Copy selection (Ctrl+C)",
    "paste": "Paste (Ctrl+V)",
    "select_all": "Select all (Ctrl+A)",
    "delete_last": "Delete last dictation (undo paste)",
    "new_line": "New line",
    "new_paragraph": "New paragraph",
    "save": "Save (Ctrl+S)",
    "find": "Find (Ctrl+F)",
}

_STRIP_PREFIX = re.compile(
    r"^(please\s+|can you\s+|could you\s+|would you\s+)*", re.IGNORECASE
)


def parse_command(raw: str) -> str | None:
    """Return the canonical command name for a spoken command, or None.

    Matching is prefix-tolerant: "press enter now" still matches "press enter".
    """
    text = _STRIP_PREFIX.sub("", raw.strip().lower())
    text = re.sub(r"[^a-z0-9 ]+", "", text)  # drop punctuation remnants
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return None
    # Longest alias first, globally, so "delete that" (delete_last) wins
    # over "delete" and "press up arrow" wins over "press up".
    pairs = sorted(
        (
            (canonical, alias)
            for canonical, aliases in _COMMAND_ALIASES.items()
            for alias in aliases
        ),
        key=lambda pair: len(pair[1]),
        reverse=True,
    )
    for canonical, alias in pairs:
        if text == alias or text.startswith(alias + " "):
            return canonical
    return None


def is_command_text(raw: str) -> bool:
    return parse_command(raw) is not None
