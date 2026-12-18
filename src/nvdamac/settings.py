"""NVDA's menu and Settings dialog, spoken, with NVDA's structure and labels (gui/__init__.py,
gui/settingsDialogs.py).

The NVDA menu (NVDA+N): Preferences (Settings..., Speech dictionaries, Punctuation/symbol
pronunciation, Input gestures), Tools, Help, Configuration profiles, Revert / Save configuration,
Exit; Up/Down, Right or Enter opens a submenu, Left or Escape closes it, a letter is the item's
accelerator, as a Windows menu.

The Settings dialog: the categories list, then each category's controls. Tab / Shift+Tab move
between controls (Shift+Tab from the first goes back to the categories), Up/Down or Left/Right
change a combo box or slider, Space checks a check box or presses a button, typing fills an edit
field, Control+Tab / Control+Shift+Tab change category, Enter is OK, Escape is Cancel and undoes
every change made in the dialog. Changes apply at once, as NVDA's do when you press Apply.

Only what means something on a Mac is there; Windows-only options (sign-in screen, Windows OCR's
API, touch screens, UI Automation, COM registration) are left out.
"""
from __future__ import annotations

import logging
from typing import Any, Callable, Optional

from .i18n import _, pgettext
from .modes import Modal

log = logging.getLogger(__name__)


def plain(label: str) -> str:
    return label.replace("&", "").rstrip(":").strip()


def accelerator(label: str) -> str:
    i = label.find("&")
    return label[i + 1].lower() if 0 <= i < len(label) - 1 else ""


# Controls ---------------------------------------------------------------------------------------
class Control:
    kind = ""
    group = ""                      # the group box it is in (NVDA says "Font grouping" on entering it)

    def __init__(self, label: str, get: Callable[[], Any], set: Callable[[Any], None]):
        self.label, self.get, self.set = label, get, set
        self.original = None

    def remember(self) -> None:
        if self.original is None:
            try:
                self.original = (self.get(),)
            except Exception:
                self.original = (None,)

    def restore(self) -> None:
        if self.original is not None and self.original[0] != self.get():
            self.set(self.original[0])

    def value_text(self) -> str:
        return ""

    def spoken(self) -> str:
        return " ".join(p for p in (_(self.label).replace("&", "").rstrip(":") if self.label else "",
                                    _(self.kind) if self.kind else "", self.value_text()) if p)

    def change(self, step: int) -> Optional[str]:
        return None


class CheckBox(Control):
    kind = "check box"

    def value_text(self) -> str:
        return _("checked") if self.get() else _("not checked")

    def toggle(self) -> str:
        self.remember()
        self.set(not self.get())
        return self.value_text()


class Combo(Control):
    kind = "combo box"

    def __init__(self, label, get, set, values: Callable[[], list] | list, names: Callable[[Any], str] = str):
        super().__init__(label, get, set)
        self._values, self.names = values, names

    @property
    def values(self) -> list:
        return self._values() if callable(self._values) else self._values

    def value_text(self) -> str:
        try:
            return str(self.names(self.get()))
        except Exception:
            return str(self.get())

    def change(self, step: int) -> Optional[str]:
        values = self.values
        if not values:
            return None
        current = self.get()
        i = values.index(current) if current in values else -1
        new = max(0, min(len(values) - 1, i + step))
        if new == i:
            return self.value_text()
        self.remember()
        self.set(values[new])
        # A value that could not be applied (a synthesizer that fails) is passed over: the arrow goes on
        # to the next one, as long as there is one.
        direction = 1 if step > 0 else -1
        while self.get() == current and 0 <= new + direction < len(values) and abs(step) == 1:
            new += direction
            self.set(values[new])
        return self.value_text()


class Slider(Control):
    kind = "slider"

    def __init__(self, label, get, set, low: int = 0, high: int = 100, step: int = 1):
        super().__init__(label, get, set)
        self.low, self.high, self.step = low, high, step

    def value_text(self) -> str:
        return str(self.get())

    def change(self, step: int) -> Optional[str]:
        current = self.get() or 0
        new = max(self.low, min(self.high, current + step * self.step))
        if new != current:
            self.remember()
            self.set(new)
        return self.value_text()


class Edit(Control):
    kind = "edit"

    def value_text(self) -> str:
        return str(self.get() or "") or _("blank")

    def type(self, char: str) -> None:
        self.remember()
        self.set(str(self.get() or "") + char)

    def erase(self) -> Optional[str]:
        text = str(self.get() or "")
        if not text:
            return None
        self.remember()
        self.set(text[:-1])
        return text[-1]


