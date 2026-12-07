"""The parts of NVDA's add-on API that do not depend on Windows, as modules of the same names:
globalPluginHandler, appModuleHandler, ui, api, speech, scriptHandler, addonHandler, controlTypes,
NVDAObjects, tones, logHandler, config, keyboardHandler, textInfos (a little).

An NVDAObject wraps an accessibility element: name, role (controlTypes.Role), value, description,
states, location, parent/children/next/previous; add-ons get them in event_ handlers
(event_gainFocus(obj, nextHandler) and others) and can add overlay classes with
chooseNVDAObjectOverlayClasses, whose scripts work while that object has the focus.
"""
from __future__ import annotations

import enum
import functools
import json
import logging
import math
import pathlib
import struct
import sys
import time
import types
from typing import Any, Callable, Optional

from .i18n import _, pgettext

log = logging.getLogger(__name__)


# controlTypes -----------------------------------------------------------------------------------
@functools.lru_cache(maxsize=1)
def _control_data() -> dict:
    return json.loads((pathlib.Path(__file__).parent / "control_types.json").read_text(encoding="utf-8"))


def _label(table: str, name: str) -> str:
    ctx, msgid = _control_data()[table].get(name, ["", ""])
    if not msgid:
        return ""
    return pgettext(ctx, msgid) if ctx else _(msgid)


class _DisplayEnum(enum.IntEnum):
    @property
    def displayString(self) -> str:
        return _label(self._label_table, self.name)


Role = _DisplayEnum("Role", _control_data()["Role"])
Role._label_table = "roleLabels"
State = _DisplayEnum("State", _control_data()["State"])
State._label_table = "stateLabels"
State.negativeDisplayString = property(lambda self: _label("negativeStateLabels", self.name) or self.displayString)


def _role_for(element: Any) -> Role:
    from .presentation import ROLE_LABELS
    role, subrole = element.role or "", element.subrole or ""
    special = {"AXStaticText": "STATICTEXT", "AXGroup": "SECTION", "AXTextField:AXSecureTextField": "PASSWORDEDIT",
               "AXTabGroup": "TABCONTROL", "AXRadioButton:AXTabButton": "TAB", "AXWebArea": "DOCUMENT",
               "AXTextArea": "EDITABLETEXT", "AXTextField": "EDITABLETEXT", "AXPopUpButton": "COMBOBOX",
               "AXOutline": "TREEVIEW", "AXRow:AXOutlineRow": "TREEVIEWITEM", "AXCell": "TABLECELL",
               "AXHeading": "HEADING", "AXImage": "GRAPHIC", "AXSplitter": "SEPARATOR"}
    key = f"{role}:{subrole}" if subrole else role
    name = special.get(key) or special.get(role)
    if name:
        return Role[name]
    label = ROLE_LABELS.get(key, ROLE_LABELS.get(role))
    if label:
        for role_name, (_ctx, msgid) in _control_data()["roleLabels"].items():
            if msgid == label:
                return Role[role_name]
    return Role.UNKNOWN


def _states_for(element: Any) -> set:
    s, role = set(), element.role
    value = element.get("AXValue")
    if role == "AXCheckBox":
        s.add(State.HALFCHECKED if value == 2 else State.CHECKED) if value else None
        s.add(State.CHECKABLE)
    if role == "AXRadioButton" and value == 1:
        s.add(State.CHECKED)
    if element.get("AXSelected") is True:
        s.add(State.SELECTED)
    expanded = element.get("AXExpanded")
    if expanded is not None:
        s.add(State.EXPANDED if expanded else State.COLLAPSED)
    for attr, state in (("AXRequired", State.REQUIRED), ("AXVisited", State.VISITED), ("AXFocused", State.FOCUSED),
                        ("AXHasPopup", State.HASPOPUP)):
        if element.get(attr) is True:
            s.add(state)
    if element.get("AXInvalid") not in (None, False, "false"):
        s.add(State.INVALID_ENTRY)
    if element.get("AXEnabled") is False:
        s.add(State.UNAVAILABLE)
    if element.get("AXEditable") is False and role in ("AXTextField", "AXTextArea"):
        s.add(State.READONLY)
    if role == "AXTextArea":
        s.add(State.MULTILINE)
    if element.subrole == "AXSecureTextField":
        s.add(State.PROTECTED)
    if role == "AXLink":
        s.add(State.LINKED)
    return s


def _control_types_module() -> types.ModuleType:
    m = types.ModuleType("controlTypes")
    m.Role, m.State = Role, State
    for r in Role:                    # NVDA's old ROLE_* / STATE_* names, still used by add-ons
        setattr(m, f"ROLE_{r.name}", r)
    for st in State:
        setattr(m, f"STATE_{st.name}", st)
    m.OutputReason = enum.Enum("OutputReason", "FOCUS QUERY CHANGE MESSAGE CARET ONLYCACHE QUICKNAV FOCUSENTERED MOUSE")
    return m


