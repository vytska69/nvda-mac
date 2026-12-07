"""Braille translation with liblouis, as NVDA does (brew install liblouis): contracted and
uncontracted tables for every language NVDA lists (braille_tables.json, imported from NVDA's
brailleTables), with the cell -> character mapping that routing keys need.
"""
from __future__ import annotations

import ctypes
import ctypes.util
import functools
import json
import logging
import os
import pathlib
from typing import Optional

log = logging.getLogger(__name__)

PATHS = ("/opt/homebrew/lib/liblouis.dylib", "/usr/local/lib/liblouis.dylib", "/opt/local/lib/liblouis.dylib")
DOTS_IO, UC_BRL = 4, 64
PATTERNS = "braille-patterns.cti"           # lets Unicode braille through unchanged, as NVDA adds it


@functools.lru_cache(maxsize=1)
def catalogue() -> dict:
    return json.loads((pathlib.Path(__file__).parent / "braille_tables.json").read_text(encoding="utf-8"))


def tables(output: bool = True) -> list[dict]:
    key = "output" if output else "input"
    return [t for t in catalogue()["tables"] if t.get(key, True)]


def default_table(language: str) -> str:
    """NVDA's getDefaultTableForCurLang: the table marked for the language, else its base language,
    else Unified English Braille grade 1."""
    lang = (language or "en").replace("-", "_")
    for candidate in (lang, lang.split("_")[0]):
        for t in catalogue()["tables"]:
            if candidate in t.get("outputForLangs", []):
                return t["file"]
    return catalogue()["default"]


def default_input_table(language: str) -> str:
    lang = (language or "en").replace("-", "_")
    for candidate in (lang, lang.split("_")[0]):
        for t in catalogue()["tables"]:
            if candidate in t.get("inputForLangs", []):
                return t["file"]
    return catalogue()["default"]


def is_contracted(file_name: str) -> bool:
    return any(t["file"] == file_name and t.get("contracted") for t in catalogue()["tables"])


def resolve(table: Optional[str], language: str, input: bool = False) -> str:
    if not table or table == "auto":
        return default_input_table(language) if input else default_table(language)
    return catalogue()["renamed"].get(table, table)


def table_name(file_name: str) -> str:
    for t in catalogue()["tables"]:
        if t["file"] == file_name:
            return t["name"]
    return file_name


class Louis:
    def __init__(self):
        from . import bundle
        path = bundle.path("liblouis.dylib") or bundle.path("liblouis.20.dylib") or \
            next((p for p in PATHS if os.path.exists(p)), None) or ctypes.util.find_library("louis")
        if not path:
            raise RuntimeError("liblouis not found: brew install liblouis")
        self.lib = ctypes.CDLL(path)
        tables = bundle.path("liblouis-data")
        if tables:                                  # <data>/liblouis/tables, inside the app
            self.lib.lou_setDataPath.argtypes = [ctypes.c_char_p]
            self.lib.lou_setDataPath(tables.encode())
        self.lib.lou_charSize.restype = ctypes.c_int
        self.char_size = self.lib.lou_charSize()
        self.wchar = ctypes.c_uint16 if self.char_size == 2 else ctypes.c_uint32
        self.encoding = "utf-16-le" if self.char_size == 2 else "utf-32-le"
        IP = ctypes.POINTER(ctypes.c_int)
        self.lib.lou_translate.argtypes = [ctypes.c_char_p, ctypes.c_void_p, IP, ctypes.c_void_p, IP,
                                           ctypes.c_void_p, ctypes.c_char_p, IP, IP, IP, ctypes.c_int]
        self.lib.lou_translate.restype = ctypes.c_int

    def back_translate(self, table: str, dots: list[int]) -> str:
        """Text for braille cells typed on a display (dots: bit 0 = dot 1 ... bit 7 = dot 8)."""
        if not dots:
            return ""
        in_buf = (self.wchar * len(dots))(*[0x8000 | d for d in dots])
        room = len(dots) * 8 + 16
        out_buf = (self.wchar * room)()
        n, out_len = ctypes.c_int(len(dots)), ctypes.c_int(room)
        fn = self.lib.lou_backTranslateString
        fn.argtypes = [ctypes.c_char_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_int), ctypes.c_void_p,
                       ctypes.POINTER(ctypes.c_int), ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
        if not fn(f"{PATTERNS},{table}".encode(), in_buf, ctypes.byref(n), out_buf, ctypes.byref(out_len),
                  None, None, DOTS_IO):
            raise ValueError(f"liblouis could not back-translate with {table}")
        return bytes(out_buf)[:out_len.value * self.char_size].decode(self.encoding, "replace")

    def translate(self, table: str, text: str, cursor: int = -1) -> tuple[str, list[int]]:
        """(Unicode braille, the text offset each cell came from)."""
        if not text:
            return "", []
        raw = text.encode(self.encoding)
        in_len = len(raw) // self.char_size
        in_buf = (self.wchar * in_len).from_buffer_copy(raw)
        room = in_len * 4 + 16
        out_buf = (self.wchar * room)()
        in_pos = (ctypes.c_int * room)()
        out_len = ctypes.c_int(room)
        n = ctypes.c_int(in_len)
        cur = ctypes.c_int(cursor)
        tables_ = f"{PATTERNS},{table}".encode()
        ok = self.lib.lou_translate(tables_, in_buf, ctypes.byref(n), out_buf, ctypes.byref(out_len), None, None,
                                    None, in_pos, ctypes.byref(cur) if cursor >= 0 else None, DOTS_IO | UC_BRL)
        if not ok:
            raise ValueError(f"liblouis could not translate with {table}")
        cells = bytes(out_buf)[:out_len.value * self.char_size].decode(self.encoding, "replace")
        # dotsIO | ucBrl gives U+2800 + dots, with 0x8000 set on each cell (liblouis' "virtual dots" bit).
        cells = "".join(chr(0x2800 | (ord(c) & 0xFF)) for c in cells)
        positions = list(in_pos[:out_len.value])
        if self.char_size == 2 and any(ord(c) > 0xFFFF for c in text):
            positions = _utf16_to_index(text, positions)
        return cells, positions


def _utf16_to_index(text: str, positions: list[int]) -> list[int]:
    units, mapping = 0, []
    for i, c in enumerate(text):
        mapping += [i] * (2 if ord(c) > 0xFFFF else 1)
        units += 1
    return [mapping[min(p, len(mapping) - 1)] for p in positions]


_instance: Optional[Louis] = None


def get() -> Optional[Louis]:
    global _instance
    if _instance is None:
        try:
            _instance = Louis()
        except Exception as e:
            log.info("no liblouis: %s", e)
            return None
    return _instance
