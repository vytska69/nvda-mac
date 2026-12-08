"""NV Speech Player, NV Access's Klatt formant synthesiser (nvaccess/NVSpeechPlayer), as an NVDA for
Mac synthesiser.

As in NVDA's nvSpeechPlayer driver: eSpeak NG turns the text into IPA phonemes, ipa.py turns those
into formant frames with timing and pitch, and the C++ engine renders them to 16 kHz audio, which
plays through an Audio Queue (AudioToolbox). Voices Adam, Benjamin, Caleb and David.
"""
from __future__ import annotations

import ctypes
import ctypes.util
import logging
import re
from typing import Callable, Optional

from ..speech import BaseSpeech
from . import frame as _frame, ipa

log = logging.getLogger(__name__)

SAMPLE_RATE = 16000

VOICES = {
    "Adam": {"cb1_mul": 1.3, "pa6_mul": 1.3, "fricationAmplitude_mul": 0.85},
    "Benjamin": {"cf1_mul": 1.01, "cf2_mul": 1.02, "cf4": 3770, "cf5": 4100, "cf6": 5000, "cfNP_mul": 0.9,
                 "cb1_mul": 1.3, "fricationAmplitude_mul": 0.7, "pa6_mul": 1.3},
    "Caleb": {"aspirationAmplitude": 1, "voiceAmplitude": 0},
    "David": {"voicePitch_mul": 0.75, "endVoicePitch_mul": 0.75, "cf1_mul": 0.75, "cf2_mul": 0.85, "cf3_mul": 0.85},
}

_TEXT_PAUSE = re.compile(r"(?<=[.?!,:;])\s", re.DOTALL | re.UNICODE)
_FIELDS = [name for name, _type in _frame.Frame._fields_]


def apply_voice(frame: _frame.Frame, voice: str) -> None:
    v = VOICES[voice]
    for name in _FIELDS:
        if name in v:
            setattr(frame, name, v[name])
        if f"{name}_mul" in v:
            setattr(frame, name, getattr(frame, name) * v[f"{name}_mul"])


class Phonemizer:
    """eSpeak NG as a text-to-IPA converter (no audio of its own)."""

    AUDIO_OUTPUT_SYNCHRONOUS = 2
    espeakCHARS_UTF8 = 1
    IPA_WITH_TIES = 0x36100 + 0x82          # as NVDA's driver: IPA, U+0361 ties between letters of a phoneme

    def __init__(self, language: str = "en"):
        from ..espeak import LOCK, find_library, initialize
        self.LOCK = LOCK
        path = find_library() or ctypes.util.find_library("espeak-ng") or "libespeak-ng.so.1"
        self.lib = ctypes.CDLL(path)
        if initialize(self.lib) <= 0:
            raise RuntimeError("eSpeak NG did not start")
        self.lib.espeak_TextToPhonemes.restype = ctypes.c_char_p
        self.lib.espeak_TextToPhonemes.argtypes = [ctypes.POINTER(ctypes.c_void_p), ctypes.c_int, ctypes.c_int]
        self.set_language(language)

    def set_language(self, language: str) -> None:
        self.language = (language or "en").replace("_", "-").lower()

    def ipa(self, text: str) -> str:
        with self.LOCK:
            if self.lib.espeak_SetVoiceByName(self.language.encode()) != 0:
                self.lib.espeak_SetVoiceByName(self.language.split("-")[0].encode())
            return self._ipa(text)

    def _ipa(self, text: str) -> str:
        buf = ctypes.create_string_buffer(text.encode("utf-8"))
        ptr = ctypes.c_void_p(ctypes.addressof(buf))
        chunks = []
        while ptr.value:
            out = self.lib.espeak_TextToPhonemes(ctypes.byref(ptr), self.espeakCHARS_UTF8, self.IPA_WITH_TIES)
            if out:
                chunks.append(out)
            elif ptr.value:
                break
        result = b" ".join(chunks).decode("utf-8", "replace")
        for old, new in (("ə͡l", "ʊ͡l"), ("a͡ɪ", "ɑ͡ɪ"), ("e͡ɪ", "e͡i"), ("ə͡ʊ", "o͡u")):
            result = result.replace(old, new)
        return result.strip()


