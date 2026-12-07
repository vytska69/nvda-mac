"""The review cursor (NVDA's review modes): reading the navigator object's text by line, word and
character without moving the focus or the caret.

Text comes from the navigator object (its value, or its name and the text inside it), or, in browse
mode, from the page. Plain Python, tested off a Mac.
"""
from __future__ import annotations

import re
from typing import Any, Optional

from .presentation import descendant_text, join, name_text

_WORD = re.compile(r"\w+|[^\w\s]+", re.UNICODE)


def object_text(element: Any) -> str:
    value = element.get("AXValue")
    if isinstance(value, str) and value.strip():
        return value
    return join((name_text(element), descendant_text(element, limit=20000)))


def screen_text(window: Any, limit: int = 200000) -> str:
    """Screen review: the text of a whole window, one element per line (static text, field values,
    control names), in tree order."""
    lines: list[str] = []
    size = 0

    def walk(node: Any, depth: int) -> None:
        nonlocal size
        if depth > 40 or size > limit:
            return
        role = node.role
        text = ""
        if role == "AXStaticText" or role in ("AXTextField", "AXTextArea", "AXComboBox"):
            text = str(node.get("AXValue", "") or "")
        elif role in ("AXButton", "AXCheckBox", "AXRadioButton", "AXMenuButton", "AXPopUpButton", "AXLink"):
            text = name_text(node)
        if text.strip():
            lines.append(text.strip())
            size += len(text)
        if role not in ("AXTextField", "AXTextArea", "AXLink", "AXButton"):
            for child in node.get("AXChildren") or []:
                walk(child, depth + 1)

    walk(window, 0)
    return "\n".join(lines)


class Review:
    def __init__(self, text: str, pos: int = 0):
        self.text = text or ""
        self.pos = max(0, min(pos, max(len(self.text) - 1, 0)))

    def _line_bounds(self, pos: int) -> tuple[int, int]:
        start = self.text.rfind("\n", 0, pos) + 1
        end = self.text.find("\n", pos)
        return start, (end if end >= 0 else len(self.text))

    def line(self) -> str:
        s, e = self._line_bounds(self.pos)
        return self.text[s:e]

    def next_line(self) -> Optional[str]:
        _s, e = self._line_bounds(self.pos)
        if e >= len(self.text):
            return None
        self.pos = e + 1
        return self.line()

    def previous_line(self) -> Optional[str]:
        s, _e = self._line_bounds(self.pos)
        if s == 0:
            return None
        self.pos = self._line_bounds(s - 1)[0]
        return self.line()

    def word(self) -> str:
        for m in _WORD.finditer(self.text):
            if m.start() <= self.pos < m.end() or m.start() > self.pos:
                return m.group(0)
        return ""

    def next_word(self) -> Optional[str]:
        for m in _WORD.finditer(self.text):
            if m.start() > self.pos:
                self.pos = m.start()
                return m.group(0)
        return None

    def previous_word(self) -> Optional[str]:
        prev = None
        for m in _WORD.finditer(self.text):
            if m.start() >= self.pos:
                break
            prev = m
        if prev is None:
            return None
        self.pos = prev.start()
        return prev.group(0)

    def char(self) -> str:
        return self.text[self.pos] if self.pos < len(self.text) else ""

    def next_char(self) -> Optional[str]:
        if self.pos + 1 >= len(self.text):
            return None
        self.pos += 1
        return self.char()

    def previous_char(self) -> Optional[str]:
        if self.pos == 0:
            return None
        self.pos -= 1
        return self.char()

    def start_of_line(self) -> str:
        self.pos = self._line_bounds(self.pos)[0]
        return self.char()

    def end_of_line(self) -> str:
        s, e = self._line_bounds(self.pos)
        self.pos = max(s, e - 1)
        return self.char()

    def top(self) -> str:
        self.pos = 0
        return self.line()

    def bottom(self) -> str:
        self.pos = self._line_bounds(max(len(self.text) - 1, 0))[0]
        return self.line()
