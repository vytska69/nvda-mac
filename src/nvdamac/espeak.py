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

AUDIO_OUTPUT_PLAYBACK, AUDIO_OUTPUT_SYNCHRONOUS = 0, 2
espeakRATE, espeakPITCH = 1, 3
espeakCHARS_UTF8, espeakSSML = 1, 0x10
POS_CHARACTER = 1
# espeak_EVENT_TYPE (speak_lib.h): LIST_TERMINATED 0, WORD 1, SENTENCE 2, MARK 3, PLAY 4, END 5, MSG_TERMINATED 6
espeakEVENT_MARK, espeakEVENT_MSG_TERMINATED = 3, 6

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
    """eSpeak NG makes the sound and NVDA for Mac plays it. eSpeak's own audio output calls back into
    Python from its audio thread, which crashes on macOS, so eSpeak runs synchronously in a thread of
    NVDA's and its samples go to the same Audio Queue NV Speech Player plays through (sound split
    included)."""

    def __init__(self, voice: Optional[str] = None, rate: Optional[float] = None, symbol_level: str = "some",
                 output: bool = True):
        super().__init__(symbol_level)
        import collections
        import queue
        import threading
        path = find_library()
        if not path:
            raise RuntimeError("eSpeak NG not found: brew install espeak-ng")
        self.lib = ctypes.CDLL(path)
        self.sample_rate = initialize(self.lib, AUDIO_OUTPUT_SYNCHRONOUS, buffer_ms=100)
        if self.sample_rate <= 0:
            raise RuntimeError("eSpeak NG did not start")
        self.lib.espeak_Synth.argtypes = [ctypes.c_char_p, ctypes.c_size_t, ctypes.c_uint, ctypes.c_int, ctypes.c_uint,
                                          ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p]
        self.params: dict[int, int] = {}
        self.marks: dict[str, Callable[[], None]] = {}
        self.samples: "collections.deque[bytes]" = collections.deque()
        self.pending = b""
        self.lock = threading.Lock()
        self.generation = 0                      # bumped by cancel: older synthesis stops
        self.jobs: "queue.Queue" = queue.Queue()
        self._callback = SYNTH_CALLBACK(self._on_audio)
        _keep.append(self._callback)
        del _keep[:-4]
        self.voice_name = "en"
        self.set_voice(voice)
        self.set_rate(rate)
        self.output = None
        if output:
            from .speechplayer import AudioOutput
            self.output = AudioOutput(self._render, lambda: None, self.sample_rate)
        threading.Thread(target=self._work, daemon=True).start()

    def _work(self) -> None:
        while True:
            generation, data = self.jobs.get()
            if generation != self.generation:
                continue
            self._job = generation
            with LOCK:
                # The phonemizer may have changed the voice or the callback since: set ours again.
                self.lib.espeak_SetSynthCallback(self._callback)
                if self.lib.espeak_SetVoiceByName(self._voice_spec()) != 0:
                    self.lib.espeak_SetVoiceByName(self.voice_name.encode())
                for param, value in self.params.items():
                    self.lib.espeak_SetParameter(param, value, 0)
                self.lib.espeak_Synth(data, len(data) + 1, 0, POS_CHARACTER, 0, espeakCHARS_UTF8 | espeakSSML,
                                      None, None)

    def _on_audio(self, wav, count, events):
        """Called on NVDA's own synthesis thread (synchronous mode): keep the samples, note marks."""
        if getattr(self, "_job", None) != self.generation:
            return 1                             # cancelled: stop synthesising this text
        i = 0
        while events and events[i].type != 0:
            event = events[i]
            if event.type == espeakEVENT_MARK and event.id.name:
                callback = self.marks.pop(event.id.name.decode(), None)
                if callback:
                    with self.lock:
                        self.samples.append(callback)    # run when playback reaches this point
            i += 1
        if wav and count > 0:
            with self.lock:
                self.samples.append(ctypes.string_at(wav, count * 2))
            if self.output is not None:
                self.output.start()
        return 0

    def _render(self, samples: int, buf: int) -> int:
        """Audio Queue pulls here: copy queued samples, running mark callbacks as they come up."""
        wanted, out = samples * 2, bytearray()
        with self.lock:
            while len(out) < wanted:
                if self.pending:
                    take = self.pending[: wanted - len(out)]
                    self.pending = self.pending[len(take):]
                    out += take
                    continue
                if not self.samples:
                    break
                item = self.samples.popleft()
                if callable(item):
                    _main(item)
                else:
                    self.pending = item
        if out:
            ctypes.memmove(buf, bytes(out), len(out))
            self.heard()
        return len(out) // 2

    def render_all(self) -> int:
        """For tests: every sample synthesised so far, as a count."""
        with self.lock:
            return sum(len(x) for x in self.samples if isinstance(x, bytes)) // 2 + len(self.pending) // 2

    def set_voice(self, voice: Optional[str]) -> None:
        """A voice from voices() (an eSpeak identifier such as "gmw/en-GB-x-rp"), or a language."""
        if voice and "/" in voice:
            self.voice_name = voice
        else:
            self.voice_name = (voice or "en").replace("_", "-").split("-")[0] if voice else "en"

    def current_voice(self) -> Optional[str]:
        if "/" in self.voice_name:
            return self.voice_name
        for ident, _name, language in self.voices():      # a language: its main voice
            if language.split("-")[0] == self.voice_name:
                return ident
        return None

    def voice_language(self) -> Optional[str]:
        if "/" not in self.voice_name:
            return self.voice_name.replace("-", "_")
        cache = getattr(self, "_voice_languages", None)
        if cache is None:
            cache = self._voice_languages = {ident: lang for ident, _n, lang in self.voices()}
        language = cache.get(self.voice_name)
        return language.replace("-", "_") if language else None

    def set_variant(self, variant: Optional[str]) -> None:
        """NVDA's eSpeak Variant: a sound of the voice (Adam, Alicia, Klatt, ...); None is eSpeak's own."""
        self.variant = variant or None

    def set_rate_boost(self, on: bool) -> None:
        self.rate_boost = bool(on)
        self.set_rate(self.rate)

    def _voice_spec(self) -> bytes:
        variant = getattr(self, "variant", None)
        return (self.voice_name + (f"+{variant}" if variant else "")).encode()

    def _param(self, param: int, value: int) -> None:
        self.params[param] = int(value)

    supported_settings = ("voice", "variant", "rate", "rateBoost", "pitch", "volume", "inflection")

    def set_inflection(self, value: int) -> None:
        self.inflection = value
        self._param(6, value)                                  # espeakRANGE: NVDA's inflection

    def set_pitch(self, value: int) -> None:
        self.pitch = value
        self._param(espeakPITCH, value)

    def set_volume(self, value: int) -> None:
        self.volume = value
        self._param(2, value)                                  # espeakVOLUME

    def set_rate(self, rate: Optional[float]) -> None:
        self.rate = rate
        wpm = int(80 + (rate if rate is not None else 0.5) * 370)     # 0..1 -> 80..450 words a minute
        if getattr(self, "rate_boost", False):
            wpm = min(1100, wpm * 3)                           # NVDA's Rate boost: up to three times
        self._param(espeakRATE, wpm)

    def set_balance(self, side: str) -> None:
        if self.output is not None:
            self.output.gains = {"left": (1.0, 0.0), "right": (0.0, 1.0)}.get(side, (1.0, 1.0))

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
        self.jobs.put((self.generation, f"<speak{lang}>{ssml}</speak>".encode("utf-8")))

    def cancel(self) -> None:
        self.generation += 1
        self.marks.clear()
        with self.lock:
            self.samples.clear()
            self.pending = b""

    @staticmethod
    def voices():
        """eSpeak NG's voices as NVDA lists them: (identifier, name, language)."""
        try:
            return _list_voices()
        except Exception:
            log.debug("eSpeak voices", exc_info=True)
            return []

    @staticmethod
    def variants() -> list:
        """The variants (espeak-ng-data/voices/!v), as NVDA's Variant combo box."""
        try:
            folder = _data_folder()
            if not folder:
                return []
            vdir = os.path.join(folder, "voices", "!v")
            names = []
            for name in sorted(os.listdir(vdir)):
                if os.path.isfile(os.path.join(vdir, name)):
                    names.append(name)
            return names
        except Exception:
            log.debug("eSpeak variants", exc_info=True)
            return []


