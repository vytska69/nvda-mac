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
