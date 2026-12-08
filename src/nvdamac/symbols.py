"""Punctuation and symbol names, from NVDA's symbols.dic (NVDA's characterProcessing).

A symbol is spoken when its level is at or below the user's punctuation level (none, some, most,
all); reading a single character speaks every symbol. Each language's file extends English.
"""
from __future__ import annotations

import functools
import re
from dataclasses import dataclass
from typing import Optional

from . import i18n

LEVELS = {"none": 0, "some": 100, "most": 200, "all": 300, "char": 1000}
_ESCAPES = {"\\#": "#", "\\t": "\t", "\\n": "\n", "\\r": "\r", "\\0": "\0", "\\f": "\f", "\\\\": "\\"}


@dataclass
class Symbol:
    identifier: str
    replacement: Optional[str] = None
    level: Optional[int] = None
    preserve: Optional[str] = None


def _unescape(text: str) -> str:
    return re.sub(r"\\[#tnr0f\\]", lambda m: _ESCAPES[m.group(0)], text)


def parse(text: str) -> tuple[dict[str, str], dict[str, Symbol]]:
    complex_symbols: dict[str, str] = {}
    symbols: dict[str, Symbol] = {}
    section = None
    for raw in text.splitlines():
        line = raw.rstrip("\r\n")
        if not line or line.startswith("#"):
            continue
        if line in ("complexSymbols:", "symbols:"):
            section = line[:-1]
            continue
        fields = line.split("\t")
        if section == "complexSymbols" and len(fields) >= 2:
            complex_symbols[_unescape(fields[0])] = fields[1]
        elif section == "symbols":
            ident = _unescape(fields[0])
            # Fields: identifier, replacement, level, preserve, then "# display name". "-" means inherit.
            values = [f for f in fields[1:] if not f.startswith("#")]
            sym = Symbol(ident)
            if len(values) > 0 and values[0] != "-":
                sym.replacement = values[0]
            if len(values) > 1 and values[1] not in ("-", ""):
                sym.level = LEVELS.get(values[1])
            if len(values) > 2 and values[2] not in ("-", ""):
                sym.preserve = values[2]
            symbols[ident] = sym
    return complex_symbols, symbols


class Processor:
    def __init__(self, sources: list[str]):
        self.complex: dict[str, str] = {}
        self.symbols: dict[str, Symbol] = {}
        for text in sources:                      # English first, then the language on top
            complex_symbols, symbols = parse(text)
            self.complex.update(complex_symbols)
            for ident, sym in symbols.items():
                base = self.symbols.get(ident)
                if base is not None:
                    sym = Symbol(ident, sym.replacement if sym.replacement is not None else base.replacement,
                                 sym.level if sym.level is not None else base.level,
                                 sym.preserve if sym.preserve is not None else base.preserve)
                self.symbols[ident] = sym
        for sym in self.symbols.values():
            if sym.level is None:
                sym.level = LEVELS["all"]
            if sym.preserve is None:
                sym.preserve = "never"
        parts = []
        for ident, pattern in self.complex.items():
            if ident in self.symbols:
                parts.append(f"(?P<c{len(parts)}>{pattern})")
        self.complex_groups = {f"c{i}": ident for i, ident in enumerate(i for i in self.complex if i in self.symbols)}
        multi = sorted((s for s in self.symbols if len(s) > 1 and s not in self.complex), key=len, reverse=True)
        if multi:
            parts.append("(?P<multi>" + "|".join(re.escape(s) for s in multi) + ")")
        single = [s for s in self.symbols if len(s) == 1]
        if single:
            parts.append("(?P<single>[" + "".join(re.escape(s) for s in single) + "])")
        self.regex = re.compile("|".join(parts), re.UNICODE) if parts else None

    def process(self, text: str, level: str = "some") -> str:
        if self.regex is None or not text:
            return text
        threshold = LEVELS.get(level, LEVELS["some"])

        def replace(m: re.Match) -> str:
            ident = next((self.complex_groups[g] for g, v in m.groupdict().items() if v and g in self.complex_groups), None)
            if ident is None:
                ident = m.group(0)
            sym = self.symbols.get(ident)
            if sym is None or sym.replacement is None:
                return m.group(0)
            # NVDA's SpeechSymbolProcessor: a preserved symbol stays (after its name, so the voice still
            # pauses on it, or alone when it has no name: "1.5" keeps its decimal point).
            if sym.preserve == "always" or (sym.preserve == "norep" and threshold < sym.level):
                suffix = m.group(0)
            else:
                suffix = " "
            if threshold >= sym.level and sym.replacement:
                return f" {sym.replacement}{suffix}"
            return suffix

        return re.sub(r"[ \t]{2,}", " ", self.regex.sub(replace, text)).strip()

    def character(self, char: str) -> str:
        """How one character is spoken when spelled or read alone."""
        sym = self.symbols.get(char)
        if sym is not None and sym.replacement:
            return sym.replacement
        return char