class _Voice(ctypes.Structure):
    _fields_ = [("name", ctypes.c_char_p), ("languages", ctypes.c_char_p), ("identifier", ctypes.c_char_p),
                ("gender", ctypes.c_ubyte), ("age", ctypes.c_ubyte), ("variant", ctypes.c_ubyte),
                ("xx1", ctypes.c_ubyte), ("score", ctypes.c_int), ("spare", ctypes.c_void_p)]


def _library():
    path = find_library()
    if not path:
        raise RuntimeError("eSpeak NG not found")
    lib = ctypes.CDLL(path)
    initialize(lib)
    return lib


def _list_voices() -> list:
    lib = _library()
    lib.espeak_ListVoices.restype = ctypes.POINTER(ctypes.POINTER(_Voice))
    lib.espeak_ListVoices.argtypes = [ctypes.c_void_p]
    with LOCK:
        array = lib.espeak_ListVoices(None)
        found = []
        i = 0
        while array and array[i]:
            voice = array[i].contents
            # languages: a priority byte, then the language name, then 0 (repeated): the first one.
            raw = ctypes.string_at(voice.languages, 64) if voice.languages else b""
            language = raw[1:].split(b"\0")[0].decode("utf-8", "replace") if raw else ""
            ident = (voice.identifier or b"").decode("utf-8", "replace")
            name = (voice.name or b"").decode("utf-8", "replace")
            if ident and not ident.startswith("mb/"):          # MBROLA voices need MBROLA itself
                found.append((ident, name, language))
            i += 1
    return sorted(found, key=lambda v: v[1].lower())


