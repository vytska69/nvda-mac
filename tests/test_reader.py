"""Tests that run anywhere: presentation, translations, symbols, browse mode, caret reading and
commands, on fake elements."""
import copy

import pytest

from nvdamac import config, i18n, symbols
from nvdamac.browsemode import Buffer, flatten
from nvdamac.core import ScreenReader
from nvdamac.keyboard import COMMAND, CONTROL, OPTION, SHIFT, gesture_name
from nvdamac.presentation import object_speech
from nvdamac.speech import LogSpeech
from nvdamac.textreview import caret_speech


class Fake:
    def __init__(self, role, children=(), subrole="", **attrs):
        self.attrs = {"AXRole": role, "AXSubrole": subrole, **attrs}
        self.attrs["AXChildren"] = list(children)
        for child in children:
            child.attrs["AXParent"] = self
        self.pressed = 0
        self.focused = 0
        self.range = None

    @property
    def role(self):
        return self.attrs.get("AXRole", "")

    @property
    def subrole(self):
        return self.attrs.get("AXSubrole", "")

    def get(self, attribute, default=None):
        return self.attrs.get(attribute, default)

    def perform(self, action="AXPress"):
        self.pressed += 1
        return True

    def focus(self):
        self.focused += 1
        return True

    def get_range(self, attribute="AXSelectedTextRange"):
        return self.range

    def line_text(self, index):
        return None


def text(value):
    return Fake("AXStaticText", AXValue=value)


@pytest.fixture(autouse=True)
def english():
    i18n.set_language("en")
    yield
    i18n.set_language("en")


def reader(**conf_changes):
    conf = copy.deepcopy(config.DEFAULTS)
    conf["virtualBuffers"]["autoSayAllOnPageLoad"] = False
    for section, values in conf_changes.items():
        conf[section].update(values)
    speech = LogSpeech(echo=False)
    return ScreenReader(speech, conf), speech


def test_objects():
    assert object_speech(Fake("AXButton", AXTitle="OK")) == "OK button"
    assert object_speech(Fake("AXCheckBox", AXTitle="Bluetooth", AXValue=0, AXEnabled=False)) == \
        "Bluetooth check box not checked unavailable"
    assert object_speech(Fake("AXTextField", AXDescription="Name", AXValue="")) == "Name edit blank"
    assert object_speech(Fake("AXTextField", subrole="AXSecureTextField", AXTitle="Password", AXValue="x")) == \
        "Password password edit"
    label = text("User name")
    assert object_speech(Fake("AXTextField", AXTitleUIElement=label, AXValue="vytas")) == "User name edit vytas"
    assert object_speech(Fake("AXHeading", [text("News")], AXValue=2)) == "News heading level 2"
    assert object_speech(Fake("AXGroup", subrole="AXLandmarkNavigation")) == "navigation landmark"


def test_translations_from_nvda():
    assert "lt" in i18n.available_languages() and "pt_BR" in i18n.available_languages()
    assert i18n.resolve("lt-LT") == "lt" and i18n.resolve("pt-BR") == "pt_BR" and i18n.resolve("xx") == "en"
    i18n.set_language("de")
    assert object_speech(Fake("AXCheckBox", AXTitle="WLAN", AXValue=1)) == "WLAN Kontrollfeld aktiviert"
    assert i18n.ngettext("with %s item", "with %s items", 3) % 3 == "mit 3 Elementen"
    i18n.set_language("lt")
    assert i18n._("check box") == "žymimasis langelis"


def test_symbols():
    assert symbols.process("Hello, world!", "all", "en") == "Hello comma, world bang!"
    assert symbols.process("Hello, world!", "none", "en") == "Hello, world!"
    assert symbols.character(" ", "en") == "space"
    assert symbols.character("$", "en") == "dollar"


def page():
    items = [Fake("AXGroup", [text("Home")]), Fake("AXGroup", [text("News")])]
    nav = Fake("AXGroup", [Fake("AXList", [Fake("AXLink", [text(t)]) for t in ("Home", "News")])],
               subrole="AXLandmarkNavigation")
    return Fake("AXWebArea", [
        Fake("AXHeading", [text("Welcome")], AXValue=1),
        text("First paragraph."),
        nav,
        Fake("AXTextField", AXDescription="Search", AXValue=""),
        Fake("AXButton", AXTitle="Go"),
        Fake("AXHeading", [text("End")], AXValue=2),
    ], AXTitle="Test page")


def test_browse_lines_and_quick_navigation():
    root = page()
    buffer = Buffer(root)
    assert [l.text for l in buffer.lines] == [
        "heading level 1 Welcome", "First paragraph.", "link Home", "link News",
        "Search edit blank", "Go button", "heading level 2 End"]
    assert buffer.next_line() == "First paragraph."
    assert buffer.next_line() == "navigation landmark list with 2 items link Home"
    assert buffer.next_line() == "link News"
    assert buffer.next_line() == "out of list out of navigation landmark Search edit blank"
    assert buffer.quick_nav("h", True) == "heading level 2 End"
    assert buffer.quick_nav("h", True) == "no next heading"
    assert buffer.quick_nav("1", False) == "heading level 1 Welcome"
    assert buffer.quick_nav("k", True).endswith("link Home")
    assert buffer.quick_nav("e", True).endswith("Search edit blank")
    assert buffer.quick_nav("b", True) == "Go button"
    assert buffer.next_line() == "heading level 2 End"
    assert buffer.next_line() == "Bottom"


