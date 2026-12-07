"""Tests that run anywhere: presentation, gesture names and commands, on fake elements."""
from nvdamac.core import ScreenReader
from nvdamac.keyboard import COMMAND, CONTROL, OPTION, SHIFT, gesture_name
from nvdamac.presentation import Labels, object_speech
from nvdamac.speech import LogSpeech


class Fake:
    def __init__(self, role, children=(), **attrs):
        self.attrs = {"AXRole": role, **attrs}
        self.attrs["AXChildren"] = list(children)
        for child in children:
            child.attrs["AXParent"] = self
        self.pressed = 0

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


en, lt = Labels("en"), Labels("lt")


def test_button_and_checkbox():
    assert object_speech(Fake("AXButton", AXTitle="OK"), en) == "OK, button"
    assert object_speech(Fake("AXCheckBox", AXTitle="Wi-Fi", AXValue=1), lt) == "Wi-Fi, žymimasis langelis, pažymėta"
    assert object_speech(Fake("AXCheckBox", AXTitle="Bluetooth", AXValue=0, AXEnabled=False), en) == \
        "Bluetooth, check box, not checked, unavailable"


def test_edit_fields():
    assert object_speech(Fake("AXTextField", AXDescription="Name", AXValue=""), en) == "Name, edit, blank"
    assert object_speech(Fake("AXTextField", AXTitle="Password", AXSubrole="AXSecureTextField", AXValue="hunter2"), en) == \
        "Password, password edit"
    assert object_speech(Fake("AXSlider", AXTitle="Volume", AXValue=50.0), en) == "Volume, slider, 50"


def test_label_from_title_element_and_unknown_role():
    label = Fake("AXStaticText", AXValue="User name")
    assert object_speech(Fake("AXTextField", AXTitleUIElement=label, AXValue="vytas"), en) == "User name, edit, vytas"
    assert object_speech(Fake("AXLevelIndicator", AXRoleDescription="level indicator"), en) == "level indicator"


def test_row_position():
    rows = [Fake("AXRow", AXIndex=i, AXDescription=f"item {i}") for i in range(3)]
    Fake("AXTable", children=rows, AXRows=rows)
    rows[1].attrs["AXSelected"] = True
    assert object_speech(rows[1], lt) == "item 1, eilutė, pasirinkta, 2 iš 3"


def test_gesture_names():
    assert gesture_name(48, CONTROL | OPTION) == "nvda+tab"
    assert gesture_name(126, CONTROL | OPTION | SHIFT) == "nvda+shift+upArrow"
    assert gesture_name(17, COMMAND) == "command+t"
    assert gesture_name(17, 0) == "t"
    assert gesture_name(999, CONTROL | OPTION) is None


def test_object_navigation_and_activate():
    a, b, c = Fake("AXButton", AXTitle="A"), Fake("AXButton", AXTitle="B"), Fake("AXButton", AXTitle="C")
    window = Fake("AXWindow", children=[a, b, c], AXTitle="Main")
    speech = LogSpeech()
    reader = ScreenReader(speech, en)
    reader.focus_changed(b)
    assert speech.spoken[-1] == "B, button"
    assert reader.handle_gesture("nvda+shift+rightArrow") and speech.spoken[-1] == "C, button"
    reader.handle_gesture("nvda+shift+rightArrow")
    assert speech.spoken[-1] == "no next"
    reader.handle_gesture("nvda+shift+upArrow")
    assert speech.spoken[-1] == "Main, window"
    reader.handle_gesture("nvda+shift+downArrow")
    assert speech.spoken[-1] == "A, button"
    reader.handle_gesture("nvda+enter")
    assert a.pressed == 1
    reader.handle_gesture("nvda+backspace")
    assert speech.spoken[-1] == "B, button"
    assert not reader.handle_gesture("command+t")      # not ours: the app gets it


def test_value_changes_only_for_focus_and_speech_toggle():
    slider, other = Fake("AXSlider", AXTitle="Volume", AXValue=1), Fake("AXSlider", AXTitle="Balance", AXValue=0)
    speech = LogSpeech()
    reader = ScreenReader(speech, en)
    reader.focus_changed(slider)
    slider.attrs["AXValue"] = 2
    reader.value_changed(slider)
    reader.value_changed(other)
    assert speech.spoken == ["Volume, slider, 1", "2"]
    reader.handle_gesture("nvda+s")
    reader.focus_changed(other)
    assert speech.spoken[-1] == "2"
    reader.handle_gesture("nvda+s")
    assert speech.spoken[-1] == "speech on"
