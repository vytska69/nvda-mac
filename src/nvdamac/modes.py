"""Modal screens driven by speech: the elements list (NVDA+F7), find (NVDA+Command+F) and the NVDA
menu with settings (NVDA+N).

NVDA shows dialogs for these; here they are spoken lists that take the keyboard until closed, so they
work with no GUI and are tested like the rest. Each `handle(gesture, char)` returns True when it used
the key and sets `closed` when done.
"""
from __future__ import annotations

from typing import Any, Callable, Optional

from .browsemode import ELEMENT_TYPES, Buffer
from .i18n import _


def _label(message: str) -> str:
    """NVDA's dialog labels carry & accelerators and trailing colons; spoken without them."""
    return _(message).replace("&", "").rstrip(":").strip()


class Modal:
    closed = False

    def __init__(self, say: Callable[[str], None]):
        self.say = say

    def handle(self, gesture: str, char: str) -> bool:
        raise NotImplementedError


class ElementsList(Modal):
    """Up/Down through the elements of a type, Tab/Shift+Tab to change type, a letter jumps,
    Enter moves the browse cursor there, Shift+Enter activates, Escape closes."""

    def __init__(self, say, buffer: Buffer, activate: Callable[[Any], None], announce: Callable[[str], None]):
        super().__init__(say)
        self.buffer, self.activate, self.announce = buffer, activate, announce
        self.type_index, self.pos = 0, 0
        self.items = self.buffer.elements(ELEMENT_TYPES[0][0])
        if not self.items:
            for i, (kind, _l) in enumerate(ELEMENT_TYPES):
                if self.buffer.elements(kind):
                    self.type_index, self.items = i, self.buffer.elements(kind)
                    break
        say(f"{_('Elements List')} {_(ELEMENT_TYPES[self.type_index][1])} {self._item_text()}")

    def _item_text(self) -> str:
        if not self.items:
            return _("blank")
        text = self.items[self.pos][0]
        return f"{text} {_('{number} of {total}').format(number=self.pos + 1, total=len(self.items))}"

    def handle(self, gesture: str, char: str) -> bool:
        if gesture in ("downArrow", "upArrow") and self.items:
            self.pos = max(0, min(len(self.items) - 1, self.pos + (1 if gesture == "downArrow" else -1)))
            self.say(self._item_text())
        elif gesture in ("tab", "shift+tab"):
            step = -1 if gesture == "shift+tab" else 1
            self.type_index = (self.type_index + step) % len(ELEMENT_TYPES)
            self.items, self.pos = self.buffer.elements(ELEMENT_TYPES[self.type_index][0]), 0
            self.say(f"{_(ELEMENT_TYPES[self.type_index][1])} {self._item_text()}")
        elif gesture in ("enter", "shift+enter") and self.items:
            _text, i, seg = self.items[self.pos]
            self.closed = True
            self.announce(self.buffer.go_to(i, seg))
            if gesture == "shift+enter":
                self.activate(seg.element)
        elif gesture == "escape":
            self.closed = True
            self.say(_("Browse mode"))
        elif len(char) == 1 and char.isprintable() and self.items:
            for k in list(range(self.pos + 1, len(self.items))) + list(range(0, self.pos + 1)):
                if self.items[k][0].lower().lstrip("0123456789 ").startswith(char.lower()):
                    self.pos = k
                    self.say(self._item_text())
                    break
        return True


class Find(Modal):
    """Type the text, Enter searches from the browse cursor, Escape cancels."""

    def __init__(self, say, buffer: Buffer, announce: Callable[[str], None], speak_char: Callable[[str], None],
                 last: str = ""):
        super().__init__(say)
        self.buffer, self.announce, self.speak_char = buffer, announce, speak_char
        self.text = last
        say(f"{_label('Find')} {_label('Type the text you wish to find')} {last}")

    def handle(self, gesture: str, char: str) -> bool:
        if gesture == "enter":
            self.closed = True
            result = self.buffer.find(self.text)
            self.announce(result if result is not None else _('text "%s" not found') % self.text)
        elif gesture == "escape":
            self.closed = True
            self.say(_("Browse mode"))
        elif gesture in ("backspace", "delete"):
            if self.text:
                self.speak_char(self.text[-1])
                self.text = self.text[:-1]
        elif len(char) == 1 and char.isprintable():
            self.text += char
            self.speak_char(char)
        return True


class Setting:
    def __init__(self, label: str, values: list, current: Any, apply: Callable[[Any], None],
                 names: Optional[Callable[[Any], str]] = None):
        self.label, self.values, self.apply = label, values, apply
        self.names = names or (lambda v: str(v))
        self.index = values.index(current) if current in values else 0

    def spoken(self) -> str:
        return f"{self.label} {self.names(self.values[self.index])}"

    def change(self, step: int) -> str:
        self.index = (self.index + step) % len(self.values)
        self.apply(self.values[self.index])
        return self.names(self.values[self.index])


class Action:
    def __init__(self, label: str, run: Callable[[], None]):
        self.label, self.run = label, run

    def spoken(self) -> str:
        return self.label


