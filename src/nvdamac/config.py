"""Settings, NVDA's config: a JSON file in ~/Library/Application Support/nvda-mac/nvda.json.

Keys follow NVDA's configuration sections where there is one.
"""
from __future__ import annotations

import copy
import json
import logging
import os
import pathlib

log = logging.getLogger(__name__)

DEFAULTS = {
    "general": {"language": "auto"},
    "speech": {
        "synth": "system",          # system (AVSpeechSynthesizer) or espeak (eSpeak NG, NVDA's default)
        "voice": None,              # a voice language ("lt-LT") or identifier; None: the system's
        "rate": None,               # 0.0-1.0; None: the system's
        "symbolLevel": "some",      # none, some, most, all
    },
    "keyboard": {
        "nvdaModifier": "control+option",
        "speakTypedCharacters": True,
        "speakTypedWords": False,
        "speakCommandKeys": False,
    },
    "virtualBuffers": {
        "autoSayAllOnPageLoad": True,
        "autoFocusFocusableElements": True,     # focus mode when focus lands on an edit field
        "passThroughAudioIndication": False,
    },
    "mouse": {"enableMouseTracking": True},
    "braille": {"enabled": True},
    "presentation": {"reportObjectDescriptions": True, "reportObjectPositionInformation": True},
}


def path() -> pathlib.Path:
    base = os.environ.get("NVDAMAC_CONFIG_DIR") or os.path.expanduser("~/Library/Application Support/nvda-mac")
    return pathlib.Path(base) / "nvda.json"


def _merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


def load() -> dict:
    p = path()
    try:
        return _merge(DEFAULTS, json.loads(p.read_text(encoding="utf-8")))
    except FileNotFoundError:
        return copy.deepcopy(DEFAULTS)
    except (OSError, ValueError) as e:
        log.warning("ignoring %s: %s", p, e)
        return copy.deepcopy(DEFAULTS)


def save(conf: dict) -> None:
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(conf, ensure_ascii=False, indent=2), encoding="utf-8")
