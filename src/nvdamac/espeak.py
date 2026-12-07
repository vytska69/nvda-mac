"""eSpeak NG, NVDA's default synthesiser, through its C library (brew install espeak-ng).

Same methods as speech.Speech. eSpeak plays the audio itself; say all marks each line with an SSML
<mark/> so the browse cursor follows the speech.
"""
from __future__ import annotations

import ctypes
import ctypes.util
import logging
import os
from typing import Callable, Optional
from xml.sax.saxutils import escape

from .speech import BaseSpeech

log = logging.getLogger(__name__)

AUDIO_OUTPUT_PLAYBACK = 0
espeakRATE, espeakPITCH = 1, 3
espeakCHARS_UTF8, espeakSSML = 1, 0x10
POS_CHARACTER = 1
espeakEVENT_MARK, espeakEVENT_MSG_TERMINATED = 2, 5

LIBRARY_PATHS = ("/opt/homebrew/lib/libespeak-ng.dylib", "/usr/local/lib/libespeak-ng.dylib",
                 "/opt/local/lib/libespeak-ng.dylib")


class _EventID(ctypes.Union):
    _fields_ = [("number", ctypes.c_int), ("name", ctypes.c_char_p), ("string", ctypes.c_char * 8)]


class _Event(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int), ("unique_identifier", ctypes.c_uint), ("text_position", ctypes.c_int),
                ("length", ctypes.c_int), ("audio_position", ctypes.c_int), ("sample", ctypes.c_int),
                ("user_data", ctypes.c_void_p), ("id", _EventID)]


SYNTH_CALLBACK = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.POINTER(ctypes.c_short), ctypes.c_int, ctypes.POINTER(_Event))


def find_library() -> Optional[str]:
    from . import bundle
    inside = bundle.path("libespeak-ng.dylib") or bundle.path("libespeak-ng.1.dylib")
    if inside:
        return inside
    for path in LIBRARY_PATHS:
        if os.path.exists(path):
            return path
    return ctypes.util.find_library("espeak-ng")


class EspeakSpeech(BaseSpeech):
    def __init__(self, voice: Optional[str] = None, rate: Optional[float] = None, symbol_level: str = "some"):
        super().__init__(symbol_level)
        path = find_library()
        if not path:
            raise RuntimeError("eSpeak NG not found: brew install espeak-ng")
        self.lib = ctypes.CDLL(path)
        if initialize(self.lib, AUDIO_OUTPUT_PLAYBACK) <= 0:
            raise RuntimeError("eSpeak NG did not start")
        self.marks: dict[str, Callable[[], None]] = {}
        self._callback = SYNTH_CALLBACK(self._on_events)
        self.lib.espeak_SetSynthCallback(self._callback)
        self.set_voice(voice)
        self.set_rate(rate)

    def _on_events(self, wav, samples, events):
        self.heard()
        i = 0
        while events and events[i].type != 0:
            event = events[i]
            if event.type == espeakEVENT_MARK and event.id.name:
                callback = self.marks.pop(event.id.name.decode(), None)
                if callback:
                    from PyObjCTools import AppHelper
                    AppHelper.callAfter(callback)          # eSpeak calls from its own thread
            i += 1
        return 0

    def set_voice(self, voice: Optional[str]) -> None:
        name = (voice or "en").replace("_", "-").split("-")[0] if voice else "en"
        self.lib.espeak_SetVoiceByName(name.encode())

    supported_settings = ("voice", "rate", "pitch", "volume")

    def set_pitch(self, value: int) -> None:
        self.pitch = value
        self.lib.espeak_SetParameter(espeakPITCH, int(value), 0)

    def set_volume(self, value: int) -> None:
        self.volume = value
        self.lib.espeak_SetParameter(2, int(value), 0)         # espeakVOLUME

    def set_rate(self, rate: Optional[float]) -> None:
        self.rate = rate
        wpm = int(80 + (rate if rate is not None else 0.5) * 370)     # 0..1 -> 80..450 words a minute
        self.lib.espeak_SetParameter(espeakRATE, wpm, 0)

    def speak(self, text, interrupt=True, done=None, started=None, raw=False, pitch=None, language=None):
        if not text or not self.enabled:
            return
        spoken = text if raw else self.prepare(text)
        if not spoken.strip():
            return
        if interrupt:
            self.cancel()
        ssml = escape(spoken)
        if started:
            mark = f"m{id(started)}"
            self.marks[mark] = started
            ssml = f'<mark name="{mark}"/>' + ssml
        if pitch:
            ssml = f'<prosody pitch="+{int((pitch - 1) * 100)}%">{ssml}</prosody>'
        lang = f' xml:lang="{escape(language.replace("_", "-"))}"' if language else ""
        data = f"<speak{lang}>{ssml}</speak>".encode("utf-8")
        self.lib.espeak_Synth(data, len(data) + 1, 0, POS_CHARACTER, 0, espeakCHARS_UTF8 | espeakSSML, None, None)

    def cancel(self) -> None:
        self.marks.clear()
        self.lib.espeak_Cancel()

    @staticmethod
    def voices():
        return []


def data_path() -> Optional[bytes]:
    """The folder holding espeak-ng-data when it is inside the app; None: eSpeak's own."""
    from . import bundle
    return bundle.root().encode() if bundle.path("espeak-ng-data") else None


def initialize(lib, output: int) -> int:
    lib.espeak_Initialize.restype = ctypes.c_int
    lib.espeak_Initialize.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_char_p, ctypes.c_int]
    return lib.espeak_Initialize(output, 0, data_path(), 0)
