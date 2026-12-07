"""Speech dictionaries, NVDA's speechDictHandler: replacements applied before speaking.

Same files and format as NVDA (an NVDA user can copy theirs): speechDicts/default.dic in the
configuration folder, one entry per line, `pattern<TAB>replacement<TAB>caseSensitive<TAB>type`,
with types 0 anywhere, 1 regular expression, 2 whole word, 3 part of word, 4 start of word,
5 end of word; "#" lines are comments, "\\#" a literal "#".
"""
from __future__ import annotations

import logging
import pathlib
import re
from dataclasses import dataclass
from typing import Optional

from . import config

log = logging.getLogger(__name__)

ANYWHERE, REGEXP, WORD, PART_OF_WORD, START_OF_WORD, END_OF_WORD = range(6)


@dataclass
class Entry:
    pattern: str
    replacement: str
    case_sensitive: bool = False
    type: int = ANYWHERE

    def __post_init__(self):
        p = re.escape(self.pattern)
        source = {
            REGEXP: self.pattern,
            WORD: rf"\b{p}\b",
            PART_OF_WORD: rf"(?<=\w){p}|{p}(?=\w)",
            START_OF_WORD: rf"\b{p}(?=\w)",
            END_OF_WORD: rf"(?<=\w){p}\b",
        }.get(self.type, p)
        self.compiled = re.compile(source, 0 if self.case_sensitive else re.IGNORECASE)

    def sub(self, text: str) -> str:
        replacement = self.replacement if self.type == REGEXP else self.replacement.replace("\\", "\\\\")
        return self.compiled.sub(replacement, text)


def parse(text: str) -> list[Entry]:
    entries = []
    for line in text.lstrip("﻿").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        fields = line.split("\t")
        if len(fields) != 4:
            continue
        try:
            entries.append(Entry(fields[0].replace(r"\#", "#"), fields[1].replace(r"\#", "#"),
                                 bool(int(fields[2])), int(fields[3])))
        except (ValueError, re.error) as e:
            log.warning("speech dictionary entry %r: %s", line, e)
    return entries


def path(name: str = "default") -> pathlib.Path:
    return config.path().parent / "speechDicts" / f"{name}.dic"


_cache: dict = {}


def entries(name: str = "default") -> list[Entry]:
    p = path(name)
    try:
        stamp = p.stat().st_mtime
    except OSError:
        return []
    if _cache.get(name, (None,))[0] != stamp:
        _cache[name] = (stamp, parse(p.read_text(encoding="utf-8", errors="replace")))
    return _cache[name][1]


# NVDA's three dictionaries, applied in its order: temporary (this session only), the current
# voice's, then the default one.
ACTIVE = ["temporary", "default"]
TEMPORARY: list[Entry] = []


def process(text: str, extra: Optional[list[Entry]] = None) -> str:
    chain = list(extra or [])
    for name in ACTIVE:
        chain += TEMPORARY if name == "temporary" else entries(name)
    for entry in chain:
        text = entry.sub(text)
    return text


def voice_dictionary_name(synth: str, voice) -> str:
    import re
    return "voice-" + re.sub(r"[^A-Za-z0-9_.-]", "_", f"{synth}-{voice or 'default'}")


def save(items: list[Entry], name: str = "default") -> None:
    """Writes a dictionary in NVDA's format."""
    def esc(text):
        return text.replace("#", "\\#")
    lines = [f"{esc(e.pattern)}\t{esc(e.replacement)}\t{int(e.case_sensitive)}\t{e.type}" for e in items]
    p = path(name)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    _cache.pop(name, None)