class Text(Control):
    """A read-only text field (the Speech panel's Synthesizer)."""
    kind = "edit"

    def value_text(self) -> str:
        return " ".join(p for p in (_("read only"), str(self.get() or "")) if p)


class Button(Control):
    kind = "button"

    def __init__(self, label: str, press: Callable[[], None]):
        super().__init__(label, lambda: None, lambda v: None)
        self.press = press


class Panel:
    def __init__(self, title: str, controls: Callable[[], list]):
        self.title, self.make = title, controls
        self._controls: Optional[list] = None

    @property
    def controls(self) -> list:
        if self._controls is None:
            self._controls = [c for c in self.make() if c is not None]
        return self._controls


# The Settings dialog -----------------------------------------------------------------------------
class SettingsDialog(Modal):
    def __init__(self, say, speak_char: Callable[[str], None], panels: list[Panel], start: int = 0,
                 on_ok: Callable[[], None] = lambda: None):
        super().__init__(say)
        self.panels, self.speak_char, self.on_ok = panels, speak_char, on_ok
        self.cat = max(0, min(start, len(panels) - 1))
        self.pos = -1                    # -1: in the categories list
        # As NVDA: "NVDA Settings: Speech (normal configuration) dialog  Categories list  Speech 2 of 17".
        if len(panels) > 1:
            title = f"{_('NVDA Settings')}: {_(self.panels[self.cat].title)} ({_('normal configuration')})"
            say(f"{title} {_('dialog')} {_label_text('&Categories:')} {_('list')} {self._category()}")

    def _category(self) -> str:
        return f"{_(self.panels[self.cat].title)} " + \
            _("{number} of {total}").format(number=self.cat + 1, total=len(self.panels))

    @property
    def controls(self) -> list:
        return self.panels[self.cat].controls

    _last_group = ""

    def _announce(self) -> None:
        if self.pos < 0:
            self._last_group = ""
            self.say(self._category())
        else:
            control = self.controls[self.pos]
            prefix = ""
            if control.group and control.group != self._last_group:
                prefix = f"{control.group} {_('grouping')} "
            self._last_group = control.group
            self.say(prefix + control.spoken())

    def _all_controls(self):
        for panel in self.panels:
            if panel._controls is not None:
                yield from panel._controls

    def handle(self, gesture: str, char: str) -> bool:
        control = self.controls[self.pos] if self.pos >= 0 and self.controls else None
        if gesture == "escape":                          # Cancel: every change undone
            for c in reversed(list(self._all_controls())):
                try:
                    c.restore()
                except Exception:
                    log.exception("restoring %s", c.label)
            self.closed = True
            pass                                          # NVDA reads the focus it goes back to
        elif gesture == "enter" and not isinstance(control, Button):
            self.closed = True
            self.on_ok()
            pass
        elif gesture in ("control+tab", "control+shift+tab"):
            self.cat = (self.cat + (1 if gesture == "control+tab" else -1)) % len(self.panels)
            self.pos = -1
            self._announce()
        elif gesture == "tab":
            if self.controls:
                self.pos = (self.pos + 1) % len(self.controls) if self.pos + 1 < len(self.controls) else -1
            self._announce()
        elif gesture == "shift+tab":
            self.pos = self.pos - 1 if self.pos >= 0 else len(self.controls) - 1
            self._announce()
        elif self.pos < 0:
            if gesture in ("downArrow", "upArrow"):
                self.cat = max(0, min(len(self.panels) - 1, self.cat + (1 if gesture == "downArrow" else -1)))
                self._announce()
            elif len(char) == 1 and char.isprintable():
                for k in list(range(self.cat + 1, len(self.panels))) + list(range(0, self.cat + 1)):
                    if _(self.panels[k].title).lower().startswith(char.lower()):
                        self.cat = k
                        self._announce()
                        break
        elif isinstance(control, CheckBox) and gesture == "space":
            self.say(control.toggle())
        elif isinstance(control, Button) and gesture in ("space", "enter"):
            control.press()
        elif isinstance(control, (Combo, Slider)) and gesture in ("downArrow", "upArrow", "rightArrow", "leftArrow",
                                                                  "pageDown", "pageUp", "home", "end"):
            step = {"downArrow": 1, "rightArrow": 1, "upArrow": -1, "leftArrow": -1,
                    "pageDown": 10, "pageUp": -10, "home": -100000, "end": 100000}[gesture]
            if isinstance(control, Slider) and gesture in ("upArrow", "rightArrow", "downArrow", "leftArrow"):
                step = 1 if gesture in ("upArrow", "rightArrow") else -1    # sliders: up is more
            result = control.change(step)
            if result is not None:
                self.say(result)
        elif isinstance(control, Edit):
            if gesture in ("backspace", "delete"):
                erased = control.erase()
                if erased:
                    self.speak_char(erased)
            elif len(char) == 1 and char.isprintable():
                control.type(char)
                self.speak_char(char)
        elif isinstance(control, Combo) and len(char) == 1 and char.isprintable():
            values = control.values
            names = [str(control.names(v)) for v in values]
            current = values.index(control.get()) if control.get() in values else -1
            for k in list(range(current + 1, len(values))) + list(range(0, current + 1)):
                if names[k].lower().startswith(char.lower()):
                    control.remember()
                    control.set(values[k])
                    self.say(control.value_text())
                    break
        return True


