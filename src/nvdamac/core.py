"""The screen reader itself: focus and the navigator object, and the commands bound to gestures.

NVDA's eventHandler, api (focus/navigator) and globalCommands, reduced to what the first prototype
needs. Platform glue (observers, the keyboard tap, the run loop) is in `macos.py`; this module only
gets elements and gestures, so tests can drive it with fakes.
"""
from __future__ import annotations

import logging
import time
from typing import Any, Callable, Optional

from .presentation import Labels, name_text, object_speech

log = logging.getLogger(__name__)

# Gesture -> command name. Gestures are "nvda+<modifiers>+<key>", NVDA's own naming; the NVDA key is
# Control+Option by default (see keyboard.py).
DEFAULT_GESTURES = {
    "nvda+tab": "report_focus",
    "nvda+t": "report_title",
    "nvda+s": "toggle_speech",
    "nvda+q": "quit",
    "nvda+f12": "report_time",
    "nvda+shift+o": "report_navigator",
    "nvda+shift+upArrow": "navigator_parent",
    "nvda+shift+downArrow": "navigator_first_child",
    "nvda+shift+leftArrow": "navigator_previous",
    "nvda+shift+rightArrow": "navigator_next",
    "nvda+backspace": "navigator_to_focus",
    "nvda+enter": "activate_navigator",
}


class ScreenReader:
    def __init__(self, speech: Any, labels: Labels, gestures: Optional[dict] = None,
                 on_quit: Optional[Callable[[], None]] = None, system: Any = None):
        self.speech = speech
        self.labels = labels
        self.gestures = dict(DEFAULT_GESTURES if gestures is None else gestures)
        self.on_quit = on_quit
        self.system = system            # the system-wide element (title, focus queries)
        self.focus: Any = None
        self.navigator: Any = None
        self._last_spoken_focus: Optional[str] = None

    # Events ---------------------------------------------------------------------------------
    def focus_changed(self, element: Any) -> None:
        if element is None:
            return
        self.focus = self.navigator = element
        text = object_speech(element, self.labels)
        if text == self._last_spoken_focus and element.role in ("AXWindow", "AXApplication"):
            return              # windows announce themselves twice (window, then its focus)
        self._last_spoken_focus = text
        self.speech.speak(text)

    def value_changed(self, element: Any) -> None:
        """Speak value changes of the focused object only (sliders, edits, progress)."""
        if self.focus is not None and element == self.focus:
            value = element.get("AXValueDescription") or element.get("AXValue")
            if value is not None and element.role not in ("AXTextField", "AXTextArea"):
                self.speech.speak(str(value))

    def app_activated(self, app: Any, name: str) -> None:
        self.speech.speak(name)

    # Gestures -------------------------------------------------------------------------------
    def handle_gesture(self, gesture: str) -> bool:
        """Runs the command bound to the gesture; False if none is (the key goes to the app)."""
        command = self.gestures.get(gesture)
        if command is None:
            return False
        log.info("gesture %s -> %s", gesture, command)
        getattr(self, "cmd_" + command)()
        return True

    def cmd_report_focus(self) -> None:
        focus = self.system.focused() if self.system is not None else self.focus
        if focus is not None:
            self.focus = focus
        self.speech.speak(object_speech(self.focus, self.labels) if self.focus else self.labels("no focus"))

    def cmd_report_title(self) -> None:
        window = None
        if self.focus is not None:
            window = self.focus.get("AXWindow") or self.focus.get("AXTopLevelUIElement")
        self.speech.speak(name_text(window) if window is not None else self.labels("no focus"))

    def cmd_toggle_speech(self) -> None:
        on = self.speech.toggle()
        if on:
            self.speech.speak(self.labels("speech on"))

    def cmd_quit(self) -> None:
        self.speech.speak(self.labels("NVDA for Mac exiting"))
        if self.on_quit:
            self.on_quit()

    def cmd_report_time(self) -> None:
        self.speech.speak(time.strftime("%H:%M"))

    def cmd_report_navigator(self) -> None:
        self._speak_navigator()

    def cmd_navigator_parent(self) -> None:
        self._move(self.navigator.get("AXParent") if self.navigator else None, "no parent")

    def cmd_navigator_first_child(self) -> None:
        children = (self.navigator.get("AXChildren") or []) if self.navigator else []
        self._move(children[0] if children else None, "no children")

    def cmd_navigator_next(self) -> None:
        self._move(self._sibling(+1), "no next")

    def cmd_navigator_previous(self) -> None:
        self._move(self._sibling(-1), "no previous")

    def cmd_navigator_to_focus(self) -> None:
        self.navigator = self.focus
        self._speak_navigator()

    def cmd_activate_navigator(self) -> None:
        if self.navigator is not None:
            self.navigator.perform("AXPress")

    # Helpers --------------------------------------------------------------------------------
    def _speak_navigator(self) -> None:
        self.speech.speak(object_speech(self.navigator, self.labels) if self.navigator else self.labels("no focus"))

    def _move(self, target: Any, missing: str) -> None:
        if target is None:
            self.speech.speak(self.labels(missing))
            return
        self.navigator = target
        self._speak_navigator()

    def _sibling(self, step: int) -> Any:
        if self.navigator is None:
            return None
        parent = self.navigator.get("AXParent")
        siblings = (parent.get("AXChildren") or []) if parent is not None else []
        for i, sibling in enumerate(siblings):
            if sibling == self.navigator:
                j = i + step
                return siblings[j] if 0 <= j < len(siblings) else None
        return None
