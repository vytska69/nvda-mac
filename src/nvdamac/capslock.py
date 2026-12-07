"""Caps Lock as the NVDA key, as in NVDA ("Use CapsLock as an NVDA modifier key") and VoiceOver.

macOS does not report Caps Lock being held, only toggled, so while NVDA for Mac runs Caps Lock is
remapped to F18 with macOS's own `hidutil` (no administrator rights; the mapping is per login session
and is put back on exit). F18 then comes as ordinary key down / key up events: held, it is the NVDA
key; pressed twice quickly on its own, it toggles caps lock, as in NVDA.
"""
from __future__ import annotations

import ctypes
import ctypes.util
import json
import logging
import re
import subprocess

log = logging.getLogger(__name__)

CAPS_LOCK_USAGE = 0x700000039
F18_USAGE = 0x70000006D
F18_KEYCODE = 79                  # kVK_F18


def parse_mappings(output: str) -> list[tuple[int, int]]:
    """(source, destination) pairs from `hidutil property --get UserKeyMapping`."""
    pairs = []
    for block in re.findall(r"\{([^}]*)\}", output or ""):
        src = re.search(r"HIDKeyboardModifierMappingSrc\s*=\s*(\d+)", block)
        dst = re.search(r"HIDKeyboardModifierMappingDst\s*=\s*(\d+)", block)
        if src and dst:
            pairs.append((int(src.group(1)), int(dst.group(1))))
    return pairs


def mapping_json(pairs: list[tuple[int, int]]) -> str:
    return json.dumps({"UserKeyMapping": [{"HIDKeyboardModifierMappingSrc": s, "HIDKeyboardModifierMappingDst": d}
                                          for s, d in pairs]})


class CapsLockKey:
    def __init__(self):
        out = subprocess.run(["hidutil", "property", "--get", "UserKeyMapping"],
                             capture_output=True, text=True).stdout
        # The user's own mappings stay; a Caps Lock -> F18 left by a crash is not "original".
        self.original = [p for p in parse_mappings(out) if p != (CAPS_LOCK_USAGE, F18_USAGE)]
        others = [p for p in self.original if p[0] != CAPS_LOCK_USAGE]
        if len(others) != len(self.original):
            log.warning("Caps Lock is already remapped by the user; not using it as the NVDA key")
            self.active = False
            return
        self._set(others + [(CAPS_LOCK_USAGE, F18_USAGE)])
        self.active = True

    @staticmethod
    def _set(pairs) -> None:
        subprocess.run(["hidutil", "property", "--set", mapping_json(pairs)], capture_output=True)

    def restore(self) -> None:
        if self.active:
            self._set(self.original)
            self.active = False


def toggle_caps_lock() -> None:
    """Turns caps lock on or off (IOKit's HID system), for a double press of the NVDA key."""
    iokit = ctypes.CDLL("/System/Library/Frameworks/IOKit.framework/IOKit")
    libc = ctypes.CDLL(ctypes.util.find_library("c"))
    iokit.IOServiceMatching.restype = ctypes.c_void_p
    iokit.IOServiceMatching.argtypes = [ctypes.c_char_p]
    iokit.IOServiceGetMatchingService.restype = ctypes.c_uint32
    iokit.IOServiceGetMatchingService.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
    service = iokit.IOServiceGetMatchingService(0, iokit.IOServiceMatching(b"IOHIDSystem"))
    if not service:
        return
    task = ctypes.c_uint32.in_dll(libc, "mach_task_self_")
    connect = ctypes.c_uint32()
    if iokit.IOServiceOpen(service, task, 1, ctypes.byref(connect)) != 0:     # kIOHIDParamConnectType
        return
    state = ctypes.c_bool()
    iokit.IOHIDGetModifierLockState(connect, 1, ctypes.byref(state))          # kIOHIDCapsLockState
    iokit.IOHIDSetModifierLockState(connect, 1, not state.value)
    iokit.IOServiceClose(connect)
