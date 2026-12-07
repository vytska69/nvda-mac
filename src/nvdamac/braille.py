"""Braille through BRLTTY's BrlAPI (libbrlapi), which drives the braille displays.

NVDA has its own display drivers; on macOS BRLTTY already supports many displays over USB and
Bluetooth, so this writes NVDA's text to whatever BRLTTY has connected. Optional: without BRLTTY
running, nothing happens.
"""
from __future__ import annotations

import ctypes
import ctypes.util
import logging
import os
import threading
from typing import Optional

log = logging.getLogger(__name__)

PATHS = ("/opt/homebrew/lib/libbrlapi.dylib", "/usr/local/lib/libbrlapi.dylib", "/opt/local/lib/libbrlapi.dylib")


# BrlAPI key codes (brlapi_keycodes.h, brl_cmds.h): commands are TYPE_CMD | block << 16 | argument.
KEY_TYPE_MASK, KEY_TYPE_CMD = 0xE0000000, 0x20000000
BLK_BASIC, BLK_ROUTE, BLK_PASSCHAR, BLK_PASSDOTS = 0, 1, 0x20, 0x22
DOT_SPACE = 0x100                  # BRLAPI_DOTC: the space bar was part of the chord
CMD_LNUP, CMD_LNDN, CMD_TOP, CMD_BOT, CMD_FWINLT, CMD_FWINRT = 1, 2, 9, 10, 23, 24


def decode(code: int) -> tuple[int, int]:
    """(block, argument) of a command key from the display; (-1, 0) for other keys."""
    if code & KEY_TYPE_MASK != KEY_TYPE_CMD:
        return -1, 0
    return (code >> 16) & 0x1FFF, code & 0xFFFF


class Display:
    def __init__(self, on_key=None):
        path = next((p for p in PATHS if os.path.exists(p)), None) or ctypes.util.find_library("brlapi")
        if not path:
            raise RuntimeError("BrlAPI not found (install BRLTTY)")
        self.lib = ctypes.CDLL(path)
        self.lib.brlapi_openConnection.restype = ctypes.c_int
        if self.lib.brlapi_openConnection(None, None) < 0:
            raise RuntimeError("BRLTTY is not running")
        if self.lib.brlapi_enterTtyMode(-1, None) < 0:       # BRLAPI_TTY_DEFAULT
            self.lib.brlapi_closeConnection()
            raise RuntimeError("BRLTTY did not give the display")
        size = (ctypes.c_uint(), ctypes.c_uint())
        self.lib.brlapi_getDisplaySize(ctypes.byref(size[0]), ctypes.byref(size[1]))
        self.width = size[0].value or 40
        self.text, self.offset = "", 0
        self.cells, self.positions = "", []
        self.table: Optional[str] = None          # liblouis table; None: the text as it is (BRLTTY's table)
        self.on_key = on_key            # (block, argument) -> None, called on the main thread
        log.info("braille display: %d cells", self.width)
        if on_key is not None:
            threading.Thread(target=self._read_keys, daemon=True).start()

    def show(self, text: str, cursor: Optional[int] = None) -> None:
        """Shows a message from its start (or from the window holding the cursor); the display's
        keys scroll through the rest. cursor: a text offset shown with dots 7 and 8, as NVDA."""
        self.text, self.offset = text, 0
        self.cells, self.positions = translate(self.table, text)
        if cursor is not None and self.cells:
            cell = next((i for i, p in enumerate(self.positions) if p >= cursor), len(self.cells) - 1)
            if cell < len(self.cells):
                self.cells = self.cells[:cell] + chr(ord(self.cells[cell]) | 0xC0) + self.cells[cell + 1:] \
                    if 0x2800 <= ord(self.cells[cell]) <= 0x28FF else self.cells
            self.offset = (cell // self.width) * self.width
        self._write()

    def _write(self) -> None:
        self.lib.brlapi_writeText(-1, self.cells[self.offset:self.offset + self.width].encode("utf-8"))

    def source_index(self, cell: int) -> int:
        """The text offset under a routing key."""
        i = self.offset + cell
        if not self.positions:
            return i
        return self.positions[min(i, len(self.positions) - 1)]

    def scroll(self, step: int) -> bool:
        new = self.offset + step * self.width
        if new < 0 or new >= max(len(self.cells), 1):
            return False
        self.offset = new
        self._write()
        return True

    def _read_keys(self) -> None:
        code = ctypes.c_uint64()
        while True:
            if self.lib.brlapi_readKey(1, ctypes.byref(code)) != 1:
                return
            block, argument = decode(code.value)
            if block < 0:
                continue
            if block == BLK_BASIC and argument in (CMD_FWINLT, CMD_FWINRT):
                self._main(lambda a=argument: self.scroll(1 if a == CMD_FWINRT else -1))
            else:
                self._main(lambda b=block, a=argument: self.on_key(b, a))

    @staticmethod
    def _main(func) -> None:
        from PyObjCTools import AppHelper
        AppHelper.callAfter(func)

    def close(self) -> None:
        self.lib.brlapi_leaveTtyMode()
        self.lib.brlapi_closeConnection()


def translate(table: Optional[str], text: str) -> tuple[str, list[int]]:
    """Braille cells for text with a liblouis table (Unicode braille, which BRLTTY shows as dots), and
    the text offset of each cell; without a table or liblouis, the text itself."""
    if table:
        from . import louis
        lib = louis.get()
        if lib is not None:
            try:
                return lib.translate(table, text)
            except ValueError as e:
                log.warning("%s", e)
    return text, list(range(len(text)))


def connect(on_key=None) -> Optional[Display]:
    try:
        return Display(on_key)
    except Exception as e:
        log.info("no braille: %s", e)
        return None
