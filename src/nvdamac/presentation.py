"""What gets spoken for an element: NVDA's speech.getObjectSpeech, for macOS roles and states.

Works on anything with a `get(attribute, default)` method and `role`/`subrole` properties, so it
can be tested with fake elements.
"""
from __future__ import annotations

from typing import Any, Iterable

# AX role (or "role:subrole") -> label key. Roles not listed are spoken by their AXRoleDescription,
# which macOS localises itself.
ROLE_KEYS = {
    "AXButton": "button",
    "AXCheckBox": "check box",
    "AXRadioButton": "radio button",
    "AXTextField": "edit",
    "AXTextField:AXSecureTextField": "password edit",
    "AXTextArea": "edit multi line",
    "AXSearchField": "search edit",
    "AXComboBox": "combo box",
    "AXPopUpButton": "pop up button",
    "AXMenuButton": "menu button",
    "AXMenu": "menu",
    "AXMenuBar": "menu bar",
    "AXMenuBarItem": "menu item",
    "AXMenuItem": "menu item",
    "AXLink": "link",
    "AXStaticText": "",
    "AXImage": "graphic",
    "AXList": "list",
    "AXTable": "table",
    "AXOutline": "tree view",
    "AXRow": "row",
    "AXCell": "cell",
    "AXTabGroup": "tab control",
    "AXRadioButton:AXTabButton": "tab",
    "AXSlider": "slider",
    "AXIncrementor": "spin button",
    "AXProgressIndicator": "progress bar",
    "AXWindow": "window",
    "AXWindow:AXDialog": "dialog",
    "AXSheet": "dialog",
    "AXToolbar": "tool bar",
    "AXGroup": "",
    "AXScrollArea": "",
    "AXSplitGroup": "",
    "AXWebArea": "document",
    "AXHeading": "heading",
    "AXApplication": "application",
}

TRANSLATIONS = {
    "lt": {
        "button": "mygtukas",
        "check box": "žymimasis langelis",
        "radio button": "akutė",
        "edit": "redaguojamas laukas",
        "password edit": "slaptažodžio laukas",
        "edit multi line": "daugiaeilis laukas",
        "search edit": "paieškos laukas",
        "combo box": "išskleidžiamasis sąrašas",
        "pop up button": "iškylantysis mygtukas",
        "menu button": "meniu mygtukas",
        "menu": "meniu",
        "menu bar": "meniu juosta",
        "menu item": "meniu punktas",
        "link": "nuoroda",
        "graphic": "paveikslėlis",
        "list": "sąrašas",
        "table": "lentelė",
        "tree view": "medis",
        "row": "eilutė",
        "cell": "langelis",
        "tab control": "kortelių valdiklis",
        "tab": "kortelė",
        "slider": "slankiklis",
        "spin button": "skaitiklis",
        "progress bar": "eigos juosta",
        "window": "langas",
        "dialog": "dialogas",
        "tool bar": "įrankių juosta",
        "document": "dokumentas",
        "heading": "antraštė",
        "application": "programa",
        "checked": "pažymėta",
        "not checked": "nepažymėta",
        "half checked": "iš dalies pažymėta",
        "selected": "pasirinkta",
        "unavailable": "neprieinama",
        "expanded": "išskleista",
        "collapsed": "suskleista",
        "level {}": "{} lygis",
        "blank": "tuščia",
        "visited": "aplankyta",
        "{} of {}": "{} iš {}",
        "speech off": "kalba išjungta",
        "speech on": "kalba įjungta",
        "NVDA for Mac started": "NVDA Mac'ui paleistas",
        "NVDA for Mac exiting": "NVDA Mac'ui baigia darbą",
        "no focus": "nėra fokuso",
        "no parent": "nėra tėvinio objekto",
        "no children": "nėra vaikų",
        "no next": "nėra kito",
        "no previous": "nėra ankstesnio",
    },
}