def _label_text(label: str) -> str:
    return _(label).replace("&", "").rstrip(":")


# The NVDA menu ------------------------------------------------------------------------------------
class Item:
    def __init__(self, label: str, run: Callable[[], None]):
        self.label, self.run = label, run


class Sub:
    def __init__(self, label: str, items: list):
        self.label, self.items = label, items


class NVDAMenu(Modal):
    def __init__(self, say, items: list):
        super().__init__(say)
        self.stack = [(items, 0)]
        say(f"NVDA {_('menu')} {self._item()}")

    @property
    def items(self) -> list:
        return self.stack[-1][0]

    @property
    def pos(self) -> int:
        return self.stack[-1][1]

    def _set_pos(self, pos: int) -> None:
        self.stack[-1] = (self.items, pos)

    def _item(self) -> str:
        item = self.items[self.pos]
        text = _(item.label).replace("&", "")
        key = accelerator(_(item.label))
        if isinstance(item, Sub):
            text += " " + _("submenu")
        return f"{text} {key}" if key else text

    @property
    def path(self) -> list:
        """The submenus open, from the top (the menu window's title)."""
        return list(getattr(self, "_path", []))

    def _activate(self, item) -> None:
        if isinstance(item, Sub):
            self._path = self.path + [item]
            self.stack.append((item.items, 0))
            self.say(self._item())
        else:
            self.closed = True
            item.run()

    def handle(self, gesture: str, char: str) -> bool:
        if gesture in ("downArrow", "upArrow"):
            self._set_pos((self.pos + (1 if gesture == "downArrow" else -1)) % len(self.items))
            self.say(self._item())
        elif gesture in ("home", "end"):
            self._set_pos(0 if gesture == "home" else len(self.items) - 1)
            self.say(self._item())
        elif gesture in ("enter", "space") or (gesture == "rightArrow" and isinstance(self.items[self.pos], Sub)):
            self._activate(self.items[self.pos])
        elif gesture in ("escape", "leftArrow"):
            if len(self.stack) > 1:
                self.stack.pop()
                self._path = self.path[:-1]
                self.say(self._item())
            elif gesture == "escape":
                self.closed = True
        elif len(char) == 1 and char.isprintable():
            matches = [i for i, it in enumerate(self.items) if accelerator(_(it.label)) == char.lower()]
            if len(matches) == 1:
                self._set_pos(matches[0])
                self._activate(self.items[matches[0]])
            elif matches:
                after = [i for i in matches if i > self.pos] or matches
                self._set_pos(after[0])
                self.say(self._item())
        return True


