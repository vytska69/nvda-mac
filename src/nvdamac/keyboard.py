"""Key presses as NVDA gestures, NVDA's keyboardHandler.

The NVDA key: Mac keyboards have no Insert, and Caps Lock cannot be held without toggling, so the
default is Control+Option (VoiceOver's VO keys; VoiceOver itself must be off). `gesture_name` is
plain Python so it can be tested off a Mac; `KeyboardTap` installs the CGEventTap.
"""
from __future__ import annotations

import logging
from typing import Callable, Optional

log = logging.getLogger(__name__)

# CGEventFlags
SHIFT, CONTROL, OPTION, COMMAND = 0x20000, 0x40000, 0x80000, 0x100000

# macOS virtual key codes (kVK_*) -> NVDA key names.
KEY_NAMES = {
    0: "a", 1: "s", 2: "d", 3: "f", 4: "h", 5: "g", 6: "z", 7: "x", 8: "c", 9: "v", 11: "b",
    12: "q", 13: "w", 14: "e", 15: "r", 16: "y", 17: "t", 18: "1", 19: "2", 20: "3", 21: "4",
    22: "6", 23: "5", 25: "9", 26: "7", 28: "8", 29: "0", 31: "o", 32: "u", 34: "i", 35: "p",
    37: "l", 38: "j", 40: "k", 45: "n", 46: "m",
    24: "equals", 27: "minus", 30: "rightBracket", 33: "leftBracket", 39: "quote", 41: "semicolon",
    42: "backslash", 43: "comma", 44: "slash", 47: "period", 50: "grave",
    36: "enter", 48: "tab", 49: "space", 51: "backspace", 53: "escape", 117: "delete",
    115: "home", 119: "end", 116: "pageUp", 121: "pageDown",
    123: "leftArrow", 124: "rightArrow", 125: "downArrow", 126: "upArrow",
    122: "f1", 120: "f2", 99: "f3", 118: "f4", 96: "f5", 97: "f6", 98: "f7", 100: "f8",
    101: "f9", 109: "f10", 103: "f11", 111: "f12",
}
CONTROL_KEYS = (59, 62)   # left and right Control: on its own it silences speech, as in NVDA

NVDA_MODIFIER = CONTROL | OPTION
SYNTHETIC = 0x4E564441          # kCGEventSourceUserData of keys NVDA for Mac sends itself ("NVDA")
KEY_CODES = {name: code for code, name in KEY_NAMES.items()}


def parse_gesture(name: str, nvda_modifier: int = NVDA_MODIFIER) -> Optional[tuple[int, int]]:
    """(key code, flags) for "control+shift+a", "kb:NVDA+tab", "enter"; None if the key is unknown."""
    from .addons import gesture_name as normalise
    *mods, key = normalise(name).split("+")
    code = KEY_CODES.get(key)
    if code is None:
        return None
    flags = 0
    for mod in mods:
        flags |= {"nvda": nvda_modifier, "control": CONTROL, "option": OPTION, "command": COMMAND,
                  "shift": SHIFT}.get(mod, 0)
    return code, flags


def post_key(name: str, nvda_modifier: int = NVDA_MODIFIER) -> bool:
    """Sends a key press to the focused app (keyboardHandler.KeyboardInputGesture.send)."""
    parsed = parse_gesture(name, nvda_modifier)
    if parsed is None:
        return False
    import Quartz as Q
    code, flags = parsed
    for down in (True, False):
        event = Q.CGEventCreateKeyboardEvent(None, code, down)
        Q.CGEventSetFlags(event, flags)
        Q.CGEventSetIntegerValueField(event, Q.kCGEventSourceUserData, SYNTHETIC)
        Q.CGEventPost(Q.kCGHIDEventTap, event)
    return True


