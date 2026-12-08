"""Speech output, NVDA's speech and synthDriver layers.

Text goes through NVDA's symbol processing (punctuation level) before the voice gets it.
`Speech` uses the system voices through AVSpeechSynthesizer; `LogSpeech` prints (tests,
--no-speech). eSpeak NG, which NVDA ships, can be added as another driver with the same methods.
"""
from __future__ import annotations

import logging
from typing import Callable, Optional

from . import symbols

log = logging.getLogger(__name__)


class BaseSpeech:
    last_audio = 0.0            # when the synthesiser last really started making sound (monotonic)

    def heard(self) -> None:
        import time
        self.last_audio = time.monotonic()

    def __init__(self, symbol_level: str = "some"):
        self.enabled = True
        self.symbol_level = symbol_level

    def prepare(self, text: str, level: Optional[str] = None) -> str:
        from . import speechdict
        return symbols.process(speechdict.process(text), level or self.symbol_level)

    def speak(self, text: str, interrupt: bool = True, done: Optional[Callable[[], None]] = None) -> None:
        raise NotImplementedError

    cap_pitch_change = 30          # percent, NVDA's default "capital pitch change"

    def voice_language(self) -> Optional[str]:
        """The language of the current voice (None: not known)."""
        return None

    def speak_character(self, char: str, interrupt: bool = True) -> None:
        """One character, as when arrowing over it: symbols always by name, "space", "tab";
        capitals at a higher pitch, as NVDA."""
        if not char:
            return
        name = symbols.character(char)
        upper = char.isupper()
        pitch = 1 + self.cap_pitch_change / 100 if upper and self.cap_pitch_change else None
        text = name if name != char or not char.strip() else char
        if upper and self.say_cap:
            from .i18n import _
            text = _("cap %s") % text
        if upper and self.beep_caps:
            from .addonapi import beep
            beep(2000, 50)
        self.speak(text, interrupt, raw=True, pitch=pitch)

    say_cap = False          # NVDA's "Say cap before capitals"
    beep_caps = False        # NVDA's "Beep for capitals"

    def set_voice(self, voice: Optional[str]) -> None:
        pass

    # NVDA's voice settings, 0-100 (50 the synthesiser's normal); those a synthesiser lacks are ignored.
    pitch, volume, inflection = 50, 100, 50

    def set_pitch(self, value: int) -> None:
        self.pitch = value

    def set_volume(self, value: int) -> None:
        self.volume = value

    def set_inflection(self, value: int) -> None:
        self.inflection = value

    supported_settings = ("voice", "rate", "pitch", "volume")
    rate_boost = False

    def set_rate(self, rate: Optional[float]) -> None:
        self.rate = rate

    def set_rate_boost(self, on: bool) -> None:
        self.rate_boost = bool(on)
        self.set_rate(self.rate)

    def current_voice(self) -> Optional[str]:
        """The identifier of the voice speaking now (the Voice combo box shows it)."""
        return getattr(self, "voice_id", None)

    def speak_lines(self, lines: list[tuple[int, str]], on_line: Callable[[int], None]) -> None:
        """Say all: speaks the lines in turn, calling on_line(i) as each starts (moves the caret)."""
        self.cancel()
        for i, text in lines:
            self.speak(text, interrupt=False, started=lambda i=i: on_line(i))

    def cancel(self) -> None:
        raise NotImplementedError

    def toggle(self) -> bool:
        if self.enabled:
            self.cancel()
        self.enabled = not self.enabled
        return self.enabled


