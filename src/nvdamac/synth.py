"""Choosing the synthesiser, NVDA's synthDriverHandler: the system voices, eSpeak NG or NV Speech
Player."""
from __future__ import annotations

import logging
from typing import Any

log = logging.getLogger(__name__)

SYNTHS = ("system", "espeak", "nvSpeechPlayer")
NAMES = {"system": "macOS", "espeak": "eSpeak NG", "nvSpeechPlayer": "nvSpeechPlayer"}


def make(name: str, voice: Any, rate: Any, level: str, language: str):
    """A speech object for the synthesiser; raises if it cannot start."""
    if name == "espeak":
        from .espeak import EspeakSpeech
        return EspeakSpeech(voice or language, rate, level)
    if name == "nvSpeechPlayer":
        from .speechplayer import SpeechPlayerSpeech
        return SpeechPlayerSpeech(voice, rate, level, language=language)
    from .speech import Speech
    return Speech(voice, rate, level)