def test_browse_characters_and_words():
    buffer = Buffer(Fake("AXWebArea", [text("ab cd"), text("ef")]))
    assert buffer.char() == "a"
    assert buffer.next_char() == "b"
    assert buffer.next_word() == "cd"
    assert buffer.next_word() == "ef"
    assert buffer.previous_word() == "cd"
    assert buffer.previous_char() == " "


def test_reader_browse_mode_keys_and_focus_mode():
    root = page()
    r, speech = reader()
    r.focus_changed(root)
    assert r.browse_mode and speech.spoken[-1] == "Test page"
    assert r.handle_key("downArrow") and speech.spoken[-1] == "First paragraph."
    assert r.handle_key("h") and speech.spoken[-1] == "heading level 2 End"
    assert r.handle_key("shift+h") and speech.spoken[-1] == "heading level 1 Welcome"
    assert r.handle_key("z")                      # letters do not type into the page
    assert not r.handle_key("tab")                # Tab still moves focus
    assert not r.handle_key("command+l")          # app shortcuts reach the app
    field = root.attrs["AXChildren"][3]
    r.focus_changed(field)                        # Tab landed on the edit field
    assert r.focus_mode and speech.spoken[-2:] == ["Focus mode", "Search edit blank"]
    assert not r.handle_key("downArrow")          # keys go to the field now
    assert r.handle_key("escape") and speech.spoken[-1] == "Browse mode" and r.browse_mode
    assert r.handle_key("b") and speech.spoken[-1] == "Go button"
    assert r.handle_key("enter") and root.attrs["AXChildren"][4].pressed == 1
    assert r.handle_key("nvda+space") and r.focus_mode
    assert r.handle_key("nvda+space") and r.browse_mode


def test_say_all_moves_the_caret():
    root = page()
    r, speech = reader()
    r.focus_changed(root)
    r.handle_key("nvda+downArrow")
    assert speech.spoken[-1] == "heading level 2 End"
    assert r.buffer.index == len(r.buffer.lines) - 1


def test_caret_reading_in_fields():
    t = "hello world\nsecond line"
    assert caret_speech(t, (0, 0), (1, 0), "rightArrow") == "e"
    assert caret_speech(t, (0, 0), (6, 0), "option+rightArrow") == "world"
    assert caret_speech(t, (0, 0), (12, 0), "downArrow") == "second line"
    assert caret_speech(t, (0, 0), (0, 5), "shift+option+rightArrow") == "selected hello"
    assert caret_speech(t, (0, 5), (5, 0), "rightArrow") == "selection removed"
    assert caret_speech("helo", (4, 0), (3, 0), "backspace", old_text="hello") == "l"
    r, speech = reader()
    field = Fake("AXTextField", AXDescription="Name", AXValue="abc")
    field.range = (0, 0)
    r.focus_changed(field)
    field.range = (1, 0)
    r.handle_key("rightArrow")
    r.selection_changed(field)
    assert speech.spoken[-1] == "b"


def test_typed_characters_and_toggles():
    r, speech = reader()
    r.focus_changed(Fake("AXTextField", AXDescription="Name", AXValue=""))
    assert not r.handle_key("shift+a", "A") and speech.spoken[-1] == "A"
    r.handle_key("space", " ")
    assert speech.spoken[-1] == "space"
    r.handle_key("nvda+2")
    assert speech.spoken[-1] == "Speak typed characters off"
    r.handle_key("b", "b")
    assert speech.spoken[-1] == "Speak typed characters off"
    r.handle_key("nvda+p")
    assert speech.spoken[-1] == "Symbol level most"


def test_object_navigation():
    a, b, c = Fake("AXButton", AXTitle="A"), Fake("AXButton", AXTitle="B"), Fake("AXButton", AXTitle="C")
    Fake("AXWindow", [a, b, c], AXTitle="Main")
    r, speech = reader()
    r.focus_changed(b)
    r.handle_key("nvda+shift+rightArrow")
    assert speech.spoken[-1] == "C button"
    r.handle_key("nvda+shift+rightArrow")
    assert speech.spoken[-1] == "No next"
    r.handle_key("nvda+shift+upArrow")
    assert speech.spoken[-1] == "Main window"
    r.handle_key("nvda+shift+downArrow")
    assert speech.spoken[-1] == "A button"
    r.handle_key("nvda+enter")
    assert a.pressed == 1


def test_gesture_names():
    assert gesture_name(48, CONTROL | OPTION) == "nvda+tab"
    assert gesture_name(126, CONTROL | OPTION | SHIFT) == "nvda+shift+upArrow"
    assert gesture_name(17, COMMAND) == "command+t"
    assert gesture_name(125, 0) == "downArrow"
    assert gesture_name(999, 0) is None
