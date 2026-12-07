"""Modal screens driven by speech: the elements list (NVDA+F7), find (NVDA+Command+F) and the NVDA
menu with settings (NVDA+N).

NVDA shows dialogs for these; here they are spoken lists that take the keyboard until closed, so they
work with no GUI and are tested like the rest. Each `handle(gesture, char)` returns True when it used
the key and sets `closed` when done.
"""
from __future__ import annotations

from typing import Any, Callable, Optional

from .browsemode import ELEMENT_TYPES, Buffer
from .i18n import _, pgettext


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

    def __init__(self, say, items: list, title: str = "NVDA"):
        super().__init__(say)
        self.items, self.pos, self.title = items, 0, title
        if not items:
            self.closed = True
            say(title)
            return
        say(f"{title} {self.items[0].spoken()}")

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


class _Prompt:
    """Typed text inside a spoken dialog: characters are echoed, Backspace erases, Enter finishes."""

    def __init__(self, label: str, done: Callable[[str], None], text: str = ""):
        self.label, self.done, self.text = label, done, text


class DictionaryEditor(Modal):
    """NVDA's speech dictionary dialog, spoken: Up/Down through the entries, Enter on "Add" (or on
    an entry, to change it) asks for the pattern and the replacement, Delete removes, Escape closes.
    Saved at once to speechDicts/default.dic."""

    def __init__(self, say, speak_char: Callable[[str], None], name: str = "default",
                 title: str = "&Default dictionary..."):
        super().__init__(say)
        from . import speechdict
        self.speechdict, self.speak_char, self.name = speechdict, speak_char, name
        self.entries = list(speechdict.TEMPORARY if name == "temporary" else speechdict.entries(name))
        self.pos, self.prompt = 0, None
        say(f"{_label(title).rstrip('.')} {self._item()}")

    def _item(self) -> str:
        if self.pos >= len(self.entries):
            return _label("&Add")
        e = self.entries[self.pos]
        return f"{e.pattern} {e.replacement}"

    def _save(self) -> None:
        if self.name == "temporary":
            self.speechdict.TEMPORARY[:] = self.entries
        else:
            self.speechdict.save(self.entries, self.name)

    def handle(self, gesture: str, char: str) -> bool:
        if self.prompt is not None:
            return _type_into(self, gesture, char)
        if gesture == "escape":
            self.closed = True
        elif gesture in ("downArrow", "upArrow"):
            self.pos = max(0, min(len(self.entries), self.pos + (1 if gesture == "downArrow" else -1)))
            self.say(self._item())
        elif gesture in ("delete", "backspace") and self.pos < len(self.entries):
            removed = self.entries.pop(self.pos)
            self._save()
            self.say(f"{_label('&Remove')} {removed.pattern}")
        elif gesture == "enter":
            editing = self.entries[self.pos] if self.pos < len(self.entries) else None

            def got_replacement(pattern):
                def finish(replacement):
                    entry = self.speechdict.Entry(pattern, replacement)
                    if editing is not None:
                        self.entries[self.pos] = entry
                    else:
                        self.entries.append(entry)
                    self._save()
                    self.say(self._item())
                return finish
            self.prompt = _Prompt(_label("&Pattern"), lambda pattern: _ask(
                self, _label("&Replacement"), got_replacement(pattern), editing.replacement if editing else ""),
                editing.pattern if editing else "")
            self.say(f"{self.prompt.label} {self.prompt.text}")
        return True


class SymbolEditor(Modal):
    """NVDA's Symbol Pronunciation dialog, spoken: Up/Down through the symbols, a typed symbol
    jumps to it, Enter changes its replacement, Left/Right its level, Escape closes. Saved at once to
    symbols-<language>.dic."""

    LEVELS = ("none", "some", "most", "all", "char")

    def __init__(self, say, speak_char: Callable[[str], None], lang: str):
        super().__init__(say)
        from . import symbols
        self.symbols, self.lang, self.speak_char = symbols, lang, speak_char
        processor = symbols.processor(lang)
        self.items = sorted((ident, sym) for ident, sym in processor.symbols.items()
                            if sym.replacement is not None and len(ident) <= 3)
        self.pos, self.prompt = 0, None
        say(f"{_('Symbol Pronunciation (%s)') % lang} {self._item()}")

    def _item(self) -> str:
        ident, sym = self.items[self.pos]
        level = sym.level if isinstance(sym.level, str) else self._level_name(sym.level)
        return f"{ident} {sym.replacement} {_label('&Level')} {pgettext('symbolLevel', level)}"

    def _level_name(self, value) -> str:
        from .symbols import LEVELS
        return next((n for n, v in LEVELS.items() if v == value), "some")

    def _save(self, ident, sym) -> None:
        level = sym.level if isinstance(sym.level, str) else self._level_name(sym.level)
        self.symbols.save_user_symbol(self.lang, ident, sym.replacement, level)

    def handle(self, gesture: str, char: str) -> bool:
        if self.prompt is not None:
            return _type_into(self, gesture, char)
        if not self.items or gesture == "escape":
            self.closed = True
        elif gesture in ("downArrow", "upArrow"):
            self.pos = max(0, min(len(self.items) - 1, self.pos + (1 if gesture == "downArrow" else -1)))
            self.say(self._item())
        elif gesture in ("leftArrow", "rightArrow"):
            ident, sym = self.items[self.pos]
            from .symbols import LEVELS
            current = sym.level if isinstance(sym.level, str) else self._level_name(sym.level)
            i = self.LEVELS.index(current) if current in self.LEVELS else 1
            new = self.LEVELS[max(0, min(len(self.LEVELS) - 1, i + (1 if gesture == "rightArrow" else -1)))]
            sym.level = LEVELS.get(new, sym.level) if not isinstance(sym.level, str) else new
            self._save(ident, sym)
            self.say(pgettext("symbolLevel", new))
        elif gesture == "enter":
            ident, sym = self.items[self.pos]

            def done(text):
                sym.replacement = text
                self._save(ident, sym)
                self.say(self._item())
            self.prompt = _Prompt(_label("&Replacement"), done, sym.replacement)
            self.say(f"{self.prompt.label} {self.prompt.text}")
        elif len(char) == 1 and char.isprintable():
            for k, (ident, _sym) in enumerate(self.items):
                if ident == char:
                    self.pos = k
                    self.say(self._item())
                    break
        return True