class Engine:
    """Text to queued frames: NVDA's nvSpeechPlayer SynthDriver.speak, without the audio."""

    def __init__(self, phonemizer: Phonemizer):
        self.player = _frame.SpeechPlayer(SAMPLE_RATE)
        self.phonemizer = phonemizer
        self.voice = "Adam"
        self.rate = 1.0              # NVDA: 0.25 * 2 ** (rate / 25), rate 0..100
        self.pitch = 50
        self.inflection = 0.5
        self.volume = 1.0

    def set_rate_percent(self, value: float) -> None:
        self.rate = 0.25 * (2 ** (value / 25.0))

    def queue(self, text: str, index: int = -1, pitch_offset: int = 0) -> None:
        end_pause = 20.0
        user_index: Optional[int] = index if index >= 0 else None
        for chunk in _TEXT_PAUSE.split(text):
            chunk = (chunk or "").strip()
            if not chunk:
                continue
            clause = chunk[-1]
            if clause in ".!?":
                end_pause = 150
            elif clause == ",":
                end_pause = 120
            else:
                end_pause, clause = 100, None
            end_pause /= self.rate
            phonemes = self.phonemizer.ipa(chunk)
            if not phonemes:
                continue
            base_pitch = 25 + (21.25 * ((self.pitch + pitch_offset) / 12.5))
            for args in ipa.generateFramesAndTiming(phonemes, speed=self.rate, basePitch=base_pitch,
                                                    inflection=self.inflection, clauseType=clause):
                frame = args[0]
                if frame:
                    apply_voice(frame, self.voice)
                    frame.preFormantGain *= self.volume
                self.player.queueFrame(*args, userIndex=user_index)
                user_index = None
        self.player.queueFrame(None, end_pause, max(10.0, 10.0 / self.rate), userIndex=user_index)

    def purge(self) -> None:
        self.player.queueFrame(None, 20, 5, purgeQueue=True)

    def render(self, samples: int, buf) -> int:
        return self.player.synthesize_into(samples, buf)

    def last_index(self) -> int:
        return self.player.getLastIndex()


# AudioToolbox, through ctypes -------------------------------------------------------------------
class _ASBD(ctypes.Structure):
    _fields_ = [("mSampleRate", ctypes.c_double), ("mFormatID", ctypes.c_uint32), ("mFormatFlags", ctypes.c_uint32),
                ("mBytesPerPacket", ctypes.c_uint32), ("mFramesPerPacket", ctypes.c_uint32),
                ("mBytesPerFrame", ctypes.c_uint32), ("mChannelsPerFrame", ctypes.c_uint32),
                ("mBitsPerChannel", ctypes.c_uint32), ("mReserved", ctypes.c_uint32)]


class _AQBuffer(ctypes.Structure):
    _fields_ = [("mAudioDataBytesCapacity", ctypes.c_uint32), ("mAudioData", ctypes.c_void_p),
                ("mAudioDataByteSize", ctypes.c_uint32), ("mUserData", ctypes.c_void_p),
                ("mPacketDescriptionCapacity", ctypes.c_uint32), ("mPacketDescriptions", ctypes.c_void_p),
                ("mPacketDescriptionCount", ctypes.c_uint32)]


_AQ_CALLBACK = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(_AQBuffer))


class AudioOutput:
    """Pulls audio from a render function on Core Audio's thread: render(samples, buffer) -> count.
    Small buffers keep the delay between a key and speech short."""

    BUFFERS, SAMPLES = 3, 512           # 32 ms each at 16 kHz

    def __init__(self, render: Callable[[int, int], int], on_idle: Callable[[], None], sample_rate: int = SAMPLE_RATE):
        self.tb = ctypes.CDLL("/System/Library/Frameworks/AudioToolbox.framework/AudioToolbox")
        P, V, U = ctypes.POINTER, ctypes.c_void_p, ctypes.c_uint32
        sigs = {"AudioQueueNewOutput": [P(_ASBD), _AQ_CALLBACK, V, V, V, U, P(V)],
                "AudioQueueAllocateBuffer": [V, U, P(P(_AQBuffer))],
                "AudioQueueEnqueueBuffer": [V, P(_AQBuffer), U, V],
                "AudioQueueStart": [V, V], "AudioQueuePause": [V]}
        for name, args in sigs.items():
            getattr(self.tb, name).argtypes = args
            getattr(self.tb, name).restype = ctypes.c_int32
        self.render, self.on_idle = render, on_idle
        self.running = False
        self.idle_buffers = 0
        # Stereo, so NVDA's sound split can put speech on one side ('lpcm', signed, packed).
        fmt = _ASBD(sample_rate, 0x6C70636D, 0x4 | 0x8, 4, 1, 4, 2, 16, 0)
        self.gains = (1.0, 1.0)
        self.mono = (ctypes.c_short * self.SAMPLES)()
        self.queue = ctypes.c_void_p()
        self._callback = _AQ_CALLBACK(self._fill)
        status = self.tb.AudioQueueNewOutput(ctypes.byref(fmt), self._callback, None, None, None, 0,
                                             ctypes.byref(self.queue))
        if status:
            raise RuntimeError(f"AudioQueueNewOutput: {status}")
        for _ in range(self.BUFFERS):
            ref = ctypes.POINTER(_AQBuffer)()
            self.tb.AudioQueueAllocateBuffer(self.queue, self.SAMPLES * 4, ctypes.byref(ref))
            self._fill(None, self.queue, ref)

    def _fill(self, _user, queue, ref) -> None:
        buf = ref.contents
        count = self.render(self.SAMPLES, ctypes.addressof(self.mono)) if self.running else 0
        out = ctypes.cast(buf.mAudioData, ctypes.POINTER(ctypes.c_short))
        if count <= 0:
            ctypes.memset(buf.mAudioData, 0, self.SAMPLES * 4)
            self.idle_buffers += 1
            if self.running and self.idle_buffers > self.BUFFERS:
                self.running = False
                self.tb.AudioQueuePause(self.queue)
                self.on_idle()
        else:
            left, right = self.gains
            mono = self.mono
            for i in range(self.SAMPLES):
                v = mono[i] if i < count else 0
                out[2 * i] = int(v * left)
                out[2 * i + 1] = int(v * right)
            self.idle_buffers = 0
        buf.mAudioDataByteSize = self.SAMPLES * 4
        self.tb.AudioQueueEnqueueBuffer(queue, ref, 0, None)

    def start(self) -> None:
        self.idle_buffers = 0
        self.running = True
        self.tb.AudioQueueStart(self.queue, None)


