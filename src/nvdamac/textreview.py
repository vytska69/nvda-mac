"""What to say when the caret moves in an edit field: NVDA's editableText behaviour.

The unit read follows the key that moved the caret, as in NVDA: arrows left/right a character,
Option+arrows a word, up/down and page keys a line. Plain Python, tested off a Mac.
"""
from __future__ import annotations

import re
from typing import Callable, Optional

from .i18n import _

LINE_KEYS = {"upArrow", "downArrow", "pageUp", "pageDown", "command+upArrow", "command+downArrow",
             "control+upArrow", "control+downArrow", "control+pageUp", "control+pageDown"}
WORD_KEYS = {"option+leftArrow", "option+rightArrow", "control+leftArrow", "control+rightArrow"}
CHAR_KEYS = {"leftArrow", "rightArrow", "home", "end", "command+leftArrow", "command+rightArrow",
             "control+a", "control+e", "control+b", "control+f"}
DELETE_KEYS = {"backspace", "delete", "option+backspace"}

_WORD = re.compile(r"\w+|[^\w\s]+", re.UNICODE)


def line_at(text: str, index: int) -> str:
    start = text.rfind("\n", 0, index) + 1
    end = text.find("\n", index)
    return text[start:end if end >= 0 else len(text)]


def word_at(text: str, index: int) -> str:
    for m in _WORD.finditer(text):
        if m.start() <= index < m.end():
            return m.group(0)
        if m.start() > index:
            return m.group(0)
    return ""


def char_at(text: str, index: int) -> str:
    return text[index] if 0 <= index < len(text) else ""


def caret_speech(text: str, old: Optional[tuple[int, int]], new: tuple[int, int], key: Optional[str],
                 old_text: Optional[str] = None,
                 line_of: Optional[Callable[[int], str]] = None,
                 char_name: Callable[[str], str] = lambda c: c) -> Optional[str]:
    """Speech for a selection change from old (location, length) to new; None to stay quiet."""
    location, length = new
    if old is not None and (location, length) == tuple(old) and old_text == text:
        return None
    if length > 0:
        if old is not None and old[1] > 0 and old[0] == location and length > old[1]:
            added = text[location + old[1]:location + length]
        elif old is not None and old[1] > 0 and location + length == old[0] + old[1] and length > old[1]:
            added = text[location:old[0]]
        else:
            added = text[location:location + length]
        return _("selected %s") % added if added else None
    if old is not None and old[1] > 0 and length == 0:
        return _("selection removed")
    if key in DELETE_KEYS and old_text is not None and len(old_text) > len(text):
        removed = old_text[location:location + len(old_text) - len(text)] if key == "delete" else \
            old_text[location:location + len(old_text) - len(text)]
        return char_name(removed) if len(removed) == 1 else removed
    if key in LINE_KEYS:
        line = line_of(location) if line_of else line_at(text, location)
        return line if line.strip() else _("blank")
    if key in WORD_KEYS:
        return word_at(text, location) or _("blank")
    if key in CHAR_KEYS or key is None:
        if key is None and old is not None and old_text == text and abs(location - old[0]) != 1:
            return line_of(location) if line_of else line_at(text, location)
        char = char_at(text, location)
        if char in ("", "\n"):
            return _("blank")
        return char_name(char)
    return None


_INDENT_RUN = None


def indentation_of(line: str) -> str:
    """The blank characters a line starts with."""
    return line[:len(line) - len(line.lstrip(" \t\xa0"))]


def indentation_report(indentation: str, mode: str, char_name: Callable[[str], str]):
    """NVDA's line indentation reporting (speech.getIndentationSpeech): what to say ("tab", "4
    space", "no indent") and the tone's pitch (220 Hz up a quarter tone per space), by the mode
    "speech", "tones" or "both". Returns (text, frequency or None)."""
    import re
    global _INDENT_RUN
    if _INDENT_RUN is None:
        _INDENT_RUN = re.compile(r"(\s)\1*")
    speak, tones = mode in ("speech", "both"), mode in ("tones", "both")
    if not indentation:
        return (_("no indent") if speak else ""), (220.0 if tones else None)
    indentation = indentation.replace("\xa0", " ")
    parts, quarter_tones = [], 0
    for m in _INDENT_RUN.finditer(indentation):
        raw = m.group()
        symbol = char_name(raw[0])
        count = len(raw)
        parts.append(raw if symbol == raw[0] else (symbol if count == 1 else f"{count} {symbol}"))
        quarter_tones += count * 4 if raw[0] == "\t" else count
    frequency = None
    if tones:
        if quarter_tones <= 72:
            frequency = 220 * 2 ** (quarter_tones / 24.0)
        else:
            speak = True                      # too many to hear as a tone: said instead
    return (" ".join(parts) if speak else ""), frequency


def _translate_all() -> None:
    _("no indent")
    _("selected %s"); _("selection removed")
