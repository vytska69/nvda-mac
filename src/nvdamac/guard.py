"""If NVDA for Mac dies (a crash in a synthesiser's C library, a kill -9), what it changed must not
stay changed: Caps Lock must be Caps Lock again and VoiceOver must come back if it was on. A tiny
shell process watches NVDA's process id and puts both back when it is gone; Python's own exit
handlers do not run after a crash."""
from __future__ import annotations

import json
import os
import shlex
import subprocess
from typing import Optional

_state = {"caps": None, "voiceover": False, "keyboard": False, "keyboard_mode": None}
_proc: Optional[subprocess.Popen] = None


def _restart() -> None:
    global _proc
    if _proc is not None and _proc.poll() is None:
        _proc.terminate()
    steps = []
    if _state["caps"] is not None:
        mapping = json.dumps({"UserKeyMapping": [{"HIDKeyboardModifierMappingSrc": s, "HIDKeyboardModifierMappingDst": d}
                                                 for s, d in _state["caps"]]})
        steps.append(f"hidutil property --set {shlex.quote(mapping)} >/dev/null 2>&1")
    if _state["voiceover"]:
        steps.append("pgrep -x VoiceOver >/dev/null || open /System/Library/CoreServices/VoiceOver.app")
    if _state["keyboard"]:
        mode = _state["keyboard_mode"]
        restore = ("defaults delete -g AppleKeyboardUIMode >/dev/null 2>&1" if mode is None
                   else f"defaults write -g AppleKeyboardUIMode -int {int(mode)}")
        # Not when NVDA is running again (a restart, a new copy): it wants keyboard navigation on.
        steps.append(f"(pgrep -f '[N]VDA for Mac.app/Contents/MacOS|[-]m nvdamac' >/dev/null || {restore})")
    if not steps:
        _proc = None
        return
    script = f"while kill -0 {os.getpid()} 2>/dev/null; do sleep 1; done; " + "; ".join(steps)
    _proc = subprocess.Popen(["/bin/sh", "-c", script], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)


def caps_lock_original(pairs: Optional[list]) -> None:
    """Caps Lock was remapped; these are the user's own mappings to put back (None: nothing to do)."""
    _state["caps"] = pairs
    _restart()


def voiceover_was_on(on: bool) -> None:
    _state["voiceover"] = on
    _restart()


def keyboard_mode(before) -> None:
    """Keyboard navigation was turned on; `before` is the user's own setting (None: never set)."""
    _state["keyboard"], _state["keyboard_mode"] = True, before
    _restart()


def disarm() -> None:
    """A normal exit puts everything back itself."""
    global _proc
    if _proc is not None and _proc.poll() is None:
        _proc.terminate()
    _proc = None