class SpeechPlayerSpeech(BaseSpeech):
    """NVDA for Mac's speech interface over NV Speech Player."""

    def __init__(self, voice: Optional[str] = None, rate: Optional[float] = None, symbol_level: str = "some",
                 language: str = "en", output: bool = True):
        super().__init__(symbol_level)
        self.engine = Engine(Phonemizer(language))
        self.callbacks: dict[int, Callable[[], None]] = {}
        self.next_index = 1
        self.reported = -1
        self.set_voice(voice)
        self.set_rate(rate)
        self.output = AudioOutput(self._render, self._idle) if output else None

    def _render(self, samples: int, buf: int) -> int:
        count = self.engine.render(samples, buf)
        if count > 0:
            self.heard()
        index = self.engine.last_index()
        if index > 0 and index != self.reported:
            self.reported = index
            callback = self.callbacks.pop(index, None)
            if callback:
                _main(callback)
        return count

    def _idle(self) -> None:
        pass

    supported_settings = ("voice", "rate", "pitch", "volume", "inflection")

    def current_voice(self):
        return getattr(getattr(self, "engine", None), "voice", None)

    def set_pitch(self, value: int) -> None:
        self.pitch = self.engine.pitch = value

    def set_volume(self, value: int) -> None:
        self.volume = value
        self.engine.volume = value / 75.0                     # as NVDA's nvSpeechPlayer driver

    def set_inflection(self, value: int) -> None:
        self.inflection = value
        self.engine.inflection = value / 100.0

    def set_balance(self, side: str) -> None:
        """NVDA's sound split for NVDA's own speech: on the left, the right, or both sides."""
        if self.output is not None:
            self.output.gains = {"left": (1.0, 0.0), "right": (0.0, 1.0)}.get(side, (1.0, 1.0))

    def set_voice(self, voice: Optional[str]) -> None:
        if voice in VOICES:
            self.engine.voice = voice
        elif voice:
            self.engine.phonemizer.set_language(voice)

    def set_rate(self, rate: Optional[float]) -> None:
        self.rate = rate
        self.engine.set_rate_percent(100 * (rate if rate is not None else 0.5))

    def speak(self, text, interrupt=True, done=None, started=None, raw=False, pitch=None, language=None):
        if not text or not self.enabled:
            return
        spoken = text if raw else self.prepare(text)
        if not spoken.strip():
            return
        if interrupt:
            self.cancel()
        index = -1
        if started:
            index, self.next_index = self.next_index, self.next_index + 1
            self.callbacks[index] = started
        offset = int((pitch - 1) * 50) if pitch else 0
        self.engine.queue(spoken, index, offset)
        if self.output is not None:
            self.output.start()

    def cancel(self) -> None:
        self.callbacks.clear()
        self.engine.purge()

    @staticmethod
    def voices():
        return [(name, name) for name in VOICES]


def _main(func) -> None:
    try:
        from PyObjCTools import AppHelper
        AppHelper.callAfter(func)
    except ImportError:
        func()