def _ask(modal, label: str, done: Callable[[str], None], text: str = "") -> None:
    modal.prompt = _Prompt(label, done, text)
    modal.say(f"{label} {text}")


def _type_into(modal, gesture: str, char: str) -> bool:
    prompt = modal.prompt
    if gesture == "escape":
        modal.prompt = None
        modal.say(_label("Cancel"))
    elif gesture == "enter":
        modal.prompt = None
        prompt.done(prompt.text)
    elif gesture in ("backspace", "delete"):
        if prompt.text:
            modal.speak_char(prompt.text[-1])
            prompt.text = prompt.text[:-1]
    elif len(char) == 1 and char.isprintable():
        prompt.text += char
        modal.speak_char(char)
    return True


class PythonConsole(Modal):
    """NVDA's Python console, spoken: type a line, Enter runs it (focus, nav, reader, speech and the
    add-on modules are there), the output is read; Up/Down recall earlier lines, Escape closes.
    Command+L re-reads the last output."""

    def __init__(self, say, speak_char: Callable[[str], None], namespace: dict):
        super().__init__(say)
        import code
        self.speak_char = speak_char
        self.console = code.InteractiveConsole(namespace)
        self.line, self.history, self.back = "", [], 0
        self.last_output = ""
        self.more = False
        say(_("NVDA Python Console"))

    def run(self, line: str) -> str:
        import contextlib
        import io
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            self.more = self.console.push(line)
        return out.getvalue().strip()

    def handle(self, gesture: str, char: str) -> bool:
        if gesture == "escape":
            self.closed = True
        elif gesture == "enter":
            line, self.line = self.line, ""
            if line.strip():
                self.history.append(line)
            self.back = 0
            self.last_output = self.run(line)
            self.say(self.last_output or ("..." if self.more else ">>>"))
        elif gesture in ("upArrow", "downArrow") and self.history:
            self.back = max(1, min(len(self.history), self.back + (1 if gesture == "upArrow" else -1)))
            self.line = self.history[-self.back]
            self.say(self.line)
        elif gesture == "command+l":
            self.say(self.last_output or ">>>")
        elif gesture in ("backspace", "delete"):
            if self.line:
                self.speak_char(self.line[-1])
                self.line = self.line[:-1]
        elif gesture == "tab":
            self.line += "    "
        elif len(char) == 1 and char.isprintable():
            self.line += char
            self.speak_char(char)
        return True


class RemoteConnect(Modal):
    """NVDA's Connect to Another Computer dialog, spoken: Up/Down between host, key and mode, type
    to change the host or key, Left/Right for the mode (control another computer, be controlled,
    or host a relay here), Enter connects, Escape cancels."""

    MODES = ("master", "slave", "local")

    def __init__(self, say, speak_char: Callable[[str], None], settings: dict, connect: Callable[[dict], None]):
        super().__init__(say)
        self.speak_char, self.connect = speak_char, connect
        self.values = {"host": settings.get("host", ""), "key": settings.get("key", ""),
                       "mode": settings.get("mode", "master")}
        self.fields = ("mode", "host", "key")
        self.pos = 0
        say(f"{pgettext('remote', 'Connect to Another Computer')} {self._item()}")

    def _mode_name(self, mode: str) -> str:
        return {"master": pgettext("remote", "Controlling remote computer"),
                "slave": pgettext("remote", "Connected as controlled computer"),
                "local": "localhost"}[mode]

    def _item(self) -> str:
        field = self.fields[self.pos]
        if field == "mode":
            return self._mode_name(self.values["mode"])
        label = {"host": _label("&Host:"), "key": _label("&Key:")}[field]
        return f"{label} {self.values[field]}"

    def handle(self, gesture: str, char: str) -> bool:
        field = self.fields[self.pos]
        if gesture == "escape":
            self.closed = True
        elif gesture in ("downArrow", "upArrow", "tab", "shift+tab"):
            step = 1 if gesture in ("downArrow", "tab") else -1
            self.pos = (self.pos + step) % len(self.fields)
            self.say(self._item())
        elif field == "mode" and gesture in ("leftArrow", "rightArrow"):
            i = self.MODES.index(self.values["mode"])
            self.values["mode"] = self.MODES[(i + (1 if gesture == "rightArrow" else -1)) % len(self.MODES)]
            self.say(self._item())
        elif gesture == "enter":
            self.closed = True
            self.connect(dict(self.values))
        elif field != "mode" and gesture in ("backspace", "delete"):
            if self.values[field]:
                self.speak_char(self.values[field][-1])
                self.values[field] = self.values[field][:-1]
        elif field != "mode" and len(char) == 1 and char.isprintable():
            self.values[field] += char
            self.speak_char(char)
        return True
