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
from typing import Optional

log = logging.getLogger(__name__)

PATHS = ("/opt/homebrew/lib/libbrlapi.dylib", "/usr/local/lib/libbrlapi.dylib", "/opt/local/lib/libbrlapi.dylib")


class Display:
    def __init__(self):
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
        log.info("braille display: %d cells", self.width)

    def show(self, text: str) -> None:
        """Shows the start of a message, as NVDA's braille message (scrolling comes later)."""
        cells = text[: self.width].encode("utf-8")
        self.lib.brlapi_writeText(-1, cells)                  # BRLAPI_CURSOR_OFF

    def close(self) -> None:
        self.lib.brlapi_leaveTtyMode()
        self.lib.brlapi_closeConnection()


def connect() -> Optional[Display]:
    try:
        return Display()
    except Exception as e:
        log.info("no braille: %s", e)
        return None