# NVDAObjects ------------------------------------------------------------------------------------
class NVDAObject:
    """An accessibility element as NVDA's NVDAObject."""

    reader: Any = None                 # set by install()

    def __init__(self, element: Any):
        self._element = element

    def __eq__(self, other):
        return isinstance(other, NVDAObject) and self._element == other._element

    def __hash__(self):
        return hash(self._element)

    def __repr__(self):
        return f"<NVDAObject {self.role.name} {self.name!r}>"

    @staticmethod
    def wrap(element: Any) -> Optional["NVDAObject"]:
        return make_object(element) if element is not None else None

    @property
    def name(self) -> str:
        from .presentation import name_text
        return name_text(self._element) or ""

    @property
    def role(self) -> Role:
        return _role_for(self._element)

    @property
    def roleText(self) -> str:
        from .presentation import role_text
        return role_text(self._element) or ""

    @property
    def value(self) -> Optional[str]:
        v = self._element.get("AXValueDescription") or self._element.get("AXValue")
        return None if v is None else str(v)

    @property
    def description(self) -> str:
        return str(self._element.get("AXHelp") or self._element.get("AXDescription") or "")

    @property
    def states(self) -> set:
        return _states_for(self._element)

    @property
    def location(self):
        from .ocr import element_frame
        try:
            frame = element_frame(self._element)
        except Exception:
            frame = None
        return tuple(int(v) for v in frame) if frame else None

    @property
    def parent(self):
        return self.wrap(self._element.get("AXParent"))

    @property
    def children(self) -> list:
        return [make_object(c) for c in self._element.get("AXChildren") or []]

    @property
    def childCount(self) -> int:
        return len(self._element.get("AXChildren") or [])

    @property
    def firstChild(self):
        kids = self._element.get("AXChildren") or []
        return make_object(kids[0]) if kids else None

    @property
    def lastChild(self):
        kids = self._element.get("AXChildren") or []
        return make_object(kids[-1]) if kids else None

    def _sibling(self, step: int):
        parent = self._element.get("AXParent")
        kids = list(parent.get("AXChildren") or []) if parent is not None else []
        for i, kid in enumerate(kids):
            if kid == self._element and 0 <= i + step < len(kids):
                return make_object(kids[i + step])
        return None

    @property
    def next(self):
        return self._sibling(1)

    @property
    def previous(self):
        return self._sibling(-1)

    @property
    def isFocusable(self) -> bool:
        return bool(self._element.get("AXFocused") is not None)

    @property
    def appModule(self):
        reader = NVDAObject.reader
        return types.SimpleNamespace(appName=getattr(reader, "app_name", ""), processID=0)

    @property
    def windowText(self) -> str:
        return self.name

    def setFocus(self) -> None:
        self._element.set("AXFocused", True)

    def doAction(self, index: int = 0) -> None:
        self._element.perform("AXPress")

    def reportFocus(self) -> None:
        from .presentation import object_speech
        NVDAObject.reader.say(object_speech(self._element))

    def event_gainFocus(self) -> None:
        NVDAObject.reader._default_focus(self._element)

    def event_valueChange(self) -> None:
        NVDAObject.reader._default_value_change(self._element)

    def event_foreground(self) -> None:
        pass


def make_object(element: Any) -> NVDAObject:
    """An NVDAObject with the overlay classes add-ons choose (chooseNVDAObjectOverlayClasses)."""
    obj = NVDAObject(element)
    reader = NVDAObject.reader
    if reader is None:
        return obj
    cls_list: list = [NVDAObject]
    for plugin in reader.event_plugins():
        choose = getattr(plugin, "chooseNVDAObjectOverlayClasses", None)
        if choose is not None:
            try:
                choose(obj, cls_list)
            except Exception:
                log.exception("chooseNVDAObjectOverlayClasses in %s", plugin)
    if cls_list != [NVDAObject]:
        bases = tuple(dict.fromkeys(cls_list))
        if NVDAObject not in bases:
            bases += (NVDAObject,)
        try:
            obj.__class__ = type("Dynamic_" + "".join(c.__name__ for c in bases), bases, {})
        except TypeError:
            log.exception("overlay classes %s", bases)
    return obj


def gestures_of(obj: Any) -> dict:
    """{NVDA gesture: bound script} of an object or plugin: __gestures dicts and @script(gestures=)."""
    found = {}
    for klass in reversed(type(obj).__mro__):
        for attr, value in vars(klass).items():
            if attr.endswith("__gestures") and isinstance(value, dict):
                for gesture, name in value.items():
                    func = getattr(obj, f"script_{name}", None) if name else None
                    if func is not None:
                        found[gesture] = func
            func = getattr(obj, attr, None) if attr.startswith("script_") else None
            for gesture in getattr(func, "__nvdamac_gestures__", []):
                found[gesture] = func
    for gesture, name in getattr(obj, "_gestureMap", {}).items():
        func = getattr(obj, f"script_{name}", None)
        if func is not None:
            found[gesture] = func
    return found


# tones ------------------------------------------------------------------------------------------
_sounds: list = []


