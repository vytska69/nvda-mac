"""Translations: NVDA's own messages in every language NVDA ships (imported by
tools/import_nvda_locale.py into locale/<lang>/messages.json).

`_`, `pgettext` and `ngettext` work like NVDA's: the English message is the key, so a message NVDA
translators have already translated is spoken in the user's language with no extra work.
"""
from __future__ import annotations

import gettext as _gettext
import json
import pathlib
from typing import Optional

LOCALE_DIR = pathlib.Path(__file__).resolve().parent / "locale"

_messages: dict = {}
_plural = lambda n: int(n != 1)  # noqa: E731
language = "en"


def available_languages() -> list[str]:
    langs = {"en"}
    if LOCALE_DIR.is_dir():
        langs.update(p.name for p in LOCALE_DIR.iterdir() if p.is_dir())
    return sorted(langs)


def system_language() -> str:
    """The first of the user's preferred macOS languages, e.g. "lt" or "pt_BR"."""
    try:
        from Foundation import NSLocale
        preferred = NSLocale.preferredLanguages()
        if preferred:
            return str(preferred[0]).replace("-", "_")
    except Exception:
        pass
    return "en"


def resolve(lang: str) -> str:
    """Closest available NVDA locale for a tag: "lt_LT" -> "lt", "pt-BR" -> "pt_BR", "zh-Hans" -> "zh_CN"."""
    lang = (lang or "en").replace("-", "_")
    if lang == "auto":
        lang = system_language()
    langs = available_languages()
    aliases = {"zh_Hans": "zh_CN", "zh_Hant": "zh_TW", "nb": "nb_NO", "nn": "nn_NO", "pt": "pt_PT"}
    for candidate in (lang, aliases.get(lang, ""), "_".join(lang.split("_")[:2]), lang.split("_")[0],
                      aliases.get(lang.split("_")[0], "")):
        if candidate in langs:
            return candidate
        for available in langs:            # "zh_Hans_CN" -> "zh_CN", "pt" -> "pt_BR"
            if candidate and available.split("_")[0] == candidate and candidate != "en":
                return available
    return "en"


def set_language(lang: str) -> str:
    """Loads a language ("auto" = macOS's); returns the NVDA locale actually used."""
    global _messages, _plural, language
    language = resolve(lang)
    _messages, _plural = {}, (lambda n: int(n != 1))
    path = LOCALE_DIR / language / "messages.json"
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        _messages = data.get("messages", {})
        try:
            _plural = _gettext.c2py(data.get("plural", "n != 1"))
        except (ValueError, AttributeError):
            pass
    return language


def _(message: str) -> str:
    return _messages.get(message) or message


def pgettext(context: str, message: str) -> str:
    return _messages.get(f"{context}\x04{message}") or message


def ngettext(singular: str, plural: str, n: int) -> str:
    forms = _messages.get(f"{singular}\x00{plural}")
    if forms:
        index = _plural(n)
        if 0 <= index < len(forms):
            return forms[index]
    return singular if n == 1 else plural


def N_(message: str) -> str:
    """Marks a message for the importer without translating it yet."""
    return message


def locale_file(name: str, lang: Optional[str] = None) -> Optional[pathlib.Path]:
    """A per-language data file (symbols.dic, characterDescriptions.dic), falling back to English."""
    for candidate in (lang or language, (lang or language).split("_")[0], "en"):
        path = LOCALE_DIR / candidate / name
        if path.exists():
            return path
    return None