class Labels:
    """Spoken words in the configured language; English keys are the fallback."""

    def __init__(self, language: str = "en"):
        self.table = TRANSLATIONS.get(language.split("-")[0], {})

    def __call__(self, key: str, *args: Any) -> str:
        text = self.table.get(key, key)
        return text.format(*args) if args else text


def role_text(element: Any, labels: Labels) -> str:
    role, subrole = element.role, element.subrole
    key = ROLE_KEYS.get(f"{role}:{subrole}", ROLE_KEYS.get(role))
    if key is None:
        return element.get("AXRoleDescription", "") or ""
    if key == "heading":
        level = element.get("AXDisclosureLevel") or _heading_level(element)
        if level:
            return f"{labels('heading')} {labels('level {}', level)}"
    return labels(key)


def _heading_level(element: Any) -> int:
    value = element.get("AXValue")
    return value if isinstance(value, int) and 0 < value < 7 else 0


def name_text(element: Any) -> str:
    for attribute in ("AXTitle", "AXDescription"):
        text = element.get(attribute)
        if isinstance(text, str) and text.strip():
            return text.strip()
    title_element = element.get("AXTitleUIElement")
    if title_element is not None:
        text = title_element.get("AXValue") or title_element.get("AXTitle")
        if isinstance(text, str) and text.strip():
            return text.strip()
    if element.role == "AXStaticText":
        return str(element.get("AXValue", "") or "").strip()
    return ""


def value_text(element: Any, labels: Labels) -> str:
    role = element.role
    if role in ("AXCheckBox", "AXRadioButton", "AXStaticText", "AXButton", "AXMenuItem", "AXLink"):
        return ""
    if element.subrole == "AXSecureTextField":
        return ""
    value = element.get("AXValueDescription") or element.get("AXValue")
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    text = str(value).strip()
    if not text and role in ("AXTextField", "AXTextArea", "AXSearchField", "AXComboBox"):
        return labels("blank")
    return text


def state_texts(element: Any, labels: Labels) -> list[str]:
    states = []
    role = element.role
    if role == "AXCheckBox" or (role == "AXMenuItem" and element.get("AXMenuItemMarkChar")):
        value = element.get("AXValue", 0) if role == "AXCheckBox" else 1
        states.append({0: labels("not checked"), 2: labels("half checked")}.get(value, labels("checked")))
    elif role == "AXRadioButton":
        states.append(labels("checked") if element.get("AXValue") == 1 else labels("not checked"))
    if element.get("AXSelected") is True and role in ("AXRow", "AXCell", "AXRadioButton"):
        states.append(labels("selected"))
    expanded = element.get("AXExpanded")
    if expanded is not None and role in ("AXRow", "AXComboBox", "AXPopUpButton", "AXDisclosureTriangle"):
        states.append(labels("expanded") if expanded else labels("collapsed"))
    if element.get("AXEnabled") is False:
        states.append(labels("unavailable"))
    if role == "AXLink" and element.get("AXVisited") is True:
        states.append(labels("visited"))
    return states


def position_text(element: Any, labels: Labels) -> str:
    """"3 of 10" for rows and list items, when the parent's children say so."""
    if element.role not in ("AXRow", "AXRadioButton", "AXMenuItem"):
        return ""
    index = element.get("AXIndex")
    parent = element.get("AXParent")
    if not isinstance(index, int) or parent is None:
        return ""
    siblings = parent.get("AXRows") or parent.get("AXChildren") or []
    return labels("{} of {}", index + 1, len(siblings)) if siblings else ""


def object_speech(element: Any, labels: Labels) -> str:
    """Name, role, value, states, position: what NVDA says when focus lands on an object."""
    parts: Iterable[str] = (
        name_text(element),
        role_text(element, labels),
        value_text(element, labels),
        *state_texts(element, labels),
        position_text(element, labels),
    )
    seen, out = set(), []
    for part in parts:
        if part and part not in seen:
            seen.add(part)
            out.append(part)
    return ", ".join(out)
