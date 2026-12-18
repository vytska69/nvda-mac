"""Tests that run anywhere: presentation, translations, symbols, browse mode, caret reading and
commands, on fake elements."""
import copy

import pytest

from nvdamac import config, i18n, symbols
from nvdamac.browsemode import Buffer, flatten, line_speech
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

    def set(self, attribute, value):
        self.attrs[attribute] = value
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
    assert [line_speech(l) for l in buffer.lines] == [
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


def test_inline_links_share_a_line():
    para = Fake("AXGroup", [text("Read"), Fake("AXLink", [text("the docs")]), text("first.")])
    buffer = Buffer(Fake("AXWebArea", [para, Fake("AXLink", [text("Next")])]))
    assert [l.text for l in buffer.lines] == ["Read the docs first.", "Next"]
    assert buffer.line() == "Read link the docs first."
    assert buffer.quick_nav("k", True) == "link the docs"
    assert buffer.char() == "t"
    assert buffer.quick_nav("k", True) == "link Next"


def table_page():
    def row(*cells):
        return Fake("AXRow", [Fake("AXCell", [text(c)]) for c in cells])
    table = Fake("AXTable", [row("Name", "Age"), row("Ann", "30"), row("Bob", "41")])
    table.attrs["AXRows"] = table.attrs["AXChildren"]
    table.attrs["AXColumns"] = [Fake("AXColumn"), Fake("AXColumn")]
    return Fake("AXWebArea", [text("Before"), table])


def test_tables():
    buffer = Buffer(table_page())
    assert buffer.table_move(0, 1) == "Not in a table cell"
    assert buffer.quick_nav("t", True) == "table with 3 rows and 2 columns Name"
    assert buffer.table_move(0, 1) == "column 2 Age"
    assert buffer.table_move(1, 0) == "row 2 30"
    assert buffer.table_move(0, 1) == "Edge of table"
    assert buffer.table_move(1, -1) == "column 1 Bob" or buffer.line() == "Bob"


def test_elements_and_find():
    buffer = Buffer(page())
    assert [e[0] for e in buffer.elements("heading")] == ["1 Welcome", "2 End"]
    assert [e[0] for e in buffer.elements("link")] == ["Home", "News"]
    assert buffer.find("news") == "navigation landmark list with 2 items link News"
    assert buffer.find("nothing here") is None
    assert buffer.find("welcome", forward=False) == "out of list out of navigation landmark heading level 1 Welcome"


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
    r.handle_key("nvda+a")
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


def test_elements_list_find_and_menu():
    r, speech = reader()
    r.focus_changed(page())
    assert r.handle_key("nvda+f7") and speech.spoken[-1] == "Elements List links Home 1 of 2"
    r.handle_key("downArrow")
    assert speech.spoken[-1] == "News 2 of 2"
    r.handle_key("tab")
    assert speech.spoken[-1] == "headings 1 Welcome 1 of 2"
    r.handle_key("e", "e")
    assert speech.spoken[-1] == "2 End 2 of 2"
    r.handle_key("enter")
    assert r.modal is None and speech.spoken[-1] == "heading level 2 End"
    r.handle_key("command+upArrow")
    r.handle_key("nvda+control+f")
    for ch in "home":
        r.handle_key(ch, ch)
    r.handle_key("enter")
    assert "link Home" in speech.spoken[-1] and r.last_find == "home"
    r.handle_key("nvda+f3")
    assert speech.spoken[-1] == "text home not found"      # quotes fall below punctuation level some
    r.handle_key("nvda+n")
    assert speech.spoken[-1] == "NVDA menu Preferences submenu p"
    r.handle_key("enter")
    assert speech.spoken[-1] == "Settings... s"
    r.handle_key("enter")
    assert speech.spoken[-1] == "NVDA Settings: General (normal configuration) dialog Categories list General 1 of 17"
    r.handle_key("downArrow")
    assert speech.spoken[-1] == "Speech 2 of 17"
    r.handle_key("tab")
    assert speech.spoken[-1] == "Synthesizer edit read only macOS"
    while not speech.spoken[-1].startswith("Punctuation"):
        r.handle_key("tab")
    assert speech.spoken[-1] == "Punctuation slash symbol level combo box some"
    r.handle_key("downArrow")
    assert speech.spoken[-1] == "most" and r.conf["speech"]["symbolLevel"] == "most"
    r.handle_key("escape")                    # Cancel: the change is undone
    assert r.modal is None and r.conf["speech"]["symbolLevel"] == "some"
    r.handle_key("nvda+n"); r.handle_key("t", "t")
    assert speech.spoken[-1] == "View log l"


def test_typed_words_and_character_description():
    r, speech = reader(keyboard={"speakTypedCharacters": False, "speakTypedWords": True})
    r.focus_changed(Fake("AXTextField", AXDescription="Name", AXValue=""))
    for ch in "hi":
        r.handle_key(ch, ch)
    r.handle_key("space", " ")
    assert speech.spoken[-1] == "hi"
    field = Fake("AXTextField", AXDescription="Name", AXValue="abc")
    field.range = (0, 0)
    r.focus_changed(field)
    r.handle_key("nvda+period")
    assert speech.spoken[-1] == "a"
    r.handle_key("nvda+period")
    assert speech.spoken[-1] == "Alfa"


def test_addon_gestures(tmp_path, monkeypatch):
    from nvdamac import addons
    monkeypatch.setenv("NVDAMAC_CONFIG_DIR", str(tmp_path))
    plugin_dir = tmp_path / "addons" / "hello" / "globalPlugins"
    plugin_dir.mkdir(parents=True)
    (plugin_dir / "hello.py").write_text(
        "import globalPluginHandler, ui\n"
        "class GlobalPlugin(globalPluginHandler.GlobalPlugin):\n"
        "    __gestures = {'kb:NVDA+shift+h': 'hello'}\n"
        "    def script_hello(self, gesture):\n"
        "        ui.message('Hello from an add-on')\n")
    r, speech = reader()
    assert len(addons.load(r)) == 1
    assert r.handle_key("nvda+shift+h") and speech.spoken[-1] == "Hello from an add-on"
    assert addons.gesture_name("kb:control+alt+x") == "control+option+x"


def test_mouse_and_announcements():
    r, speech = reader()
    r.mouse_moved(Fake("AXButton", AXTitle="Save"))
    r.mouse_moved(Fake("AXButton", AXTitle="Save"))
    assert speech.spoken == ["Save button"]
    r.announce("Download complete")
    assert speech.spoken[-1] == "Download complete"
    r.live_region_changed(Fake("AXGroup", [text("3 new messages")]))
    assert speech.spoken[-1] == "3 new messages"


def test_emoji_names_from_cldr():
    assert symbols.process("Hi 😀", "none", "en") == "Hi grinning face"
    assert "veidas" in symbols.process("😀", "none", "lt")
    assert symbols.process("Hello, add-on", "some", "en") == "Hello, add-on"   # NVDA's symbols win


def test_speech_dictionary(tmp_path, monkeypatch):
    from nvdamac import speechdict
    monkeypatch.setenv("NVDAMAC_CONFIG_DIR", str(tmp_path))
    (tmp_path / "speechDicts").mkdir()
    (tmp_path / "speechDicts" / "default.dic").write_text(
        "# NVDA format\nNVDA\tN V D A\t1\t2\ncolou?r\tkolor\t0\t1\n", encoding="utf-8")
    assert speechdict.process("NVDA likes colour, nvdax") == "N V D A likes kolor, nvdax"
    speech = LogSpeech(echo=False)
    speech.speak("Colour")
    assert speech.spoken[-1] == "kolor"


def test_review_cursor():
    r, speech = reader()
    r.focus_changed(Fake("AXTextArea", AXDescription="Notes", AXValue="one two\nthree four"))
    r.handle_key("nvda+shift+period")
    assert speech.spoken[-1] == "one two"
    r.handle_key("nvda+downArrow")
    assert speech.spoken[-1] == "three four"
    r.handle_key("nvda+control+rightArrow")
    assert speech.spoken[-1] == "four"
    r.handle_key("nvda+rightArrow")
    assert speech.spoken[-1] == "o"
    r.handle_key("nvda+upArrow")
    assert speech.spoken[-1] == "one two"
    r.handle_key("nvda+upArrow")
    assert speech.spoken[-1] == "Top"


def test_ocr_result_is_a_browse_document():
    r, speech = reader()
    r.focus_changed(Fake("AXImage", AXDescription="Scan"))
    r.ocr_recognize = lambda element: ["Invoice 42", "", "Total 10 EUR"]
    r.handle_key("nvda+r")
    assert speech.spoken[-1] == "Invoice 42" and r.browse_mode
    r.handle_key("downArrow")
    assert speech.spoken[-1] == "Total 10 EUR"
    r.handle_key("escape")
    assert r.buffer is None and speech.spoken[-1] == "Scan graphic"


def test_add_on_store_install(tmp_path, monkeypatch):
    import hashlib, io, json, zipfile
    from nvdamac import addonstore
    monkeypatch.setenv("NVDAMAC_CONFIG_DIR", str(tmp_path))
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        z.writestr("manifest.ini", "name = hello\n")
        z.writestr("globalPlugins/hello.py", "import globalPluginHandler, ui\n"
                   "class GlobalPlugin(globalPluginHandler.GlobalPlugin):\n"
                   "    __gestures = {'kb:NVDA+shift+z': 'hi'}\n"
                   "    def script_hi(self, g):\n        ui.message('hi there')\n")
    blob = data.getvalue()
    listing = [{"addonId": "hello", "displayName": "Hello", "addonVersionName": "1.0", "publisher": "me",
                "description": "Says hi", "URL": "https://example.invalid/hello.nvda-addon",
                "sha256": hashlib.sha256(blob).hexdigest()}]
    opener = lambda url: json.dumps(listing).encode() if url.endswith(".json") else blob  # noqa: E731
    assert addonstore.fetch("lt", opener)[0]["displayName"] == "Hello"
    assert addonstore.install(listing[0], opener) == "hello"
    r, speech = reader()
    from nvdamac import addons
    addons.load(r)
    assert r.handle_key("nvda+shift+z") and speech.spoken[-1] == "hi there"
    bad = dict(listing[0], sha256="00")
    with pytest.raises(ValueError):
        addonstore.install(bad, opener)


def test_app_modules(tmp_path, monkeypatch):
    from nvdamac import addons
    monkeypatch.setenv("NVDAMAC_CONFIG_DIR", str(tmp_path))
    d = tmp_path / "addons" / "mail" / "appModules"
    d.mkdir(parents=True)
    (d / "mail.py").write_text("import appModuleHandler, ui\n"
                               "class AppModule(appModuleHandler.AppModule):\n"
                               "    __gestures = {'kb:NVDA+shift+x': 'x'}\n"
                               "    def script_x(self, g):\n        ui.message('in Mail')\n")
    r, speech = reader()
    addons.load(r)
    r.app_activated(None, "Safari", "Safari")
    assert not r.handle_key("nvda+shift+x")
    r.app_activated(None, "Mail", "Mail")
    assert r.handle_key("nvda+shift+x") and speech.spoken[-1] == "in Mail"


def test_profiles_and_gestures_ini(tmp_path, monkeypatch):
    monkeypatch.setenv("NVDAMAC_CONFIG_DIR", str(tmp_path))
    config.save_profile("safari", {"speech": {"symbolLevel": "all"}})
    (tmp_path / "gestures.ini").write_text("[commands]\nreport_time = nvda+shift+t\nquit = none\n")
    r, speech = reader()
    r.base_conf["profileTriggers"] = {"safari": "safari"}
    r.app_activated(None, "Safari", "Safari")
    assert r.conf["speech"]["symbolLevel"] == "all" and speech.symbol_level == "all"
    r.app_activated(None, "Mail", "Mail")
    assert r.conf["speech"]["symbolLevel"] == "some"
    r._apply_user_gestures()
    assert r.gestures.get("nvda+shift+t") == "report_time" and "nvda+f12" not in r.gestures
    assert "nvda+q" not in r.gestures
    assert config.diff({"a": {"b": 1, "c": 2}}, {"a": {"b": 1, "c": 3}}) == {"a": {"c": 3}}


def test_input_help_sleep_and_command_keys():
    r, speech = reader()
    r.app_activated(None, "TextEdit", "TextEdit")
    r.handle_key("nvda+1")
    assert speech.spoken[-1].startswith("input help on")
    assert r.handle_key("nvda+t") and speech.spoken[-1] == "nvda t report title"
    r.handle_key("nvda+1")
    assert speech.spoken[-1] == "input help off"
    r.handle_key("nvda+shift+z")
    assert speech.spoken[-1] == "Sleep mode on"
    r.focus_changed(Fake("AXButton", AXTitle="Hidden"))
    assert not r.handle_key("nvda+t") and speech.spoken[-1] == "Sleep mode on"
    r.handle_key("nvda+shift+z")
    assert speech.spoken[-1] == "Sleep mode off"
    r.handle_key("nvda+4")
    r.handle_key("command+s")
    assert speech.spoken[-1] == "command s"


def test_formatting_clipboard_battery_review_modes():
    r, speech = reader()
    field = Fake("AXTextField", AXDescription="Doc", AXValue="hello")
    field.formatting = lambda: {"font": "Helvetica", "size": 12.0, "bold": True, "italic": False, "underline": True}
    r.focus_changed(field)
    r.handle_key("nvda+f")
    assert speech.spoken[-1] == "Helvetica 12 pt bold underlined"
    r.clipboard_text = lambda: "copied text"
    r.handle_key("nvda+c")
    assert speech.spoken[-1] == "copied text"
    r.clipboard_text = lambda: None
    r.handle_key("nvda+c")
    assert speech.spoken[-1] == "There is no text on the clipboard"
    r.battery_status = lambda: (80, True)
    r.handle_key("nvda+shift+b")
    assert speech.spoken[-1] == "80 percent Plugged in"
    window = Fake("AXWindow", [Fake("AXGroup", [text("Status: ready")]), field], AXTitle="Editor")
    field.attrs["AXWindow"] = window
    r.handle_key("nvda+pageUp")
    r.handle_key("nvda+pageUp")
    assert speech.spoken[-1] == "Screen review"
    r.handle_key("nvda+shift+period")
    assert speech.spoken[-1] == "Status: ready"
    r.handle_key("nvda+downArrow")
    assert speech.spoken[-1] == "hello"


def test_braille_keys():
    from nvdamac import braille
    assert braille.decode(0x20000000 | braille.CMD_FWINRT) == (braille.BLK_BASIC, braille.CMD_FWINRT)
    assert braille.decode(0x20000000 | (braille.BLK_ROUTE << 16) | 5) == (braille.BLK_ROUTE, 5)
    assert braille.decode(0x41) == (-1, 0)

    class FakeDisplay:
        offset = 0
        shown = []

        def show(self, text):
            self.shown.append(text)

        def source_index(self, cell):
            return self.offset + cell
    r, speech = reader()
    r.braille = FakeDisplay()
    root = page()
    r.focus_changed(root)
    r.braille_key(braille.BLK_BASIC, braille.CMD_LNDN)
    assert speech.spoken[-1] == "First paragraph." and r.braille.shown[-1] == "First paragraph."
    r.handle_key("b")
    r.braille_key(braille.BLK_ROUTE, 0)
    assert root.attrs["AXChildren"][4].pressed == 1


def test_gestures_ini_remaps(tmp_path, monkeypatch):
    monkeypatch.setenv("NVDAMAC_CONFIG_DIR", str(tmp_path))
    (tmp_path / "gestures.ini").write_text("[commands]\nreport_time = kb:NVDA+shift+t\n")
    from nvdamac.core import ScreenReader
    from nvdamac.speech import LogSpeech
    reader = ScreenReader(LogSpeech())
    assert reader.gestures.get("nvda+shift+t") == "report_time"
    assert "nvda+f12" not in reader.gestures


def test_nv_speech_player_renders_speech(tmp_path, monkeypatch):
    import ctypes
    import shutil
    import pytest
    from nvdamac.espeak import find_library
    if not (find_library() or ctypes.util.find_library("espeak-ng")) or not (shutil.which("c++") or shutil.which("clang++")):
        pytest.skip("needs eSpeak NG and a C++ compiler")
    monkeypatch.setenv("NVDAMAC_CONFIG_DIR", str(tmp_path))
    import nvdamac.speechplayer as sp
    from nvdamac.speechplayer import SpeechPlayerSpeech
    monkeypatch.setattr(sp, "_main", lambda func: func())      # no run loop in tests
    s = SpeechPlayerSpeech(output=False)
    started = []
    s.speak("Hello world.", started=lambda: started.append(True))
    buf = (ctypes.c_short * 512)()
    total = 0
    while (n := s._render(512, ctypes.addressof(buf))) > 0:
        total += n
    assert total > 16000 * 0.3 and started == [True]
    assert [name for name, _ in SpeechPlayerSpeech.voices()] == ["Adam", "Benjamin", "Caleb", "David"]


def test_liblouis_contracted_braille_and_routing_positions():
    import pytest
    from nvdamac import braille, louis
    if louis.get() is None:
        pytest.skip("needs liblouis")
    assert louis.default_table("lt") == "lt-6dot.utb" and louis.resolve("lt.ctb", "en") == "lt-8dot.utb"
    cells, positions = braille.translate("en-ueb-g2.ctb", "the knowledge")
    assert cells == "\u282e\u2800\u2805" and positions == [0, 3, 4]
    assert braille.translate(None, "abc") == ("abc", [0, 1, 2])


def test_addon_events_overlays_and_control_types(tmp_path, monkeypatch):
    from nvdamac import addons
    monkeypatch.setenv("NVDAMAC_CONFIG_DIR", str(tmp_path))
    plugin_dir = tmp_path / "addons" / "events" / "globalPlugins"
    plugin_dir.mkdir(parents=True)
    (plugin_dir / "events.py").write_text(
        "import globalPluginHandler, ui, controlTypes, api, scriptHandler\n"
        "from NVDAObjects import NVDAObject\n"
        "class Loud(NVDAObject):\n"
        "    @scriptHandler.script(gesture='kb:NVDA+shift+l')\n"
        "    def script_loud(self, gesture):\n"
        "        ui.message('LOUD ' + self.name)\n"
        "class GlobalPlugin(globalPluginHandler.GlobalPlugin):\n"
        "    def chooseNVDAObjectOverlayClasses(self, obj, clsList):\n"
        "        if obj.role == controlTypes.Role.BUTTON:\n"
        "            clsList.insert(0, Loud)\n"
        "    def event_gainFocus(self, obj, nextHandler):\n"
        "        if obj.role == controlTypes.Role.CHECKBOX and controlTypes.State.CHECKED in obj.states:\n"
        "            ui.message('ticked')\n"
        "            return\n"
        "        nextHandler()\n")
    r, speech = reader()
    addons.load(r)
    import controlTypes
    assert controlTypes.Role.BUTTON.displayString == "button" and controlTypes.ROLE_LINK == controlTypes.Role.LINK
    r.focus_changed(Fake("AXCheckBox", AXTitle="Wi-Fi", AXValue=1))
    assert speech.spoken[-1] == "ticked"
    r.focus_changed(Fake("AXButton", AXTitle="Save"))
    assert speech.spoken[-1] == "Save button"
    assert r.handle_key("nvda+shift+l") and speech.spoken[-1] == "LOUD Save"
    r.focus_changed(Fake("AXLink", AXTitle="Home"))
    assert not r.handle_key("nvda+shift+l") or speech.spoken[-1] != "LOUD Home"
    import api
    assert api.getFocusObject().role == controlTypes.Role.LINK and api.getFocusObject().name == "Home"


def test_speech_listeners_and_log_view():
    import logging
    from nvdamac.viewer import log_ring
    r, speech = reader()
    heard = []
    r.speech_listeners.append(heard.append)
    r.focus_changed(Fake("AXButton", AXTitle="OK"))
    assert heard[-1] == "OK button"
    logging.getLogger("nvdamac.test").addHandler(log_ring)
    logging.getLogger("nvdamac.test").warning("something broke")
    r.cmd_view_log()
    assert r.virtual_document and any("something broke" in line for line in r.buffer.text.splitlines())


def test_addon_store_updates_and_disable(tmp_path, monkeypatch):
    from nvdamac import addons, addonstore
    monkeypatch.setenv("NVDAMAC_CONFIG_DIR", str(tmp_path))
    folder = tmp_path / "addons" / "clock"
    (folder / "globalPlugins").mkdir(parents=True)
    (folder / "manifest.ini").write_text('name = clock\nsummary = "Clock"\nversion = 1.2.0\ndescription = "Tells the time"\n')
    (folder / "globalPlugins" / "clock.py").write_text(
        "import globalPluginHandler, ui\n"
        "class GlobalPlugin(globalPluginHandler.GlobalPlugin):\n"
        "    __gestures = {'kb:NVDA+shift+c': 'tick'}\n"
        "    def script_tick(self, gesture):\n"
        "        ui.message('tick')\n")
    store = [{"addonId": "clock", "displayName": "Clock", "addonVersionName": "1.10.0"},
             {"addonId": "other", "displayName": "Other", "addonVersionName": "1.0"}]
    assert addonstore.updates(store) == [store[0]]
    assert addonstore.status(store[0]) == "Update Available" and addonstore.status(store[1]) == "Available"
    r, speech = reader()
    modal = addonstore.Installed(speech.speak, r, "en", run_async=lambda work, then: then(work()))
    assert speech.spoken[-1] == "Installed add-ons Clock 1.2.0 Enabled"
    modal.handle("d", "d")
    assert addons.is_disabled("clock") and speech.spoken[-1] == "Disabled, pending restart"
    assert addons.load(r) == []
    modal.handle("d", "d")
    assert len(addons.load(r)) == 1 and len(addons.load(r)) == 0       # loaded once only


def test_braille_input_back_translates_typed_cells():
    import pytest
    from nvdamac import braille, louis
    if louis.get() is None:
        pytest.skip("needs liblouis")
    r, speech = reader()
    typed, keys = [], []
    r.type_text, r.send_key = typed.append, keys.append
    r.conf["braille"]["inputTable"] = "en-ueb-g1.ctb"
    for dots in (0x07, 0x01, 0x1E):              # l a t (dots 123, 1, 2345) on an uncontracted table
        r.braille_key(braille.BLK_PASSDOTS, dots)
    r.braille_key(braille.BLK_PASSDOTS, braille.DOT_SPACE)
    assert "".join(typed) == "lat "
    r.conf["braille"]["inputTable"] = "en-ueb-g2.ctb"
    typed.clear()
    r.braille_key(braille.BLK_PASSDOTS, 0x2E)     # dots 2346: "the" in grade 2
    assert typed == []
    r.braille_key(braille.BLK_PASSDOTS, braille.DOT_SPACE)
    assert "".join(typed) == "the "
    r.braille_key(braille.BLK_PASSDOTS, 0x80)     # dot 8: Enter
    assert keys == ["enter"]


def test_parse_gesture_for_sending_keys():
    from nvdamac.keyboard import CONTROL, OPTION, SHIFT, COMMAND, parse_gesture
    assert parse_gesture("enter") == (36, 0)
    assert parse_gesture("kb:NVDA+shift+tab") == (48, CONTROL | OPTION | SHIFT)
    assert parse_gesture("kb:windows+c") == (8, COMMAND)
    assert parse_gesture("kb:applications") is None


def test_page_changes_update_browse_mode_and_keep_the_caret():
    r, speech = reader()
    root = page()
    r.focus_changed(root)
    for _ in range(3):
        r.handle_key("downArrow")
    assert speech.spoken[-1] == "link News"
    # A script inserts a paragraph at the top of the page.
    new = text("Breaking news")
    new.attrs["AXParent"] = root
    root.attrs["AXChildren"].insert(0, new)
    r.content_changed(new)
    assert r.buffer.lines[0].text == "Breaking news"
    r.handle_key("upArrow")
    assert speech.spoken[-1] == "link Home"          # still next to News, not one line off


def test_table_headers_are_reported_when_moving():
    root = table_page()
    table = root.attrs["AXChildren"][1]
    header_row = table.attrs["AXRows"][0]
    table.attrs["AXColumnHeaderUIElements"] = header_row.attrs["AXChildren"]
    table.attrs["AXRowHeaderUIElements"] = [row.attrs["AXChildren"][0] for row in table.attrs["AXRows"]]
    buffer = Buffer(root)
    buffer.quick_nav("t", True)
    buffer.table_move(1, 0)                              # Ann
    assert buffer.table_move(0, 1) == "Age column 2 30"
    assert buffer.table_move(1, 0) == "Bob row 3 41"


def test_input_gestures_dialog_rebinds_and_saves(tmp_path, monkeypatch):
    monkeypatch.setenv("NVDAMAC_CONFIG_DIR", str(tmp_path))
    from nvdamac import config
    from nvdamac.modes import InputGestures
    r, speech = reader()
    r.modal = InputGestures(r.say, r)
    assert speech.spoken[-1].startswith("Input Gestures ")
    r.handle_key("r", "r")
    while not speech.spoken[-1].startswith("report time"):
        r.handle_key("downArrow")
    r.handle_key("enter")
    assert speech.spoken[-1] == "Enter input gesture:"
    r.handle_key("nvda+shift+t", "t")
    assert "nvda shift t" in speech.spoken[-1] and r.gestures["nvda+shift+t"] == "report_time"
    assert "kb:NVDA+shift+t" in config.gestures_path().read_text()
    r.handle_key("escape")
    assert r.modal is None
    r2, speech2 = reader()
    assert r2.gestures.get("nvda+shift+t") == "report_time"


def test_commands_quick_reference_and_about():
    r, speech = reader()
    r.cmd_commands_quick_reference()
    assert r.virtual_document and "report time: NVDA + f12" in r.buffer.text
    r.cmd_about()
    assert r.buffer.text.startswith("NVDA for Mac ")


def test_macos_places_menu_bar_status_menus_dock_notifications():
    apple = Fake("AXMenuBarItem", AXTitle="Apple")
    app = Fake("AXApplication", AXMenuBar=Fake("AXMenuBar", [apple, Fake("AXMenuBarItem", AXTitle="Safari")]))
    wifi = Fake("AXMenuBarItem", AXDescription="Wi-Fi")
    clock = Fake("AXMenuBarItem", AXDescription="Clock", AXIdentifier="com.apple.menuextra.clock")
    control = Fake("AXApplication", AXExtrasMenuBar=Fake("AXMenuBar", [wifi, clock]))
    mail = Fake("AXDockItem", AXTitle="Mail", AXStatusLabel="3", AXIsApplicationRunning=True)
    dock = Fake("AXApplication", [Fake("AXList", [Fake("AXDockItem", AXTitle="Finder"), mail])])
    banner = Fake("AXWindow", [Fake("AXStaticText", AXValue="Messages"), Fake("AXStaticText", AXValue="Ann: hi")])
    center = Fake("AXApplication", AXWindows=[banner])

    class System:
        def frontmost(self): return app
        def all_apps(self): return [app, control]
        def dock(self): return dock
        def notification_center(self): return center
        def control_center(self): return control

    r, speech = reader()
    r.system = System()
    r.handle_key("nvda+command+m")
    assert apple.pressed == 1 and speech.spoken[-1] == "Apple menu"
    r.handle_key("nvda+command+e")
    assert speech.spoken[-1].startswith("Status menus ")
    r.handle_key("c", "c")
    r.handle_key("enter")
    assert clock.pressed == 1 and r.modal is None
    r.handle_key("nvda+d")
    r.handle_key("downArrow")
    assert speech.spoken[-1] == "Mail 3 running 2 of 2"
    r.handle_key("enter")
    assert mail.pressed == 1
    r.handle_key("nvda+command+n")
    assert r.virtual_document and "Ann: hi" in r.buffer.text
    r.notification_banner(banner)
    assert speech.spoken[-1] == "Messages Ann: hi"


def test_arrows_go_to_an_open_menu_over_browse_mode():
    r, speech = reader()
    r.focus_changed(page())
    assert r.handle_key("downArrow")                    # browse mode reads the page
    r.menu_opened(None)
    assert not r.handle_key("downArrow")                # the menu gets the arrow
    r.menu_closed(None)
    assert r.handle_key("downArrow")


def test_caps_lock_mapping_keeps_the_users_own_mappings():
    from nvdamac.capslock import parse_mappings, mapping_json, CAPS_LOCK_USAGE, F18_USAGE
    out = ("(\n        {\n        HIDKeyboardModifierMappingDst = 30064771300;\n"
           "        HIDKeyboardModifierMappingSrc = 30064771299;\n    }\n)")
    assert parse_mappings(out) == [(30064771299, 30064771300)]
    assert parse_mappings("(null)") == []
    assert str(CAPS_LOCK_USAGE) in mapping_json([(CAPS_LOCK_USAGE, F18_USAGE)])


def test_desktop_like_voiceover():
    icons = [Fake("AXImage", AXTitle="Report.pdf"), Fake("AXImage", AXTitle="Photos")]
    group = Fake("AXGroup", icons)
    finder = Fake("AXApplication", [Fake("AXScrollArea", [group], AXDescription="desktop")])
    activated = []

    class System:
        def activate(self, bundle_id): activated.append(bundle_id)
        def finder(self): return finder

    r, speech = reader()
    r.system = System()
    r.handle_key("nvda+shift+d")
    assert activated == ["com.apple.finder"] and speech.spoken[-1] == "Desktop Report dot pdf 1 of 2"
    assert group.attrs.get("AXFocused") is True


def test_terminal_output_inaccessible_windows_and_ocr_clicks():
    import time as _t
    r, speech = reader()
    r.app_name = "terminal"
    term = Fake("AXTextArea", AXValue="$ ", AXEditable=True)
    r.focus_changed(term)
    r.value_changed(term)
    term.attrs["AXValue"] = "$ ls"
    r._last_key_time = _t.monotonic()
    count = len(speech.spoken)
    r.value_changed(term)
    assert len(speech.spoken) == count               # the typed echo is not read twice
    term.attrs["AXValue"] = "$ ls\nfile1  file2\n$ "
    r._last_key_time = 0.0
    r.value_changed(term)
    assert speech.spoken[-1] == "file1 file2 $"
    # A window that shows nothing to screen readers is read with OCR, and Enter clicks the text.
    from nvdamac.ocr import OcrLine
    clicks = []
    r.mouse_click = lambda x, y, right=False: clicks.append((x, y))
    r.ocr_recognize = lambda element: [OcrLine("Start game", lambda s, n: (100 + s, 50)), OcrLine("Quit")]
    r.app_name = "somegame"
    r.check_accessible(Fake("AXWindow", [Fake("AXGroup")]))
    assert not any("shows nothing" in t for t in speech.spoken[-3:])     # off by default, as NVDA
    r.conf["ocr"]["autoRecognizeInaccessible"] = True
    r.check_accessible(Fake("AXWindow", [Fake("AXGroup")]))
    assert any("shows nothing to screen readers" in t for t in speech.spoken[-3:]) and r.virtual_document
    r.handle_key("rightArrow"); r.handle_key("rightArrow"); r.handle_key("rightArrow")
    r.handle_key("rightArrow"); r.handle_key("rightArrow"); r.handle_key("rightArrow")
    r.handle_key("enter")
    assert clicks == [(106, 50)] and not r.virtual_document
    r.check_accessible(Fake("AXWindow", [Fake("AXButton", AXTitle="OK")]))     # warned once per app only


def test_more_nvda_global_commands():
    r, speech = reader()
    r.handle_key("nvda+s")
    assert speech.spoken[-1] == "Speech mode beeps" and r.speech_mode == "beeps"
    r.handle_key("nvda+s"); r.handle_key("nvda+s")
    assert r.speech_mode == "talk" and speech.spoken[-1] == "Speech mode talk"
    r.focus_changed(Fake("AXButton", AXTitle="Send"))
    clip = []
    r.set_clipboard = clip.append
    r.handle_key("nvda+x")
    assert speech.spoken[-1] == "Send button"
    r.handle_key("nvda+x")
    assert clip == ["Send button"]
    r.handle_key("nvda+f2")
    assert not r.handle_key("nvda+t")                        # passed through to the app once
    field = Fake("AXTextField", AXValue="hello world", AXSelectedText="world")
    r.focus_changed(field)
    r.handle_key("nvda+shift+s")
    assert speech.spoken[-1] == "selected world"
    r.handle_key("nvda+end")
    assert speech.spoken[-1] == "d"
    r.handle_key("nvda+home")
    assert speech.spoken[-1] == "h"
    r.handle_key("nvda+f9"); r.handle_key("nvda+control+rightArrow"); r.handle_key("nvda+f10")
    assert clip[-1] == "hello w"
    status = Fake("AXGroup", [Fake("AXStaticText", AXValue="3 items, 20 GB available")], subrole="AXApplicationStatus")
    window = Fake("AXWindow", [Fake("AXGroup", [status])])
    button = Fake("AXButton", AXTitle="OK", AXWindow=window)
    r.focus_changed(button)
    r.handle_key("nvda+shift+end")
    assert speech.spoken[-1] == "3 items, 20 GB available"
    link = Fake("AXLink", [text("Docs")], AXURL="https://example.org/docs")
    r.focus_changed(link)
    r.handle_key("nvda+k")
    assert speech.spoken[-1].startswith("https")
    r.handle_key("nvda+control+shift+upArrow")
    assert speech.spoken[-1] == "Rate 55"
    r.handle_key("nvda+5")
    assert speech.spoken[-1] == "report dynamic content changes off"
    r.announce("hidden")
    assert speech.spoken[-1] != "hidden"


def test_actions_menu_with_custom_actions():
    r, speech = reader()
    done = []
    mail = Fake("AXCell", [text("Invoice from Ann")])
    mail.actions = lambda: ["AXPress", "Name:Archive\nTarget:0x0\nSelector:(null)"]
    mail.action_description = lambda a: "press" if a == "AXPress" else a[5:].split("\n")[0]
    mail.perform = lambda a="AXPress": done.append(a)
    r.focus_changed(mail)
    r.handle_key("nvda+command+space")
    assert speech.spoken[-1] == "Actions press 1 of 2"
    r.handle_key("downArrow"); r.handle_key("enter")
    assert done and done[0].startswith("Name:Archive")


def test_browse_paragraphs_containers_selection_and_copy():
    r, speech = reader()
    root = Fake("AXWebArea", [
        Fake("AXList", [Fake("AXLink", [text(t)]) for t in ("Home", "News", "Contact")]),
        Fake("AXGroup", [text("Welcome to our small shop of things.")]),
        Fake("AXGroup", [Fake("AXLink", [text("More")])]),
        Fake("AXGroup", [text("Opening hours are nine to five.")]),
    ])
    r.focus_changed(root)
    r.handle_key("p")
    assert speech.spoken[-1].endswith("Welcome to our small shop of things.")
    r.handle_key("n")
    assert speech.spoken[-1] == "Opening hours are nine to five."
    r.browse_top()
    r.handle_key("comma")
    assert "Welcome" in speech.spoken[-1]                  # past the end of the list of links
    r.handle_key("shift+comma")
    assert speech.spoken[-1] == "No previous" or "Home" in speech.spoken[-1]
    r.browse_top(); r.handle_key("downArrow"); r.handle_key("downArrow"); r.handle_key("downArrow")
    clip = []
    r.set_clipboard = clip.append
    r.handle_key("shift+rightArrow"); r.handle_key("option+shift+rightArrow")
    r.handle_key("command+c")
    assert [c.strip() for c in clip] == ["Welcome"] and speech.spoken[-1] == "Copied to clipboard"
    r.handle_key("rightArrow")
    r.handle_key("command+c")
    assert speech.spoken[-1] == "No selection"
    r.handle_key("nvda+shift+space")
    assert speech.spoken[-1] == "Single letter navigation off"
    assert r.handle_key("h") and speech.spoken[-1] == "Single letter navigation off"


def test_document_formatting_settings():
    from nvdamac.presentation import formatting_speech
    r, speech = reader()
    root = Fake("AXWebArea", [Fake("AXHeading", [text("Title")], AXValue=1),
                              Fake("AXList", [Fake("AXLink", [text("Home")])])])
    r.focus_changed(root)
    r.browse_top()
    r.conf["documentFormatting"]["reportHeadings"] = False
    r.conf["documentFormatting"]["reportLists"] = False
    r.conf["documentFormatting"]["reportLinks"] = False
    r.handle_key("upArrow"); r.handle_key("downArrow")
    assert speech.spoken[-1] == "Home"
    r.handle_key("upArrow")
    assert speech.spoken[-1] == "Title"
    old = {"font": "Helvetica", "size": 12.0, "bold": False, "misspelled": False}
    new = {"font": "Helvetica", "size": 12.0, "bold": True, "misspelled": True, "color": (250, 0, 0)}
    settings = {"reportFontAttributes": True, "reportSpellingErrors": True}
    assert formatting_speech(new, old, settings) == "bold spelling error"
    assert formatting_speech(new, None, {}, everything=True) == "Helvetica 12 pt bold red spelling error"
    r.cmd_toggle_cldr()
    assert speech.spoken[-1] == "report CLDR characters off"
    r.cmd_toggle_cldr()


def test_dictionary_and_symbol_editors(tmp_path, monkeypatch):
    monkeypatch.setenv("NVDAMAC_CONFIG_DIR", str(tmp_path))
    from nvdamac import speechdict, symbols
    from nvdamac.modes import DictionaryEditor, SymbolEditor
    r, speech = reader()
    r.modal = DictionaryEditor(r.say, r.speech.speak_character)
    assert speech.spoken[-1].endswith("Add")
    r.handle_key("enter")
    for c in "NVDA":
        r.handle_key(c.lower(), c)
    r.handle_key("enter")
    for c in "en vee dee a":
        r.handle_key("space" if c == " " else c, c)
    r.handle_key("enter")
    assert speechdict.process("I use NVDA") == "I use en vee dee a"
    r.handle_key("escape")
    r.modal = SymbolEditor(r.say, r.speech.speak_character, "en")
    r.handle_key("at", "@")
    assert speech.spoken[-1] == "at at Level some"
    r.handle_key("enter")
    for _ in range(2):
        r.handle_key("backspace")
    for c in "strudel":
        r.handle_key(c, c)
    r.handle_key("enter")
    assert symbols.process("a@b", "some", "en") == "a strudel b"
    assert "strudel" in (tmp_path / "symbols-en.dic").read_text()
    r.handle_key("escape")
    symbols.processor.cache_clear()


def test_python_console_progress_bars_and_revert(tmp_path, monkeypatch):
    monkeypatch.setenv("NVDAMAC_CONFIG_DIR", str(tmp_path))
    r, speech = reader()
    r.focus_changed(Fake("AXButton", AXTitle="OK"))
    r.handle_key("nvda+control+z")
    assert speech.spoken[-1] == "NVDA Python Console"
    for c in "focus.get('AXTitle')":
        r.handle_key(c, c)
    r.handle_key("enter")
    assert "OK" in speech.spoken[-1] and r.modal.last_output == "'OK'"
    r.handle_key("upArrow")
    assert "focus" in speech.spoken[-1]
    r.handle_key("escape")
    bar = Fake("AXProgressIndicator", AXValue=0, AXMaxValue=100)
    r.conf["presentation"]["progressBarOutput"] = "speak"
    for v in (5, 12, 15, 31):
        bar.attrs["AXValue"] = v
        r.value_changed(bar)
    assert [t for t in speech.spoken if t.endswith("percent")][-3:] == ["5 percent", "12 percent", "31 percent"]
    r.handle_key("nvda+u")
    assert speech.spoken[-1] == "Beep"
    r.conf["speech"]["symbolLevel"] = "all"
    r.handle_key("nvda+control+r")
    assert speech.spoken[-1] == "Configuration applied" and r.conf["speech"]["symbolLevel"] == "some"


def test_magnifier_view_rect():
    from nvdamac.magnifier import view_rect
    assert view_rect((960, 540), (1920, 1080), 2.0) == (480, 270, 960, 540)
    assert view_rect((10, 10), (1920, 1080), 4.0) == (0, 0, 480, 270)                  # kept on screen
    assert view_rect((1919, 1079), (1920, 1080), 4.0) == (1440, 810, 480, 270)


def test_math_is_read_as_words():
    from nvdamac.mathspeech import speak

    def m(sub, children=(), **attrs):
        return Fake("AXGroup", list(children), subrole=sub, **attrs)

    def ident(t): return m("AXMathIdentifier", AXValue=t)
    def num(t): return m("AXMathNumber", AXValue=t)
    def op(t): return m("AXMathOperator", AXValue=t)

    x2 = m("AXMathSuperscript", [ident("x"), num("2")])
    formula = m("AXDocumentMath", [x2, op("+"), m("AXMathFraction", [num("1"), num("2")]), op("="),
                                   m("AXMathSquareRoot", [ident("π")])])
    assert speak(formula) == "x squared plus 1 over 2 equals the square root of pi"
    hard = m("AXMathFraction", [m("AXMathRow", [ident("a"), op("+"), ident("b")]), num("c")])
    assert speak(hard) == "fraction, a plus b over c, end fraction"
    r, speech = reader()
    r.focus_changed(Fake("AXWebArea", [Fake("AXGroup", [text("Area is"), formula])]))
    r.browse_top()
    assert "math x squared plus" in speech.spoken[-1]
    r.handle_key("rightArrow")
    while r.buffer.segment is None or "math" not in r.buffer.segment.kinds:
        r.handle_key("rightArrow")
    r.handle_key("enter")
    assert r.virtual_document and "  x squared" in r.buffer.text


def test_remote_access_leader_and_follower_through_a_relay(tmp_path, monkeypatch):
    import time as _t
    import pytest
    from nvdamac import remote
    monkeypatch.setenv("NVDAMAC_CONFIG_DIR", str(tmp_path))
    assert remote.key_events("nvda+t")[0] == {"vk_code": 0x2D, "extended": True, "pressed": True}
    try:
        relay = remote.Relay("secret", port=0, cert_dir=tmp_path)
    except Exception as e:
        pytest.skip(f"no openssl: {e}")

    def wait(cond):
        end = _t.time() + 10
        while not cond() and _t.time() < end:
            _t.sleep(0.05)
        assert cond()

    follower, f_speech = reader()
    pressed = []
    follower.send_key = pressed.append
    leader, l_speech = reader()
    follower.conf["remote"].update(port=relay.port)
    leader.conf["remote"].update(port=relay.port)
    follower.remote_connect({"host": "127.0.0.1", "key": "secret", "mode": "slave"})
    wait(lambda: "Connected as controlled computer" in f_speech.spoken)
    leader.remote_connect({"host": "127.0.0.1", "key": "secret", "mode": "master"})
    wait(lambda: follower.remote.peers and leader.remote.peers)
    leader.handle_key("nvda+f11")
    assert l_speech.spoken[-1] == "Controlling remote computer"
    assert leader.handle_key("nvda+t")
    wait(lambda: pressed == ["nvda+t"])
    follower.say("Untitled - Notepad")
    wait(lambda: "Untitled - Notepad" in l_speech.spoken)
    leader.handle_key("nvda+f11")
    assert l_speech.spoken[-1] == "Controlling local computer"
    leader.cmd_remote_disconnect(); follower.cmd_remote_disconnect()
    relay.close()


def test_rest_of_nvda_commands():
    r, speech = reader()
    # Formatting toggles, as NVDA's own
    r.cmd_toggle_report_line_number()
    assert speech.spoken[-1] == "report line numbers on" and r.conf["documentFormatting"]["reportLineNumber"]
    r.cmd_toggle_report_headings()
    assert speech.spoken[-1] == "report headings off"
    # Flow navigation skips layout groups (simple review mode)
    a, b = Fake("AXButton", AXTitle="A"), Fake("AXButton", AXTitle="B")
    window = Fake("AXWindow", [Fake("AXGroup", [a]), Fake("AXGroup", [b])], AXTitle="W")
    r.focus_changed(a)
    r.cmd_navigator_next_in_flow()
    assert speech.spoken[-1] == "B button"
    r.cmd_navigator_previous_in_flow()
    assert speech.spoken[-1] == "A button"
    # Status line twice spells, three times copies
    clip = []
    r.set_clipboard = clip.append
    status = Fake("AXGroup", [Fake("AXStaticText", AXValue="Ready")], subrole="AXApplicationStatus")
    r.focus_changed(Fake("AXButton", AXTitle="OK", AXWindow=Fake("AXWindow", [status])))
    for _ in range(3):
        r.handle_key("nvda+shift+end")
    assert clip == ["Ready"]
    # Shortcut keys of menu items
    r.focus_changed(Fake("AXMenuItem", AXTitle="Save", AXMenuItemCmdChar="S", AXMenuItemCmdModifiers=0))
    r.cmd_report_focus_accelerator()
    assert speech.spoken[-1] == "command S"
    # Unicode normalization and automatic language switching
    r.conf["speech"]["unicodeNormalization"] = True
    r.say("ﬁle")
    assert speech.spoken[-1] == "file"
    page = Fake("AXWebArea", [Fake("AXGroup", [text("Bonjour")], AXLanguage="fr")])
    r.focus_changed(page)
    r.browse_top()
    r.handle_key("downArrow"); r.handle_key("upArrow")
    assert speech.languages[-1] == "fr"
    # Sentences, table rows and columns
    r.focus_changed(Fake("AXWebArea", [text("One two. Three four. Five.")]))
    r.browse_top()
    r.browse_next_sentence()
    assert speech.spoken[-1] == "Three four."
    root = table_page()
    r.focus_changed(root)
    r.browse_top(); r.buffer.quick_nav("t", True)
    r.browse_last_row()
    assert speech.spoken[-1] == "row 3 column 1 Bob"
    r.browse_speak_row()
    assert speech.spoken[-2:] == ["Bob", "41"]
    # Braille tether and sound split cycles
    r.handle_key("nvda+control+t")
    assert speech.spoken[-1] == "Braille tethered to focus"
    r.handle_key("nvda+option+s")
    assert speech.spoken[-1] == "Left"


def test_nvda_presentation_settings():
    from nvdamac.browsemode import split_long_lines, Buffer
    long_text = " ".join(f"word{i}" for i in range(40))
    lines = Buffer(Fake("AXWebArea", [Fake("AXGroup", [text(long_text)])])).lines
    assert len(lines) > 1 and all(len(l.text) <= 100 for l in lines)
    assert " ".join(l.text for l in lines) == long_text
    r, speech = reader()
    r.conf["speech"]["sayCapForCapitals"] = True
    r._sync_formatting()
    r.speech.speak_character("A")
    assert speech.spoken[-1] == "cap A"
    item = Fake("AXMenuItem", AXTitle="Save", AXMenuItemCmdChar="S", AXMenuItemCmdModifiers=0)
    r.focus_changed(item)
    assert speech.spoken[-1] == "Save menu item command S"
    r.conf["presentation"]["reportKeyboardShortcuts"] = False
    r.focus_changed(Fake("AXMenuItem", AXTitle="Open", AXMenuItemCmdChar="O", AXMenuItemCmdModifiers=0))
    assert speech.spoken[-1] == "Open menu item"
    played = []
    r.play_sound = played.append
    r.focus_changed(page())
    r.handle_key("nvda+space")
    assert played == ["focusMode"] and speech.spoken[-1] != "Focus mode"
    r.mouse_moved(Fake("AXStaticText", AXValue="Hello there"), "Hello there")
    assert speech.spoken[-1] == "Hello there"
    r.tooltip_shown(Fake("AXHelpTag", [Fake("AXStaticText", AXValue="Bold")]))
    assert speech.spoken[-1] != "Bold"
    r.conf["presentation"]["reportTooltips"] = True
    r.tooltip_shown(Fake("AXHelpTag", [Fake("AXStaticText", AXValue="Bold")]))
    assert speech.spoken[-1] == "Bold"


def test_update_check_and_settings_panels():
    from nvdamac.core import ScreenReader
    assets = ["NVDA-for-Mac-0.9.0-arm64.dmg", "NVDA-for-Mac-0.9.0-x86_64.pkg"]
    assert ScreenReader.newer_version(assets, "0.8.0") == "0.9.0"
    assert ScreenReader.newer_version(assets, "0.9.0") is None
    assert ScreenReader.newer_version(["NVDA-for-Mac-0.10.0-arm64.dmg"], "0.9.0") == "0.10.0"
    r, speech = reader()
    r._open_group("speech")
    assert speech.spoken[-1].startswith("NVDA Say cap before capitals off")
    r.handle_key("rightArrow")
    assert r.conf["speech"]["sayCapForCapitals"] is True and r.speech.say_cap is True
    r.handle_key("escape")
    r._open_group("browse")
    r.handle_key("rightArrow")
    assert r.conf["virtualBuffers"]["maxLineLength"] == 120
    r.welcome()
    assert r.virtual_document and "Caps Lock" in r.buffer.text


def test_nvda_key_combinations_keep_control():
    from nvdamac.keyboard import gesture_name, CONTROL, OPTION, SHIFT
    assert "nvda+" + gesture_name(1, CONTROL, 0) == "nvda+control+s"
    assert gesture_name(125, CONTROL | OPTION, 0) == "control+option+downArrow"      # a table key, not NVDA
    assert gesture_name(1, CONTROL | OPTION) == "nvda+s"                            # Control+Option as NVDA
    r, speech = reader()
    r.handle_key("nvda+control+s")                   # NVDA's Select Synthesizer dialog
    assert speech.spoken[-1] == "Select Synthesizer dialog Synthesizer combo box macOS"
    r.handle_key("escape")
    r.handle_key("nvda+control+v")
    assert speech.spoken[-1] == "NVDA Settings: Speech (normal configuration) dialog Categories list Speech 2 of 17"
    r.handle_key("tab")
    assert speech.spoken[-1] == "Synthesizer edit read only macOS"
    r.handle_key("tab")
    assert speech.spoken[-1] == "Change... button"
    r.handle_key("escape")
    r.handle_key("nvda+control+d")
    assert speech.spoken[-1].endswith("Document Formatting 13 of 17")
    r.handle_key("tab")
    assert speech.spoken[-1] == "Font grouping Font name check box not checked"
    r.handle_key("space")
    assert speech.spoken[-1] == "checked" and r.conf["documentFormatting"]["reportFontName"] is True
    r.handle_key("enter")                     # OK keeps it
    assert r.conf["documentFormatting"]["reportFontName"] is True


def test_silent_synthesizer_or_voice_is_undone():
    from nvdamac.speech import LogSpeech
    r, speech = reader()
    later = []
    r.call_later = lambda delay, func: later.append(func)

    class Silent(LogSpeech):
        def speak(self, text, *a, **k):
            pass                                  # loads, but never makes a sound
    previous = (r.speech, "system", None)
    r.speech = Silent()
    r.conf["speech"]["synth"] = "espeak"
    r._check_speech_after_change(previous)
    later[-1]()
    assert r.speech is speech and r.conf["speech"]["synth"] == "system"
    assert speech.spoken[-1] == "Could not load the eSpeak NG synthesizer."


def test_espeak_speaks_without_crashing(tmp_path, monkeypatch):
    import ctypes
    import time as _t
    import pytest
    from nvdamac import espeak
    if not (espeak.find_library() or ctypes.util.find_library("espeak-ng")):
        pytest.skip("needs eSpeak NG")
    monkeypatch.setattr(espeak, "_main", lambda func: func())
    s = espeak.EspeakSpeech(output=False)
    started = []
    s.speak("Hello world. A second sentence, with a mark.", started=lambda: started.append(True))
    end = _t.time() + 5
    while s.render_all() < 20000 and _t.time() < end:
        _t.sleep(0.05)
    buf = (ctypes.c_short * 512)()
    total = 0
    while (n := s._render(512, ctypes.addressof(buf))) > 0:
        total += n
    assert total > 20000 and started == [True] and s.last_audio > 0


def test_sidebar_selection_is_followed():
    """System Settings' sidebar keeps the focus on the outline; the arrows move the selection."""
    rows = [Fake("AXRow", [Fake("AXCell", [text(name)])], AXDescription="Sidebar", AXIndex=i)
            for i, name in enumerate(("Wi-Fi", "Bluetooth", "Network"))]
    outline = Fake("AXOutline", rows, AXDescription="Sidebar")
    outline.attrs["AXRows"] = rows
    r, speech = reader()
    r.focus_changed(outline)
    r.selection_moved(outline, [rows[1]])
    assert speech.spoken[-1].startswith("Bluetooth") and "2 of 3" in speech.spoken[-1]
    r.selection_moved(outline, [rows[2]])          # focus is now the row: still followed
    assert speech.spoken[-1].startswith("Network") and "3 of 3" in speech.spoken[-1]
    other = Fake("AXOutline", [Fake("AXRow", [Fake("AXCell", [text("Elsewhere")])])])
    r.selection_moved(other, other.attrs["AXChildren"])
    assert "Elsewhere" not in speech.spoken[-1]


def test_focus_on_a_page_reads_the_focused_control():
    """SwiftUI reports focus on a nameless page group; the focused button inside is what is read."""
    about = Fake("AXButton", AXDescription="About", AXFocused=True)
    page = Fake("AXGroup", [Fake("AXScrollArea", [Fake("AXGroup", [text("General")]),
                                                  Fake("AXGroup", [about, Fake("AXButton", AXDescription="Storage")])])],
                subrole="AXHostingView", AXFocused=True)
    r, speech = reader()
    r.focus_changed(page)
    assert speech.spoken[-1].startswith("About button")
    assert r.focus is about


def test_f6_moves_between_the_parts_of_a_window():
    """System Settings: F6 from the page goes to the sidebar, and back."""
    about = Fake("AXButton", AXDescription="About")
    rows = [Fake("AXRow", [Fake("AXCell", [text("General")])], AXIndex=0)]
    outline = Fake("AXOutline", rows, AXDescription="Sidebar")
    outline.attrs["AXRows"] = rows
    side = Fake("AXGroup", [Fake("AXScrollArea", [outline])])
    page = Fake("AXGroup", [Fake("AXScrollArea", [Fake("AXGroup", [about])])])
    Fake("AXSplitGroup", [side, Fake("AXSplitter"), page])
    r, speech = reader()
    r.focus_changed(about)
    r.handle_key("f6")
    assert outline.attrs.get("AXFocused") is True and "Sidebar" in speech.spoken[-1]
    r.handle_key("shift+f6")
    assert about.attrs.get("AXFocused") is True and speech.spoken[-1].startswith("About button")


def test_finder_icon_view_reads_file_names():
    """Finder's icon view: the selected icon is a nameless, disabled group around the named picture."""
    def icon(name, selected=False):
        return Fake("AXGroup", [Fake("AXImage", AXTitle=name, AXDescription=name, AXFilename=name,
                                     AXSelected=selected)], AXEnabled=False, AXIdentifier=name)
    icons = [icon("Apple.txt", True), icon("Banana report.txt"), icon("Cherry notes.txt")]
    section = Fake("AXList", [Fake("AXGroup", AXEnabled=False)] + icons, subrole="AXSectionList", AXEnabled=False)
    view = Fake("AXList", [section], subrole="AXCollectionList", AXDescription="icon view")
    view.attrs["AXSelectedChildren"] = [icons[0]]
    r, speech = reader()
    r.focus_changed(view)
    assert speech.spoken[-1] == "Apple dot txt list item selected 1 of 3"
    view.attrs["AXSelectedChildren"] = [icons[1]]
    r.selection_moved(view, [icons[1]])
    assert speech.spoken[-1].startswith("Banana report dot txt list item") and "2 of 3" in speech.spoken[-1]
    assert "unavailable" not in speech.spoken[-1]


def test_sidebar_rows_named_by_text_that_is_a_description():
    """Newer System Settings: the row's text is a static text with a description, not a value."""
    row = Fake("AXRow", [Fake("AXCell", [Fake("AXGroup", [Fake("AXImage"), Fake("AXStaticText", AXDescription="Wi-Fi")])])],
               subrole="AXOutlineRow", AXSelected=True, AXIndex=5)
    outline = Fake("AXOutline", [row], AXDescription="Sidebar")
    outline.attrs["AXRows"] = [row]
    assert object_speech(row).startswith("Wi-Fi tree view item selected")
    deep = Fake("AXRow", [Fake("AXCell", [Fake("AXGroup", [Fake("AXButton", AXTitle="Bluetooth")])])], subrole="AXOutlineRow")
    Fake("AXOutline", [deep])
    assert object_speech(deep).startswith("Bluetooth")


def test_nvda_q_opens_the_exit_dialog():
    """NVDA+Q: Exit NVDA dialog, as NVDA: Exit, Restart, Restart with add-ons disabled and debug
    logging enabled, Restart with debug logging enabled; OK does it, Escape cancels."""
    r, speech = reader()
    quit_calls, restarts = [], []
    r.on_quit = lambda: quit_calls.append(1)
    r.cmd_restart = lambda extra=(): restarts.append(tuple(extra))
    r.handle_key("nvda+q")
    assert speech.spoken[-1] == "Exit NVDA dialog What would you like to do? combo box Exit"
    r.handle_key("downArrow")
    assert speech.spoken[-1] == "Restart"
    r.handle_key("downArrow")
    assert speech.spoken[-1] == "Restart with add-ons disabled and debug logging enabled"
    r.handle_key("enter")
    assert restarts == [("--disable-addons", "--debug-logging")] and not quit_calls
    r.handle_key("nvda+q")
    r.handle_key("escape")
    assert not quit_calls and r.modal is None
    r.handle_key("nvda+q")
    r.handle_key("enter")
    assert quit_calls == [1]
    r.conf["general"]["askToExit"] = False
    r.handle_key("nvda+q")
    assert quit_calls == [1, 1]


def test_spotlight_results_read_as_list_items():
    """Spotlight's results: SwiftUI cells, reported disabled, in sections with headers."""
    def cell(*texts, selected=False):
        return Fake("AXCell", [text(t) for t in texts] + [Fake("AXImage")], AXEnabled=False, AXSelected=selected)
    section = Fake("AXList", [Fake("AXGroup", AXEnabled=False), cell("System Settings"),
                              cell("System Information", selected=True), Fake("AXGroup", AXEnabled=False)],
                   subrole="AXSectionList", AXEnabled=False)
    results = Fake("AXList", [section], subrole="AXCollectionList")
    selected = section.attrs["AXChildren"][2]
    results.attrs["AXSelectedChildren"] = [selected]
    r, speech = reader()
    r.focus_changed(results)
    assert speech.spoken[-1] == "System Information list item selected 2 of 2"


def test_synth_settings_ring_follows_the_synthesizer():
    r, speech = reader()
    r.handle_key("nvda+control+shift+rightArrow")
    assert speech.spoken[-1] == "Pitch 50"
    r.handle_key("nvda+control+shift+upArrow")
    assert speech.spoken[-1] == "Pitch 55" and r.conf["speech"]["pitch"] == 55
    r.handle_key("nvda+control+shift+leftArrow")
    assert speech.spoken[-1] == "Rate 50"


def test_line_indentation_reporting():
    """NVDA's Line indentation reporting: said when it changes, as NVDA says it."""
    from nvdamac.textreview import indentation_report
    from nvdamac import symbols
    assert indentation_report("    ", "speech", symbols.character)[0] == "4 space"
    assert indentation_report("\t", "speech", symbols.character)[0] == "tab"
    assert indentation_report("", "speech", symbols.character)[0] == "no indent"
    text, freq = indentation_report("  ", "tones", symbols.character)
    assert text == "" and abs(freq - 220 * 2 ** (2 / 24)) < 0.01
    r, speech = reader()
    r.conf["documentFormatting"]["reportLineIndentation"] = "speech"
    assert r.indentation_speech("    if x:") == "4 space"
    assert r.indentation_speech("    y = 1") == ""                 # same as the line before: nothing
    assert r.indentation_speech("z") == "no indent"
    r.conf["documentFormatting"]["ignoreBlankLinesForRLI"] = True
    assert r.indentation_speech("") == ""