@functools.lru_cache(maxsize=8)
def processor(lang: str) -> Processor:
    sources = []
    for candidate in ("en", lang.split("_")[0], lang):
        # Later sources win: the Unicode Consortium's names (nvda-cldr) first, NVDA's own symbols
        # over them, as NVDA ranks them; each language over English.
        for name in ("cldr.dic", "symbols.dic") if INCLUDE_CLDR else ("symbols.dic",):
            path = i18n.LOCALE_DIR / candidate / name
            if path.exists():
                text = path.read_text(encoding="utf-8").lstrip("\ufeff")
                if text not in sources:
                    sources.append(text)
    user = user_symbols_path(lang)                 # the user's own pronunciations (NVDA's symbols-<lang>.dic)
    if user.exists():
        sources.append(user.read_text(encoding="utf-8").lstrip("\ufeff"))
    return Processor(sources)


def user_symbols_path(lang: str):
    from . import config
    return config.path().parent / f"symbols-{lang}.dic"


def save_user_symbol(lang: str, identifier: str, replacement: str, level: str) -> None:
    """Writes one symbol's pronunciation to the user's symbols-<lang>.dic, keeping the others."""
    path = user_symbols_path(lang)
    entries: dict[str, str] = {}
    if path.exists():
        in_symbols = False
        for line in path.read_text(encoding="utf-8").lstrip("\ufeff").splitlines():
            if line.strip() == "symbols:":
                in_symbols = True
            elif in_symbols and line and not line.startswith("#") and "\t" in line:
                entries[line.split("\t", 1)[0]] = line
    key = identifier.replace("\\", "\\\\").replace("#", "\\#").replace("\t", "\\t")
    entries[key] = f"{key}\t{replacement}\t{level}"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("symbols:\n" + "\n".join(entries.values()) + "\n", encoding="utf-8")
    processor.cache_clear()


INCLUDE_CLDR = True


# NVDA's "Trust voice's language when processing characters and symbols": the voice's language
# (set by the screen reader) instead of NVDA's own.
VOICE_LANGUAGE: Optional[str] = None


def _language(lang: Optional[str]) -> str:
    return lang or VOICE_LANGUAGE or i18n.language


def process(text: str, level: str = "some", lang: Optional[str] = None) -> str:
    return processor(_language(lang)).process(text, level)


def character(char: str, lang: Optional[str] = None) -> str:
    return processor(_language(lang)).character(char)


@functools.lru_cache(maxsize=8)
def _descriptions(lang: str) -> dict[str, str]:
    """NVDA's characterDescriptions.dic: "a\talfa" (the phonetic alphabet and similar)."""
    table: dict[str, str] = {}
    for candidate in ("en", lang.split("_")[0], lang):
        path = i18n.LOCALE_DIR / candidate / "characterDescriptions.dic"
        if not path.exists():
            continue
        for raw in path.read_text(encoding="utf-8").lstrip("\ufeff").splitlines():
            if not raw or raw.startswith("#") or "\t" not in raw:
                continue
            char, *descs = raw.split("\t")
            if len(char) == 1 and descs:
                table[char] = descs[0]
    return table


def description(char: str, lang: Optional[str] = None) -> Optional[str]:
    """How NVDA describes a character when it is reported twice ("a" -> "alfa")."""
    lang = lang or i18n.language
    return _descriptions(lang).get(char.lower()) or _descriptions(lang).get(char)