# NVDA's settings panels, bound to the screen reader -------------------------------------------------
def panels(reader: Any) -> list[Panel]:
    from . import i18n, louis, synth as synths
    conf = reader.conf

    def section(name: str) -> dict:
        return conf.setdefault(name, {})

    def check(label: str, sec: str, key: str, default: bool, after: Callable[[bool], None] = None) -> CheckBox:
        def setter(v):
            section(sec)[key] = v
            if after:
                after(v)
            reader._sync_formatting()
        return CheckBox(label, lambda: section(sec).get(key, default), setter)

    def combo(label, sec, key, default, values, names=str, after=None) -> Combo:
        def setter(v):
            section(sec)[key] = v
            if after:
                after(v)
            reader._sync_formatting()
        return Combo(label, lambda: section(sec).get(key, default), setter, values, names)

    def slider(label, sec, key, default, low=0, high=100, step=1, after=None) -> Slider:
        def setter(v):
            section(sec)[key] = v
            if after:
                after(v)
        return Slider(label, lambda: section(sec).get(key, default), setter, low, high, step)

    on_off_names = {True: _("on"), False: _("off")}

    # General
    def general():
        def set_language(lang):
            i18n.set_language(lang)
        return [
            combo("NVDA &Language (requires restart):", "general", "language", "auto",
                  ["auto"] + i18n.available_languages(), lambda v: _("User default") if v == "auto" else v, set_language),
            check("&Save configuration when exiting NVDA", "general", "saveConfigurationOnExit", True),
            check("Sho&w exit options when exiting NVDA", "general", "askToExit", True),
            check("&Play sounds when starting or exiting NVDA", "general", "playStartAndExitSounds", True),
            check("St&art NVDA after I sign in", "general", "startAfterSignIn", False, _set_login_item),
            check("Automatically check for &updates to NVDA", "update", "autoCheck", True),
        ]

    # Speech (the synthesizer and NVDA's voice settings are on one page here)
    def speech():
        """NVDA's Speech category: the synthesizer, then its own settings in NVDA's order (Language,
        Voice, Variant, Rate, Rate boost, Pitch, Volume, Inflection), each one only if this
        synthesizer has it, as NVDA's VoiceSettingsPanel builds them from the driver."""
        speech_obj = reader.speech
        supported = getattr(speech_obj, "supported_settings", ("voice", "rate"))
        all_voices = _voices(reader)

        def language_of(ident):
            for v_ident, _n, lang in all_voices:
                if v_ident == ident:
                    return lang
            return None

        def current_voice():
            voice = conf["speech"].get("voice")
            if voice and any(v[0] == voice for v in all_voices):
                return voice
            try:
                return speech_obj.current_voice()
            except Exception:
                return None

        def current_language():
            return conf["speech"].get("synthLanguage") or language_of(current_voice()) or ""

        def voices():
            ids = [v[0] for v in all_voices]
            if "language" in supported:
                lang = current_language()
                ids = [v[0] for v in all_voices if v[2] == lang] or ids
            return ids

        def voice_name(v):
            for ident, name, *rest in all_voices:
                if ident == v:
                    if "language" in supported:
                        return name                      # the language is its own combo box
                    return f"{name} ({rest[0]})" if rest and rest[0] and rest[0] not in name else name
            return str(v).split(".")[-1] if v else _("default")

        def set_language(lang):
            conf["speech"]["synthLanguage"] = lang
            # The language's first voice, as a synthesizer's Language setting does.
            matching = [v[0] for v in all_voices if v[2] == lang]
            if matching and current_voice() not in matching:
                reader.set_speech_setting("voice", matching[0])

        controls = [
            # NVDA's Speech panel: the synthesizer's name, read only, and Change... (Select Synthesizer).
            Text("Synthesizer", lambda: synths.NAMES.get(conf["speech"]["synth"], conf["speech"]["synth"]),
                 lambda v: None),
            Button("C&hange...", lambda: reader.open_synthesizer_dialog()),
        ]
        if "language" in supported and all_voices:
            languages = sorted({v[2] for v in all_voices if v[2]}, key=lambda l: _language_name(l).lower())
            controls.append(Combo("&Language", current_language, set_language, languages, _language_name))
        if "voice" in supported and all_voices:
            controls.append(Combo("&Voice", current_voice, lambda v: reader.set_speech_setting("voice", v),
                                  voices, voice_name))
        variants = list(getattr(type(speech_obj), "variants", lambda: [])()) if "variant" in supported else []
        if variants:
            controls.append(Combo("V&ariant", lambda: conf["speech"].get("variant"),
                                  lambda v: reader.set_speech_setting("variant", v), [None] + variants,
                                  lambda v: _("default") if v is None else v.replace("_", " ")))
        controls.append(Slider("&Rate",
                               lambda: int(round((conf["speech"].get("rate") if conf["speech"].get("rate") is not None
                                                  else 0.5) * 100)),
                               lambda v: reader.set_speech_setting("rate", v), 0, 100, 1))
        if "rateBoost" in supported:
            controls.append(CheckBox("Rate boos&t", lambda: bool(conf["speech"].get("rateBoost", False)),
                                     lambda v: reader.set_speech_setting("rateBoost", v)))
        for key, label in (("pitch", "&Pitch"), ("volume", "V&olume"), ("inflection", "&Inflection")):
            if key in supported:
                default = 100 if key == "volume" else 50
                controls.append(Slider(label, lambda key=key, default=default: conf["speech"].get(key, default),
                                       lambda v, key=key: reader.set_speech_setting(key, v), 0, 100, 1))
        controls += [
            check("Automatic language switching (when supported)", "speech", "autoLanguageSwitching", True),
            check("Automatic dialect switching (when supported)", "speech", "autoDialectSwitching", False),
            check("Report lan&guage changes while reading", "speech", "reportLanguage", False),
            combo("Punctuation/symbol &level:", "speech", "symbolLevel", "some", ["none", "some", "most", "all"],
                  lambda v: pgettext("symbolLevel", v), lambda v: setattr(reader.speech, "symbol_level", v)),
            check("Trust voice's language when processing characters and symbols", "speech", "trustVoiceLanguage", True),
            slider("Capital pitch change percentage", "speech", "capPitchChange", 30, 0, 100, 5,
                   lambda v: setattr(reader.speech, "cap_pitch_change", v)),
            check("Say &cap before capitals", "speech", "sayCapForCapitals", False),
            check("&Beep for capitals", "speech", "beepForCapitals", False),
            check("Unicode normali&zation", "speech", "unicodeNormalization", False),
            check("Delayed descriptions for characters on cursor movement", "speech", "delayedCharacterDescriptions", False),
            check("Include Unicode Consortium data (including emoji) when processing characters and symbols",
                  "speech", "includeCLDR", True, lambda v: reader._set_cldr(v)),
        ]
        return controls

    # Braille
    def braille():
        lang = lambda: i18n.resolve(conf["general"]["language"])  # noqa: E731

        def set_table(table):
            if reader.braille is not None:
                reader.braille.table = louis.resolve(table, lang())
        return [
            combo("&Output table:", "braille", "translationTable", "auto", lambda: ["auto"] + [t["file"] for t in louis.tables()],
                  lambda v: _("Automatic ({name})").format(name=_(louis.table_name(louis.default_table(lang()))))
                  if v == "auto" else _(louis.table_name(v)), set_table),
            combo("&Input table:", "braille", "inputTable", "auto",
                  lambda: ["auto"] + [t["file"] for t in louis.tables(output=False)],
                  lambda v: _("Automatic ({name})").format(name=_(louis.table_name(louis.default_input_table(lang()))))
                  if v == "auto" else _(louis.table_name(v))),
            combo("Braille mode:", "braille", "mode", "followCursors", ["followCursors", "speechOutput"],
                  lambda v: _("follow cursors") if v == "followCursors" else _("speech output")),
            check("&Show cursor", "braille", "showCursor", True),
            combo("Tether B&raille:", "braille", "tetherTo", "auto", ["auto", "focus", "review"],
                  lambda v: {"auto": _("automatically"), "focus": _("to focus"), "review": _("to review")}[v]),
            check("Spea&k character when routing cursor in text", "braille", "speakOnRouting", False),
            slider("Auto&matic scroll rate", "braille", "autoScrollSeconds", 3, 1, 20, 1),
        ]

    # Audio
    def audio():
        return [
            combo("&Sound split mode:", "speech", "soundSplit", "off", ["off", "left", "right"],
                  lambda v: {"off": _("Disabled"), "left": _("Left"), "right": _("Right")}[v],
                  lambda v: getattr(reader.speech, "set_balance", lambda s: None)(v)),
            check("Volume of NVDA sounds follows voice volume", "audio", "soundVolumeFollowsVoice", False),
            slider("Volume of NVDA sounds", "audio", "soundVolume", 100, 0, 100, 5),
        ]

    # Vision
    def vision():
        def highlight(v):
            if bool(v) != (reader.highlighter is not None):
                reader.cmd_toggle_highlighter()
        return [
            check("Visual Highlight", "vision", "highlight", False, highlight),
            check("Highlight system fo&cus", "vision", "highlightFocus", True),
            check("Highlight navigator &object", "vision", "highlightNavigator", True),
            check("Highlight browse &mode cursor", "vision", "highlightBrowse", True),
        ]

    def magnifier():
        def enable(v):
            if bool(v) != (reader.magnifier is not None):
                reader.cmd_toggle_magnifier()
        return [
            CheckBox("&Enable magnifier (immediate effect)", lambda: reader.magnifier is not None, enable),
            combo("&Zoom (%):", "magnifier", "zoom", 2.0, [1.5, 2.0, 3.0, 4.0, 6.0, 8.0, 10.0, 16.0],
                  lambda v: f"{int(v * 100)}", lambda v: setattr(reader.magnifier, "zoom", v) if reader.magnifier else None),
            combo("Color f&ilter:", "magnifier", "filter", "normal", ["normal", "grayscale", "inverted"],
                  lambda v: {"normal": pgettext("magnifier", "Normal"), "grayscale": pgettext("magnifier", "Grayscale"),
                             "inverted": pgettext("magnifier", "Inverted")}[v],
                  lambda v: reader.magnifier.set_filter(v) if reader.magnifier else None),
            check("Follow &mouse", "magnifier", "followMouse", True),
            check("Follow &system focus", "magnifier", "followFocus", True),
            check("Follow &navigator object", "magnifier", "followNavigator", True),
        ]

    # Keyboard
    def keyboard():
        return [
            check("Caps Lock", "keyboard", "useCapsLockAsNVDAModifierKey", True),
            check("Control+Option", "keyboard", "useControlOptionAsNVDAModifierKey", False),
            check("Speak typed &characters:", "keyboard", "speakTypedCharacters", True),
            check("Speak typed &words:", "keyboard", "speakTypedWords", False),
            check("Speech &interrupt for typed characters", "keyboard", "speechInterruptForCharacters", True),
            check("Speech i&nterrupt for Enter key", "keyboard", "speechInterruptForEnter", True),
            check("&Beep if typing lowercase letters when caps lock is on", "keyboard", "beepForLowercaseWithCapslock", True),
            check("Speak c&ommand keys", "keyboard", "speakCommandKeys", False),
            slider("&Multiple key press timeout (ms):", "keyboard", "multiPressTimeout", 500, 100, 20000, 100),
        ]

    # Mouse
    def mouse():
        return [
            check("Enable mouse &tracking", "mouse", "enableMouseTracking", True),
            combo("Text &unit resolution:", "mouse", "mouseTextUnit", "paragraph",
                  ["character", "word", "line", "paragraph"], lambda v: _(v)),
            check("Report &object when mouse enters it", "mouse", "reportObjectRoleOnMouseEnter", False),
            check("&Play audio coordinates when mouse moves", "mouse", "audioCoordinatesOnMouseMove", False),
        ]

    # Review Cursor
    def review():
        return [
            check("Follow system &focus", "reviewCursor", "followFocus", True),
            check("Follow System &Caret", "reviewCursor", "followCaret", True),
            check("Follow &mouse cursor", "reviewCursor", "followMouse", False),
            check("&Simple review mode", "reviewCursor", "simpleReviewMode", True),
        ]

    # Object Presentation
    def objects():
        return [
            check("Report &tooltips", "presentation", "reportTooltips", False),
            check("Report &notifications", "presentation", "reportNotifications", True),
            check("Report object shortcut &keys", "presentation", "reportKeyboardShortcuts", True),
            check("Report object &position information", "presentation", "reportObjectPositionInformation", True),
            check("Report object &descriptions", "presentation", "reportObjectDescriptions", True),
            combo("Progress &bar output:", "presentation", "progressBarOutput", "beep", ["off", "speak", "beep", "both"],
                  lambda v: {"off": _("off"), "speak": _("Speak"), "beep": _("Beep"), "both": _("Speak and beep")}[v]),
            check("Report backg&round progress bars", "presentation", "reportBackgroundProgressBars", False),
            check("Report dynamic &content changes", "presentation", "reportDynamicContentChanges", True),
        ]

    # Browse Mode
    def browse():
        return [
            combo("&Maximum number of characters on one line", "virtualBuffers", "maxLineLength", 100,
                  [10, 20, 40, 60, 80, 100, 120, 150, 200, 250, 500, 1000, 10000]),
            combo("&Number of lines per page", "virtualBuffers", "linesPerPage", 25, [5, 10, 15, 20, 25, 30, 40, 50, 100, 150]),
            check("Use &screen layout (when supported)", "virtualBuffers", "useScreenLayout", True),
            check("&Enable browse mode on page load", "virtualBuffers", "enableOnPageLoad", True),
            check("Automatic &Say All on page load", "virtualBuffers", "autoSayAllOnPageLoad", True),
            check("Include l&ayout tables", "virtualBuffers", "includeLayoutTables", False),
            check("Automatic focus mode for focus changes", "virtualBuffers", "autoFocusFocusableElements", True),
            check("Automatic focus mode for caret movement", "virtualBuffers", "autoPassThroughOnCaretMove", False),
            check("Audio indication of focus and browse modes", "virtualBuffers", "passThroughAudioIndication", True),
            check("&Trap all non-command gestures from reaching the document", "virtualBuffers", "trapNonCommandGestures", True),
        ]

    # Document Formatting (NVDA's order)
    def formatting():
        """NVDA's Document Formatting category, group by group in NVDA's order."""
        def boxes(group, rows):
            out = []
            for label, key, default in rows:
                c = check(label, "documentFormatting", key, default)
                c.group = group
                out.append(c)
            return out

        def grouped(group, control):
            control.group = group
            return control
        font, info, pages, tables, elements = (_("Font"), _("Document information"), _("Pages and spacing"),
                                               _("Table information"), _("Elements"))
        controls = boxes(font, [
            ("&Font name", "reportFontName", False), ("Font &size", "reportFontSize", False),
            ("Font attrib&utes", "reportFontAttributes", False),
            ("Su&perscripts and subscripts", "reportSuperscriptsAndSubscripts", False),
            ("Small Caps", "reportSmallCaps", False),
            ("E&mphasis", "reportEmphasis", False), ("Highlighted (mar&ked) text", "reportHighlight", True),
            ("St&yle", "reportStyle", False), ("&Colors", "reportColor", False)])
        controls += boxes(info, [
            ("Commen&ts", "reportComments", True), ("&Bookmarks", "reportBookmarks", True),
            ("&Editor revisions", "reportRevisions", True),
            ("Spelling or grammar e&rrors", "reportSpellingErrors", True)])
        controls += boxes(pages, [("&Pages", "reportPage", True), ("Line &numbers", "reportLineNumber", False)])
        controls.append(grouped(pages, combo(
            "Line &indentation reporting:", "documentFormatting", "reportLineIndentation", "off",
            ["off", "speech", "tones", "both"],
            lambda v: {"off": _("Off"), "speech": _("Speech"), "tones": _("Tones"), "both": _("Both Speech and Tones")}[v])))
        controls += boxes(pages, [("Ignore &blank lines for line indentation reporting", "ignoreBlankLinesForRLI", False)])
        controls.append(grouped(pages, slider("Indent tone &duration (ms):", "documentFormatting", "indentToneDuration",
                                              40, 10, 2000, 10)))
        controls += boxes(pages, [
            ("&Paragraph indentation", "reportParagraphIndentation", False), ("&Line spacing", "reportLineSpacing", False),
            ("&Alignment", "reportAlignment", False)])
        controls += boxes(tables, [("&Tables", "reportTables", True)])
        controls.append(grouped(tables, combo(
            "H&eaders", "documentFormatting", "reportTableHeaders", "rowsAndColumns",
            ["off", "rows", "columns", "rowsAndColumns"],
            lambda v: {"off": _("Off"), "rows": _("Rows"), "columns": _("Columns"),
                       "rowsAndColumns": _("Rows and columns")}[v])))
        controls += boxes(tables, [("Cell c&oordinates", "reportTableCellCoords", True)])
        controls.append(grouped(tables, combo(
            "Cell &borders:", "documentFormatting", "reportCellBorders", "off", ["off", "styles", "colorsAndStyles"],
            lambda v: {"off": _("Off"), "styles": _("Styles"), "colorsAndStyles": _("Both Colors and Styles")}[v])))
        controls += boxes(elements, [
            ("&Headings", "reportHeadings", True), ("Lin&ks", "reportLinks", True), ("Link type", "reportLinkType", True),
            ("&Graphics", "reportGraphics", True), ("&Lists", "reportLists", True), ("Block &quotes", "reportBlockQuotes", True),
            ("&Groupings", "reportGroupings", True), ("Lan&dmarks and regions", "reportLandmarks", True),
            ("Arti&cles", "reportArticles", False), ("Fra&mes", "reportFrames", True),
            ("&Figures and captions", "reportFigures", True), ("&Clickable", "reportClickable", True)])
        controls.append(check("Report formatting chan&ges after the cursor (can cause a lag)", "documentFormatting",
                              "detectFormatAfterCursor", False))
        return controls

    def navigation():
        return [combo("&Paragraph style:", "virtualBuffers", "paragraphStyle", "handler",
                      ["handler", "singleLineBreak", "multiLineBreak"],
                      lambda v: {"handler": _("Handled by application"), "singleLineBreak": _("Single line break"),
                                 "multiLineBreak": _("Multi line break")}[v])]

    def remote():
        r = section("remote")
        return [
            Combo("&Mode:", lambda: r.get("mode", "master"), lambda v: r.__setitem__("mode", v), ["master", "slave"],
                  lambda v: pgettext("remote", "Controlling remote computer") if v == "master"
                  else pgettext("remote", "Connected as controlled computer")),
            Edit("&Host:", lambda: r.get("host", ""), lambda v: r.__setitem__("host", v)),
            Edit("&Port:", lambda: str(r.get("port", 6837)), lambda v: r.__setitem__("port", int(v) if str(v).isdigit() else 6837)),
            Edit("&Key:", lambda: r.get("key", ""), lambda v: r.__setitem__("key", v)),
            check("Automatically &connect after NVDA starts", "remote", "autoConnect", False),
            check("&Mute when controlling the local computer", "remote", "muteOnLocalControl", False),
        ]

    def ocr():
        return [
            combo("Recognition &language:", "ocr", "language", "auto",
                  lambda: ["auto"] + [lang.replace("_", "-") for lang in i18n.available_languages()],
                  lambda v: _("automatically") if v == "auto" else v),
            check("Periodically &refresh recognized content", "ocr", "autoRefresh", False),
            check("Automatically say all on result", "ocr", "autoSayAllOnResult", False),
            check("Read unlabeled buttons from their picture", "ocr", "labelUnlabeledControls", False),
            check("Read windows that show nothing to screen readers", "ocr", "autoRecognizeInaccessible", False),
        ]

    def privacy():
        def curtain(v):
            if bool(v) != (reader.curtain is not None):
                reader.cmd_toggle_screen_curtain()

        def level(v):
            logging.getLogger().setLevel({"debug": logging.DEBUG, "info": logging.INFO, "warning": logging.WARNING}[v])
        return [
            combo("L&ogging level:", "general", "loggingLevel", "info", ["debug", "info", "warning"],
                  lambda v: {"debug": _("debug"), "info": _("info"), "warning": _("warning")}[v], level),
            CheckBox("Make screen black (immediate effect)", lambda: reader.curtain is not None, curtain),
            check("&Play sound when toggling Screen Curtain", "screenCurtain", "playToggleSounds", True),
        ]

    def addon_store():
        return [
            combo("Automatic &updates:", "addonStore", "automaticUpdates", "notify", ["notify", "disabled"],
                  lambda v: {"notify": _("Notify"), "disabled": _("Disabled")}[v]),
            combo("Default update &channel:", "addonStore", "defaultUpdateChannel", "stable",
                  ["stable", "beta", "dev", "any"],
                  lambda v: {"stable": _("Stable"), "beta": _("Beta"), "dev": _("Dev"), "any": _("Any")}[v]),
            check("Allow automatic updates to install incompatible add-ons", "addonStore",
                  "allowIncompatibleUpdates", False),
        ]

    # NVDA's categories in NVDA's order (NVDASettingsDialog.categoryClasses). Windows-only ones are
    # left out: Input Composition (Windows IME), Touch Interaction.
    return [
        Panel("General", general), Panel("Speech", speech), Panel("Braille", braille), Panel("Audio", audio),
        Panel("Privacy and Security", privacy), Panel("Vision", vision), Panel("Magnifier", magnifier),
        Panel("Keyboard", keyboard), Panel("Mouse", mouse), Panel("Review Cursor", review),
        Panel("Object Presentation", objects), Panel("Browse Mode", browse),
        Panel("Document Formatting", formatting), Panel("Document Navigation", navigation),
        Panel("Remote Access", remote), Panel("Add-on Store", addon_store), Panel("Windows OCR", ocr),
    ]


