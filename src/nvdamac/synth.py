"""Choosing the synthesiser, NVDA's synthDriverHandler: the system voices, eSpeak NG or NV Speech
Player."""
from __future__ import annotations

import logging
from typing import Any, Optional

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


def probe(name: str, language: str, timeout: float = 20.0) -> Optional[str]:
    """Starts the synthesiser in a separate process and has it say a word, before NVDA switches to it:
    a synthesiser whose library crashes or hangs then takes only that process down, not NVDA (which
    would leave the user without speech). None if it worked, else why not."""
    import subprocess
    import sys
    if name == "system":
        return None
    exe = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, "-m", "nvdamac"]
    try:
        out = subprocess.run(exe + ["--probe-synth", name, "--language", language], capture_output=True,
                             text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        log.warning("synthesizer %s: no answer in %s s", name, timeout)
        return "timeout"
    result = (out.stdout.strip().splitlines() or [""])[-1]
    if out.returncode != 0 or result != "ok":
        log.warning("synthesizer %s failed its trial (exit %s): %s %s", name, out.returncode, result,
                    out.stderr.strip()[-2000:])
        return result or f"exit {out.returncode}"
    return None