def _data_folder() -> Optional[str]:
    """Where espeak-ng-data is (inside the app, or eSpeak's own)."""
    from . import bundle
    inside = bundle.path("espeak-ng-data")
    if inside:
        return inside
    lib = _library()
    lib.espeak_Info.restype = ctypes.c_char_p
    lib.espeak_Info.argtypes = [ctypes.POINTER(ctypes.c_char_p)]
    path = ctypes.c_char_p()
    lib.espeak_Info(ctypes.byref(path))
    return path.value.decode() if path.value else None


def _main(func) -> None:
    try:
        from PyObjCTools import AppHelper
        AppHelper.callAfter(func)
    except ImportError:
        func()


def data_path() -> Optional[bytes]:
    """The folder holding espeak-ng-data when it is inside the app; None: eSpeak's own."""
    from . import bundle
    return bundle.root().encode() if bundle.path("espeak-ng-data") else None


import threading as _threading

# eSpeak NG is one library with global state, shared by the eSpeak synthesiser and NV Speech
# Player's phonemizer: it is started once per process, and only one thread uses it at a time
# (initializing it again, or phonemizing while it synthesises, crashes it).
LOCK = _threading.RLock()
_started: dict = {}
_keep: list = []                 # callbacks eSpeak holds a pointer to stay alive


def initialize(lib, output: int = AUDIO_OUTPUT_SYNCHRONOUS, buffer_ms: int = 100) -> int:
    """espeak_Initialize, once per library; returns the sample rate (or <= 0 on failure)."""
    with LOCK:
        key = getattr(lib, "_name", id(lib))
        if _started.get(key, 0) > 0:
            return _started[key]
        lib.espeak_Initialize.restype = ctypes.c_int
        lib.espeak_Initialize.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_char_p, ctypes.c_int]
        _started[key] = lib.espeak_Initialize(AUDIO_OUTPUT_SYNCHRONOUS, 100, data_path(), 0)
        return _started[key]