def _voices(reader) -> list:
    try:
        return list(type(reader.speech).voices())
    except Exception:
        return []


PANEL_TITLES = ("General", "Speech", "Braille", "Audio", "Privacy and Security", "Vision", "Magnifier", "Keyboard",
                "Mouse", "Review Cursor", "Object Presentation", "Browse Mode", "Document Formatting",
                "Document Navigation", "Remote Access", "Add-on Store", "Windows OCR")
PANEL_INDEX = {"general": 0, "speech": 1, "synthesizer": 1, "voice": 1, "braille": 2, "audio": 3, "privacy": 4,
               "vision": 5, "magnifier": 6, "keyboard": 7, "mouse": 8, "review": 9, "object_presentation": 10,
               "browse_mode": 11, "document_formatting": 12, "document_navigation": 13, "remote": 14,
               "addon_store": 15, "ocr": 16}


def _set_login_item(on: bool) -> None:
    """NVDA's "Start NVDA after I sign in": a LaunchAgent that opens NVDA for Mac at login."""
    import os
    import pathlib
    import sys
    path = pathlib.Path(os.path.expanduser("~/Library/LaunchAgents/org.nvdamac.screenreader.plist"))
    if not on:
        path.unlink(missing_ok=True)
        return
    program = sys.executable if getattr(sys, "frozen", False) else None
    args = [program] if program else [sys.executable, "-m", "nvdamac"]
    items = "".join(f"<string>{a}</string>" for a in args)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>org.nvdamac.screenreader</string>
<key>ProgramArguments</key><array>{items}</array>
<key>RunAtLoad</key><true/>
</dict></plist>
""")
