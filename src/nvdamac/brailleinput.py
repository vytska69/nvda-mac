"""Typing on the braille display's keys, NVDA's brailleInput: cells are back-translated with the
input table (liblouis) and typed into the focused app. With an uncontracted table each cell is
typed at once; with a contracted one the word is typed when Space is pressed. Dot 7 erases the last
cell, dot 8 (or Space with dot 8) is Enter."""
from __future__ import annotations

import logging
from typing import Callable

log = logging.getLogger(__name__)

DOT7, DOT8 = 0x40, 0x80


class BrailleInput:
    def __init__(self, table: str, type_text: Callable[[str], None], send_key: Callable[[str], None],
                 speak: Callable[[str], None] = lambda text: None):
        from . import louis
        self.table = table
        self.contracted = louis.is_contracted(table)
        self.type_text, self.send_key, self.speak = type_text, send_key, speak
        self.cells: list[int] = []
        self.modifiers: set = set()          # NVDA's braille modifier toggles: the next cell is a shortcut

    def _text(self, cells: list[int]) -> str:
        from . import louis
        lib = louis.get()
        return lib.back_translate(self.table, cells) if lib is not None else ""

    def dots(self, dots: int, space: bool = False) -> None:
        """A chord from the display: dots bits 0-7; space when the space bar was part of it."""
        dots &= 0xFF
        if space and dots == 0:
            self.flush()
            self.type_text(" ")
        elif dots == DOT7 and not space:
            if self.cells:
                self.cells.pop()
            else:
                self.send_key("backspace")
        elif dots == DOT8 or (space and dots & DOT8):
            self.flush()
            self.send_key("enter")
        elif self.contracted:
            self.cells.append(dots)
            self.speak(self._text([dots]))
        else:
            text = self._text([dots])
            if text and self.modifiers:
                order = ("nvda", "control", "option", "command", "shift")
                self.send_key("+".join([m for m in order if m in self.modifiers] + [text.lower()]))
                self.modifiers = set()
            elif text:
                self.type_text(text)

    def flush(self) -> None:
        if self.cells:
            text = self._text(self.cells)
            self.cells = []
            if text:
                self.type_text(text)