class Menu(Modal):
    """NVDA's menu and settings as one spoken list: Up/Down between items, Left/Right change a
    setting (applied at once), Enter runs an action, Escape closes."""

    def __init__(self, say, items: list):
        super().__init__(say)
        self.items, self.pos = items, 0
        say(f"NVDA {self.items[0].spoken()}")

    def handle(self, gesture: str, char: str) -> bool:
        item = self.items[self.pos]
        if gesture in ("downArrow", "upArrow"):
            self.pos = (self.pos + (1 if gesture == "downArrow" else -1)) % len(self.items)
            self.say(self.items[self.pos].spoken())
        elif gesture in ("rightArrow", "leftArrow") and isinstance(item, Setting):
            self.say(item.change(1 if gesture == "rightArrow" else -1))
        elif gesture in ("enter", "space") and isinstance(item, Action):
            self.closed = True
            item.run()
        elif gesture in ("enter", "space") and isinstance(item, Setting):
            self.say(item.change(1))
        elif gesture == "escape":
            self.closed = True
        return True


def _translate_all() -> None:
    _("Elements List"); _("Find"); _("Type the text you wish to find"); _('text "%s" not found')
    _("Browse mode"); _("&Language"); _("&Voice"); _("&Rate"); _("Punctuation/symbol &level:")
    _("Speak typed &characters:"); _("Speak typed &words:"); _("Enable mouse &tracking")
    _("&Synthesizer:"); _("&Save configuration"); _("E&xit"); _("Configuration saved")
    _("Automatic &Say All on page load"); _("&Pitch"); _("Capital pitch change percentage")
    _("User default"); _("on"); _("off")


class InputGestures(Modal):
    """NVDA's Input Gestures dialog, spoken: Up/Down through the commands and their keys, a letter
    jumps, Enter then a key adds that key to the command, Delete removes the command's keys,
    Escape closes (changes are saved to gestures.ini at once)."""

    def __init__(self, say, reader: Any):
        super().__init__(say)
        self.reader = reader
        self.commands = sorted({c for c in reader.gestures.values()} |
                               {name[4:] for name in dir(reader) if name.startswith("cmd_")})
        self.pos = 0
        self.capturing = False
        say(f"{_('Input Gestures')} {self._item()}")

    def _keys(self, command: str) -> list[str]:
        return sorted(g for g, c in self.reader.gestures.items() if c == command)

    def _item(self) -> str:
        command = self.commands[self.pos]
        keys = ", ".join(k.replace("+", " ") for k in self._keys(command))
        return f"{command.replace('_', ' ')}: {keys}"

    def _save(self, command: str) -> None:
        from . import config
        bindings = config.load_gestures()
        bindings[command] = self._keys(command)
        config.save_gestures(bindings)

    def handle(self, gesture: str, char: str) -> bool:
        command = self.commands[self.pos]
        if self.capturing:
            self.capturing = False
            if gesture in ("escape", ""):
                self.say(_("Cancel").replace("&", ""))
                return True
            old = self.reader.gestures.get(gesture)
            self.reader.gestures[gesture] = command
            self._save(command)
            if old and old != command:
                self._save(old)
            self.say(self._item())
            return True
        if gesture == "escape":
            self.closed = True
        elif gesture in ("downArrow", "upArrow"):
            self.pos = max(0, min(len(self.commands) - 1, self.pos + (1 if gesture == "downArrow" else -1)))
            self.say(self._item())
        elif gesture == "enter":
            self.capturing = True
            self.say(_("Enter input gesture:"))
        elif gesture in ("delete", "backspace"):
            for g in self._keys(command):
                del self.reader.gestures[g]
            self._save(command)
            self.say(f"{_label('&Remove')} {self._item()}")
        elif len(char) == 1 and char.isprintable():
            order = list(range(self.pos + 1, len(self.commands))) + list(range(0, self.pos + 1))
            for k in order:
                if self.commands[k].startswith(char.lower()):
                    self.pos = k
                    self.say(self._item())
                    break
        return True


class Chooser(Modal):
    """A spoken list to pick from (status menus, the Dock): Up/Down, Home/End, a letter jumps, Enter
    runs the item's action and closes, Escape closes."""

    def __init__(self, say, title: str, items: list[tuple[str, Callable[[], None]]]):
        super().__init__(say)
        self.items, self.pos = items, 0
        say(f"{title} {self._item()}" if items else title)
        if not items:
            self.closed = True

    def _item(self) -> str:
        return f"{self.items[self.pos][0]} {_('{number} of {total}').format(number=self.pos + 1, total=len(self.items))}"

    def handle(self, gesture: str, char: str) -> bool:
        if gesture == "escape":
            self.closed = True
        elif gesture in ("downArrow", "upArrow", "home", "end"):
            self.pos = {"downArrow": min(self.pos + 1, len(self.items) - 1), "upArrow": max(self.pos - 1, 0),
                        "home": 0, "end": len(self.items) - 1}[gesture]
            self.say(self._item())
        elif gesture in ("enter", "space"):
            self.closed = True
            self.items[self.pos][1]()
        elif len(char) == 1 and char.isprintable():
            order = list(range(self.pos + 1, len(self.items))) + list(range(0, self.pos + 1))
            for k in order:
                if self.items[k][0].lower().startswith(char.lower()):
                    self.pos = k
                    self.say(self._item())
                    break
        return True