def beep(hz: float, length: int, left: int = 50, right: int = 50) -> None:
    """tones.beep: a sine tone, length in milliseconds."""
    rate = 44100
    count = int(rate * length / 1000)
    frames = bytearray()
    for i in range(count):
        fade = min(1.0, i / 200, (count - i) / 200)
        v = int(9000 * fade * math.sin(2 * math.pi * hz * i / rate))
        frames += struct.pack("<hh", v * left // 50, v * right // 50)
    header = b"RIFF" + struct.pack("<I", 36 + len(frames)) + b"WAVEfmt " + struct.pack(
        "<IHHIIHH", 16, 1, 2, rate, rate * 4, 4, 16) + b"data" + struct.pack("<I", len(frames))
    try:
        import AppKit
        data = AppKit.NSData.dataWithBytes_length_(bytes(header + frames), len(header) + len(frames))
        sound = AppKit.NSSound.alloc().initWithData_(data)
        _sounds[:] = [s for s in _sounds if s.isPlaying()] + [sound]
        sound.play()
    except ImportError:
        pass


# Install ----------------------------------------------------------------------------------------
def install(reader: Any) -> None:
    """Puts the modules in sys.modules for add-ons to import."""
    NVDAObject.reader = reader

    class GlobalPlugin:
        def __init__(self):
            pass

        def terminate(self):
            pass

    class AppModule:
        def __init__(self, processID=0, appName=""):
            self.processID, self.appName = processID, appName

        def terminate(self):
            pass

    def module(name: str, **attrs) -> types.ModuleType:
        m = types.ModuleType(name)
        m.__dict__.update(attrs)
        sys.modules[name] = m
        return m

    wrap = NVDAObject.wrap
    say = lambda text, *a, **k: reader.say(str(text))           # noqa: E731

    def browseable(text, title=None, isHtml=False, **_k):
        import re
        if isHtml:
            text = re.sub(r"<[^>]+>", "", str(text))
        reader.show_document(([title] if title else []) + str(text).splitlines())

    module("globalPluginHandler", GlobalPlugin=GlobalPlugin)
    module("appModuleHandler", AppModule=AppModule)
    module("ui", message=say, reviewMessage=say, browseableMessage=browseable)

    def copy_to_clip(text, notify=False):
        try:
            import AppKit
            pb = AppKit.NSPasteboard.generalPasteboard()
            pb.clearContents()
            pb.setString_forType_(str(text), AppKit.NSPasteboardTypeString)
        except ImportError:
            return False
        if notify:
            reader.say(_("Copied to clipboard"))
        return True

    module("api", getFocusObject=lambda: wrap(reader.focus), getNavigatorObject=lambda: wrap(reader.navigator),
           setNavigatorObject=lambda obj: setattr(reader, "navigator", getattr(obj, "_element", obj)),
           getForegroundObject=lambda: wrap(reader.focus.get("AXWindow") if reader.focus is not None else None),
           getClipData=lambda: (reader.clipboard_text() if reader.clipboard_text else "") or "",
           copyToClip=copy_to_clip, setFocusObject=lambda obj: None)

    def speak(sequence, *a, **k):
        reader.say(" ".join(str(x) for x in sequence if isinstance(x, str)))
    module("speech", speakMessage=say, speakText=say, speakSpelling=lambda text, *a, **k: [
        reader.speech.speak_character(c, interrupt=(i == 0)) for i, c in enumerate(str(text))],
        speak=speak, cancelSpeech=lambda: reader.speech.cancel(),
        speakObject=lambda obj, *a, **k: obj.reportFocus())

    repeat = {"gesture": None, "time": 0.0, "count": 0}

    def script(**kwargs):
        def wrap_func(func):
            func.__nvdamac_gestures__ = list(kwargs.get("gestures", [])) + ([kwargs["gesture"]] if "gesture" in kwargs else [])
            func.__doc__ = kwargs.get("description", func.__doc__)
            return func
        return wrap_func

    def note_script(gesture: str) -> None:
        now = time.monotonic()
        repeat["count"] = repeat["count"] + 1 if repeat["gesture"] == gesture and now - repeat["time"] < 0.5 else 0
        repeat["gesture"], repeat["time"] = gesture, now
    reader.note_script = note_script
    module("scriptHandler", script=script, getLastScriptRepeatCount=lambda: repeat["count"])
    module("addonHandler", initTranslation=lambda: None)
    module("controlTypes", **vars(_control_types_module()))
    nvda_objects = module("NVDAObjects", NVDAObject=NVDAObject)
    nvda_objects.__path__ = []
    module("NVDAObjects.behaviors", NVDAObject=NVDAObject)
    module("tones", beep=beep)
    module("logHandler", log=logging.getLogger("addons"))
    module("config", conf=reader.conf)

    class KeyboardInputGesture:
        def __init__(self, name):
            self.name = name

        @classmethod
        def fromName(cls, name):
            return cls(name)

        def send(self):
            sender = getattr(reader, "send_key", None)
            if sender:
                sender(self.name)
    module("keyboardHandler", KeyboardInputGesture=KeyboardInputGesture)