def post_text(text: str) -> None:
    """Types text into the focused app (braille input)."""
    import Quartz as Q
    for chunk in (text[i:i + 16] for i in range(0, len(text), 16)):
        for down in (True, False):
            event = Q.CGEventCreateKeyboardEvent(None, 0, down)
            Q.CGEventKeyboardSetUnicodeString(event, len(chunk.encode("utf-16-le")) // 2, chunk)
            Q.CGEventSetIntegerValueField(event, Q.kCGEventSourceUserData, SYNTHETIC)
            Q.CGEventPost(Q.kCGHIDEventTap, event)


def gesture_name(keycode: int, flags: int, nvda_modifier: int = NVDA_MODIFIER) -> Optional[str]:
    """"nvda+shift+upArrow" for Control+Option+Shift+Up; None for keys without an NVDA name."""
    key = KEY_NAMES.get(keycode)
    if key is None:
        return None
    parts = []
    if nvda_modifier and flags & nvda_modifier == nvda_modifier:
        parts.append("nvda")
        flags &= ~nvda_modifier
    for mask, name in ((CONTROL, "control"), (OPTION, "option"), (COMMAND, "command"), (SHIFT, "shift")):
        if flags & mask:
            parts.append(name)
    parts.append(key)
    return "+".join(parts)


class KeyboardTap:
    """Sees every key press before the focused app; swallows those a command takes.

    on_key(gesture, char) returns True when the screen reader used the key (the app never sees
    it); char is the text the key types ("" for keys that type nothing).
    """

    def __init__(self, on_key: Callable[[str, str], bool], on_control: Callable[[], None],
                 nvda_modifier: int = NVDA_MODIFIER, caps_lock_key: Optional[int] = None,
                 on_caps_double: Optional[Callable[[], None]] = None):
        import Quartz as Q
        import time
        self.time = time
        self.caps_lock_key = caps_lock_key       # the key Caps Lock is remapped to (F18), held as NVDA
        self.on_caps_double = on_caps_double
        self.caps_held = self.caps_used = False
        self.caps_last_tap = 0.0

        self.Q = Q
        self.on_key = on_key
        self.on_control = on_control
        self.nvda_modifier = nvda_modifier
        mask = Q.CGEventMaskBit(Q.kCGEventKeyDown) | Q.CGEventMaskBit(Q.kCGEventFlagsChanged) | \
            Q.CGEventMaskBit(Q.kCGEventKeyUp)
        self.tap = Q.CGEventTapCreate(Q.kCGSessionEventTap, Q.kCGHeadInsertEventTap,
                                      Q.kCGEventTapOptionDefault, mask, self._callback, None)
        if self.tap is None:
            raise PermissionError("cannot watch the keyboard: allow this app (or Terminal) in "
                                  "System Settings > Privacy & Security > Accessibility and Input Monitoring")
        source = Q.CFMachPortCreateRunLoopSource(None, self.tap, 0)
        Q.CFRunLoopAddSource(Q.CFRunLoopGetCurrent(), source, Q.kCFRunLoopCommonModes)
        Q.CGEventTapEnable(self.tap, True)

    def _callback(self, proxy, event_type, event, refcon):
        Q = self.Q
        if event_type in (Q.kCGEventTapDisabledByTimeout, Q.kCGEventTapDisabledByUserInput):
            Q.CGEventTapEnable(self.tap, True)          # macOS turns slow taps off; turn it back on
            log.warning("keyboard tap was turned off by macOS (%s): NVDA was busy; on again", event_type)
            return event
        if Q.CGEventGetIntegerValueField(event, Q.kCGEventSourceUserData) == SYNTHETIC:
            return event                                 # a key NVDA for Mac sent itself
        keycode = Q.CGEventGetIntegerValueField(event, Q.kCGKeyboardEventKeycode)
        flags = Q.CGEventGetFlags(event)
        if self.caps_lock_key is not None and keycode == self.caps_lock_key:
            if event_type == Q.kCGEventKeyDown and not self.caps_held:
                self.caps_held, self.caps_used = True, False
                self.on_control()                      # like NVDA: the NVDA key on its own stops speech
            elif event_type == Q.kCGEventKeyUp:
                self.caps_held = False
                now = self.time.monotonic()
                if not self.caps_used:
                    if now - self.caps_last_tap < 0.4 and self.on_caps_double:
                        self.on_caps_double()
                        now = 0.0
                    self.caps_last_tap = now
            return None                                # the NVDA key never reaches the app
        if event_type == Q.kCGEventKeyUp:
            return event
        caps = self.caps_held
        if caps:
            self.caps_used = True
        if event_type == Q.kCGEventFlagsChanged:
            if keycode in CONTROL_KEYS and flags & CONTROL:
                self.on_control()
            return event
        if caps:
            # Caps Lock held is the NVDA key and the other modifiers stay what they are, so
            # NVDA+Control+S (the synthesizer dialog) is not NVDA+S.
            plain = gesture_name(keycode, flags, 0)
            gesture = f"nvda+{plain}" if plain else ""
        else:
            gesture = gesture_name(keycode, flags, self.nvda_modifier) or ""
        char = ""
        try:
            _length, chars = Q.CGEventKeyboardGetUnicodeString(event, 4, None, None)
            char = chars or ""
        except Exception:
            pass
        try:
            if self.on_key(gesture, char):
                return None                              # handled: the app never sees it
        except Exception:
            log.exception("key %s failed", gesture)
        return event
