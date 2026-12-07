"""Speech output, NVDA's synthDriver layer: the system voices through AVSpeechSynthesizer.

eSpeak NG (which NVDA ships) runs on macOS too and can be added as another driver with the same
methods.
"""
from __future__ import annotations

import logging

log = logging.getLogger(__name__)


class Speech:
    """Speaks text; new speech cuts the old off, as NVDA does when focus moves."""

    def __init__(self, voice_language: str | None = None, rate: float | None = None):
        import AVFoundation as AV

        self.AV = AV
        self.synth = AV.AVSpeechSynthesizer.alloc().init()
        self.voice = AV.AVSpeechSynthesisVoice.voiceWithLanguage_(voice_language) if voice_language else None
        if voice_language and self.voice is None:
            log.warning("no system voice for %s; using the default voice", voice_language)
        self.rate = rate
        self.enabled = True

    def speak(self, text: str, interrupt: bool = True) -> None:
        if not text or not self.enabled:
            return
        log.info("speak: %s", text)
        if interrupt:
            self.cancel()
        utterance = self.AV.AVSpeechUtterance.speechUtteranceWithString_(text)
        if self.voice is not None:
            utterance.setVoice_(self.voice)
        if self.rate is not None:
            utterance.setRate_(self.rate)
        self.synth.speakUtterance_(utterance)

    def cancel(self) -> None:
        if self.synth.isSpeaking():
            self.synth.stopSpeakingAtBoundary_(self.AV.AVSpeechBoundaryImmediate)

    def toggle(self) -> bool:
        if self.enabled:
            self.cancel()
        self.enabled = not self.enabled
        return self.enabled


class LogSpeech:
    """Prints instead of speaking (--no-speech, and tests)."""

    def __init__(self):
        self.enabled = True
        self.spoken: list[str] = []

    def speak(self, text: str, interrupt: bool = True) -> None:
        if text and self.enabled:
            self.spoken.append(text)
            print(f"speak: {text}", flush=True)

    def cancel(self) -> None:
        pass

    def toggle(self) -> bool:
        self.enabled = not self.enabled
        return self.enabled