class Speech(BaseSpeech):
    """The system voices (AVSpeechSynthesizer). Where PyObjC's AVFoundation cannot load (it needs
    Swift libraries some Macs do not have), the same voices through NSSpeechSynthesizer instead."""

    def __new__(cls, *args, **kwargs):
        try:
            import AVFoundation  # noqa: F401
        except ImportError:
            log.warning("AVFoundation unavailable; system voices through NSSpeechSynthesizer", exc_info=True)
            return LegacySpeech(*args, **kwargs)
        return super().__new__(cls)

    def __init__(self, voice: Optional[str] = None, rate: Optional[float] = None, symbol_level: str = "some"):
        super().__init__(symbol_level)
        import AVFoundation as AV

        self.AV = AV
        self.synth = AV.AVSpeechSynthesizer.alloc().init()
        self.voice = None
        if voice:
            self.voice = AV.AVSpeechSynthesisVoice.voiceWithIdentifier_(voice) or \
                AV.AVSpeechSynthesisVoice.voiceWithLanguage_(voice)
            if self.voice is None:
                log.warning("no system voice %s; using the default voice", voice)
        self.rate = rate
        self.callbacks: dict = {}       # AVSpeechUtterance -> (started, done); keeps it alive too

        self.delegate = _delegate_class().alloc().init()
        self.delegate.speech = self
        self.synth.setDelegate_(self.delegate)

    def speak(self, text: str, interrupt: bool = True, done: Optional[Callable[[], None]] = None,
              started: Optional[Callable[[], None]] = None, raw: bool = False, pitch: Optional[float] = None,
              language: Optional[str] = None) -> None:
        if not text or not self.enabled:
            return
        spoken = text if raw else self.prepare(text)
        if not spoken.strip():
            return
        log.info("speak: %s", spoken)
        if interrupt:
            self.cancel()
        utterance = self.AV.AVSpeechUtterance.speechUtteranceWithString_(spoken)
        voice = self.voice
        if language and (voice is None or not str(voice.language()).lower().startswith(language.lower()[:2])):
            # Automatic language switching: text marked as another language gets that language's voice.
            voice = self.AV.AVSpeechSynthesisVoice.voiceWithLanguage_(language.replace("_", "-")) or voice
        if voice is not None:
            utterance.setVoice_(voice)
        if self.pitch != 50:
            utterance.setPitchMultiplier_(max(0.5, min(2.0, 0.5 + self.pitch / 100 * 1.5 if self.pitch < 50 else
                                                     1.0 + (self.pitch - 50) / 50)))
        if self.volume != 100:
            utterance.setVolume_(self.volume / 100)
        if self.rate is not None:
            utterance.setRate_(self._av_rate())
        if pitch is not None:
            utterance.setPitchMultiplier_(pitch)
        if started or done:
            self.callbacks[utterance] = (started, done)
        self.synth.speakUtterance_(utterance)

    supported_settings = ("language", "voice", "rate", "rateBoost", "pitch", "volume")

    def voice_language(self) -> Optional[str]:
        voice = self.voice or self.AV.AVSpeechSynthesisVoice.voiceWithLanguage_(None)
        return str(voice.language()).replace("-", "_") if voice is not None else None

    def current_voice(self) -> Optional[str]:
        voice = self.voice or self.AV.AVSpeechSynthesisVoice.voiceWithLanguage_(None)
        return str(voice.identifier()) if voice is not None else None

    def _av_rate(self) -> Optional[float]:
        """NVDA's rate (0..1) as AVSpeech's: up to the normal fast rate, or with Rate boost up to the
        fastest the voice can go."""
        if self.rate is None:
            return None
        low, high = self.AV.AVSpeechUtteranceMinimumSpeechRate, self.AV.AVSpeechUtteranceMaximumSpeechRate
        if self.rate_boost:                     # the fast half of the range, as NVDA's Rate boost
            low = (low + high) / 2
        return low + (high - low) * self.rate

    def set_voice(self, voice: Optional[str]) -> None:
        AV = self.AV
        self.voice = (AV.AVSpeechSynthesisVoice.voiceWithIdentifier_(voice) or
                      AV.AVSpeechSynthesisVoice.voiceWithLanguage_(voice)) if voice else None

    def cancel(self) -> None:
        self.callbacks.clear()
        if self.synth.isSpeaking():
            self.synth.stopSpeakingAtBoundary_(self.AV.AVSpeechBoundaryImmediate)

    @staticmethod
    def voices() -> list[tuple[str, str, str]]:
        try:
            import AVFoundation as AV
        except ImportError:
            return LegacySpeech.voices()
        # Siri voices are listed but stay silent for other apps; leave them out.
        return [(str(v.identifier()), str(v.name()), str(v.language())) for v in AV.AVSpeechSynthesisVoice.speechVoices()
                if "siri" not in str(v.identifier()).lower()]


