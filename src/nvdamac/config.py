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
    "schemaVersion": 2,
    "general": {"language": "auto"},
    "profileTriggers": {},          # app name (lower case) -> profile name
    "speech": {
        "synth": "system",          # system (AVSpeechSynthesizer), espeak (eSpeak NG, NVDA's default) or nvSpeechPlayer
        "voice": None,              # a voice language ("lt-LT") or identifier; None: the system's
        "rate": None,               # 0.0-1.0; None: the system's
        "symbolLevel": "some",      # none, some, most, all
    },
    "keyboard": {
        "nvdaModifier": "control+option",
        "useCapsLockAsNVDAModifierKey": True,     # as VoiceOver: Caps Lock held is the NVDA key
        "speakTypedCharacters": True,
        "speakTypedWords": False,
        "speakCommandKeys": False,
    },
    "virtualBuffers": {
        "autoSayAllOnPageLoad": True,
        "autoFocusFocusableElements": True,     # focus mode when focus lands on an edit field
        "passThroughAudioIndication": True,     # NVDA's default: a sound, not "focus mode"
        "maxLineLength": 100,                   # characters per browse mode line, as NVDA
        "linesPerPage": 25,
    },
    "mouse": {"enableMouseTracking": True},
    "braille": {"enabled": True, "translationTable": "auto", "inputTable": "auto"},   # a liblouis table, as NVDA
    "presentation": {"reportObjectDescriptions": True, "reportObjectPositionInformation": True,
                     "reportDynamicContentChanges": True, "reportKeyboardShortcuts": True,
                     "reportTooltips": False, "reportNotifications": True, "reportBackgroundProgressBars": False,
                     "progressBarOutput": "beep"},
    "documentFormatting": {               # NVDA's defaults
        "reportFontName": False, "reportFontSize": False, "reportFontAttributes": False,
        "reportColor": False, "reportSpellingErrors": True, "reportHeadings": True, "reportLinks": True,
        "reportLists": True, "reportTables": True, "reportLandmarks": True, "reportGraphics": True,
    },
    "remote": {"host": "nvdaremote.com", "port": 6837, "key": "", "mode": "master"},
    "reviewCursor": {"followFocus": True, "followCaret": True},
    "ocr": {"labelUnlabeledControls": False,      # read an unlabeled button's picture text (off, as NVDA)
            "autoRecognizeInaccessible": False},  # read windows that expose nothing with OCR (off)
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


def _migrate(saved: dict) -> dict:
    """Settings saved by older versions: OCR on its own (unlabeled buttons, windows that show nothing)
    is off now, as in NVDA, where recognition runs only when asked for (NVDA+R)."""
    if saved.get("schemaVersion", 0) < 2:
        ocr = saved.setdefault("ocr", {})
        ocr["labelUnlabeledControls"] = False
        ocr["autoRecognizeInaccessible"] = False
        saved["schemaVersion"] = 2
    return saved


def load() -> dict:
    p = path()
    try:
        return _merge(DEFAULTS, _migrate(json.loads(p.read_text(encoding="utf-8"))))
    except FileNotFoundError:
        return copy.deepcopy(DEFAULTS)
    except (OSError, ValueError) as e:
        log.warning("ignoring %s: %s", p, e)
        return copy.deepcopy(DEFAULTS)


def save(conf: dict) -> None:
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(conf, ensure_ascii=False, indent=2), encoding="utf-8")


# Configuration profiles (NVDA's config profiles): partial settings in profiles/<name>.json laid over
# the normal configuration while the profile is active; "triggers" activate one for an app.
def profiles_dir() -> pathlib.Path:
    return path().parent / "profiles"


def profile_names() -> list[str]:
    d = profiles_dir()
    return sorted(p.stem for p in d.glob("*.json")) if d.is_dir() else []


def load_profile(name: str) -> dict:
    try:
        return json.loads((profiles_dir() / f"{name}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_profile(name: str, overrides: dict) -> None:
    profiles_dir().mkdir(parents=True, exist_ok=True)
    (profiles_dir() / f"{name}.json").write_text(json.dumps(overrides, ensure_ascii=False, indent=2), encoding="utf-8")


def apply_profile(base: dict, name: str) -> dict:
    return _merge(base, load_profile(name))


def diff(base: dict, current: dict) -> dict:
    """The settings of current that differ from base (what a profile stores)."""
    out = {}
    for key, value in current.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            sub = diff(base[key], value)
            if sub:
                out[key] = sub
        elif base.get(key) != value:
            out[key] = value
    return out


def gestures_path() -> pathlib.Path:
    return path().parent / "gestures.ini"


def load_gestures() -> dict[str, list[str]]:
    """The user's key bindings: gestures.ini, [commands] command = gesture, gesture (or "none")."""
    import configparser
    parser = configparser.ConfigParser()
    parser.optionxform = str
    try:
        parser.read(gestures_path(), encoding="utf-8")
    except configparser.Error as e:
        log.warning("ignoring %s: %s", gestures_path(), e)
        return {}
    if not parser.has_section("commands"):
        return {}
    return {cmd: [g.strip() for g in value.split(",") if g.strip() and g.strip() != "none"]
            for cmd, value in parser.items("commands")}      # an empty list: the command has no keys


def save_gestures(bindings: dict[str, list[str]]) -> None:
    """Writes gestures.ini: [commands] command = kb:NVDA+shift+t, kb:... ("none" for no keys)."""
    import configparser
    parser = configparser.ConfigParser()
    parser.optionxform = str
    def spelled(g: str) -> str:
        g = g[3:] if g.startswith("kb:") else g             # names read back from the file keep theirs
        return "kb:" + (g.replace("nvda+", "NVDA+", 1) if g.startswith("nvda+") else g)
    parser["commands"] = {cmd: ", ".join(spelled(g) for g in gestures) or "none"
                          for cmd, gestures in sorted(bindings.items())}
    target = gestures_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8") as f:
        parser.write(f)