class LegacySpeech(BaseSpeech):
    """The system voices through AppKit's NSSpeechSynthesizer (no Swift libraries needed)."""

    def __init__(self, voice: Optional[str] = None, rate: Optional[float] = None, symbol_level: str = "some"):
        super().__init__(symbol_level)
        import AppKit
        self.AppKit = AppKit
        self.synth = AppKit.NSSpeechSynthesizer.alloc().initWithVoice_(None)
        self.queue: list = []            # (text, started, done, voice) waiting behind the one speaking
        self.current = None
        self.rate = rate
        self.set_voice(voice)
        self.delegate = _legacy_delegate_class().alloc().init()
        self.delegate.speech = self
        self.synth.setDelegate_(self.delegate)

    def set_voice(self, voice: Optional[str]) -> None:
        self.voice = self._find(voice) if voice else None

    def _find(self, voice: str) -> Optional[str]:
        ids = [str(v) for v in self.AppKit.NSSpeechSynthesizer.availableVoices()]
        if voice in ids:
            return voice
        lang = voice.replace("-", "_").lower()
        for v in ids:
            attrs = self.AppKit.NSSpeechSynthesizer.attributesForVoice_(v) or {}
            if str(attrs.get("VoiceLocaleIdentifier", "")).lower().startswith(lang[:2]):
                return v
        return None

    def speak(self, text, interrupt=True, done=None, started=None, raw=False, pitch=None, language=None):
        if not text or not self.enabled:
            return
        spoken = text if raw else self.prepare(text)
        if not spoken.strip():
            return
        if interrupt:
            self.cancel()
        voice = self.voice
        if language and not (voice or "").lower().count(language.lower()[:2]):
            voice = self._find(language) or voice
        self.queue.append((spoken, started, done, voice))
        if self.current is None:
            self._next()

    def _next(self) -> None:
        if not self.queue:
            self.current = None
            return
        text, started, done, voice = self.current = self.queue.pop(0)
        if voice:
            self.synth.setVoice_(voice)
        if self.rate is not None:
            self.synth.setRate_(90 + self.rate * 360)          # AV's 0..1 to words a minute
        self.synth.setVolume_(self.volume / 100)
        self.synth.startSpeakingString_(text)
        self.heard()
        if started:
            started()

    def finished(self) -> None:
        current, self.current = self.current, None
        if current and current[2]:
            current[2]()
        self._next()

    def cancel(self) -> None:
        self.queue.clear()
        self.current = None
        if self.synth.isSpeaking():
            self.synth.stopSpeaking()

    @staticmethod
    def voices() -> list[tuple[str, str, str]]:
        import AppKit
        out = []
        for v in AppKit.NSSpeechSynthesizer.availableVoices():
            attrs = AppKit.NSSpeechSynthesizer.attributesForVoice_(v) or {}
            out.append((str(v), str(attrs.get("VoiceName", v)), str(attrs.get("VoiceLocaleIdentifier", ""))))
        return out


_LEGACY_DELEGATE = None


def _legacy_delegate_class():
    global _LEGACY_DELEGATE
    if _LEGACY_DELEGATE is None:
        from Foundation import NSObject

        class NVDAMacLegacySpeechDelegate(NSObject):
            def speechSynthesizer_didFinishSpeaking_(self, synth, finished):
                if finished:
                    self.speech.finished()

        _LEGACY_DELEGATE = NVDAMacLegacySpeechDelegate
    return _LEGACY_DELEGATE


_DELEGATE = None


def _delegate_class():
    """AVSpeechSynthesizer's delegate, defined once (an Objective-C class can be defined only once)."""
    global _DELEGATE
    if _DELEGATE is None:
        from Foundation import NSObject

        class NVDAMacSpeechDelegate(NSObject):
            def speechSynthesizer_didStartSpeechUtterance_(self, synth, utterance):
                self.speech.heard()
                started = self.speech.callbacks.get(utterance, (None, None))[0]
                if started:
                    started()

            def speechSynthesizer_didFinishSpeechUtterance_(self, synth, utterance):
                done = self.speech.callbacks.pop(utterance, (None, None))[1]
                if done:
                    done()

            def speechSynthesizer_didCancelSpeechUtterance_(self, synth, utterance):
                self.speech.callbacks.pop(utterance, None)

        _DELEGATE = NVDAMacSpeechDelegate
    return _DELEGATE


class LogSpeech(BaseSpeech):
    """Prints instead of speaking (--no-speech, and tests)."""

    def __init__(self, symbol_level: str = "some", echo: bool = True):
        super().__init__(symbol_level)
        self.spoken: list[str] = []
        self.languages: list = []
        self.echo = echo

    def speak(self, text: str, interrupt: bool = True, done: Optional[Callable[[], None]] = None,
              started: Optional[Callable[[], None]] = None, raw: bool = False, pitch: Optional[float] = None,
              language: Optional[str] = None) -> None:
        if not text or not self.enabled:
            return
        spoken = text if raw else self.prepare(text)
        if started:
            started()
        self.heard()
        self.spoken.append(spoken)
        self.languages.append(language)
        if self.echo:
            print(f"speak: {spoken}", flush=True)
        if done:
            done()

    def cancel(self) -> None:
        pass
