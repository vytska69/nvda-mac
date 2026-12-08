"""What gets spoken for an element: NVDA's speech.getObjectSpeech for macOS roles and states.

macOS roles are mapped onto NVDA's roles, and every word is NVDA's own message (translated through
NVDA's translations, see i18n.py). Works on anything with a `get(attribute, default)` method and
`role`/`subrole` properties, so tests use fake elements.
"""
from __future__ import annotations

from typing import Any, Iterable, Optional

from .i18n import _, ngettext, pgettext

# AX role, or "role:subrole" -> NVDA role label (NVDA's English message). None: say nothing for the
# role (layout containers, plain text). Roles not listed fall back to macOS's AXRoleDescription.
ROLE_LABELS = {
    "AXApplication": "application",
    "AXWindow": "window",
    "AXWindow:AXDialog": "dialog",
    "AXWindow:AXSystemDialog": "dialog",
    "AXWindow:AXFloatingWindow": "window",
    "AXSheet": "dialog",
    "AXDrawer": "pane",
    "AXButton": "button",
    "AXButton:AXToggle": "toggle button",
    "AXButton:AXSwitch": "switch",
    "AXCheckBox": "check box",
    "AXCheckBox:AXToggle": "toggle button",
    "AXCheckBox:AXSwitch": "switch",
    "AXRadioButton": "radio button",
    "AXRadioGroup": "grouping",
    "AXTextField": "edit",
    "AXTextField:AXSecureTextField": "password edit",
    "AXTextField:AXSearchField": "edit",
    "AXTextArea": "edit",
    "AXComboBox": "combo box",
    "AXPopUpButton": "combo box",
    "AXMenuButton": "menu button",
    "AXMenuBar": "menu bar",
    "AXMenuBarItem": "menu item",
    "AXMenu": "menu",
    "AXMenuItem": "menu item",
    "AXLink": "link",
    "AXStaticText": None,
    "AXImage": "graphic",
    "AXList": "list",
    "AXList:AXContentList": "list",
    "AXList:AXDefinitionList": "list",
    "AXTable": "table",
    "AXGrid": "table",
    "AXOutline": "tree view",
    "AXBrowser": "tree view",
    "AXRow": "row",
    "AXRow:AXOutlineRow": "tree view item",
    "AXColumn": "column",
    "AXCell": "cell",
    "AXTabGroup": "tab control",
    "AXSlider": "slider",
    "AXIncrementor": "spin button",
    "AXProgressIndicator": "progress bar",
    "AXBusyIndicator": "progress bar",
    "AXLevelIndicator": "progress bar",
    "AXScrollBar": "scroll bar",
    "AXToolbar": "tool bar",
    "AXSplitter": "separator",
    "AXHeading": "heading",
    "AXWebArea": "document",
    "AXDisclosureTriangle": "button",
    "AXDateField": "date edit",
    "AXColorWell": "button",
    "AXHelpTag": "tool tip",
    "AXGroup": None,
    "AXGroup:AXApplicationGroup": "grouping",
    "AXGroup:AXDocumentArticle": "article",
    "AXGroup:AXApplicationStatus": "status bar",
    "AXGroup:AXDocumentNote": "note",
    "AXGroup:AXFigure": "figure",
    "AXGroup:AXTabPanel": "property page",
    "AXScrollArea": None,
    "AXSplitGroup": None,
    "AXLayoutArea": None,
    "AXLayoutItem": None,
    "AXUnknown": None,
}
# Context "controlType" in NVDA's catalog.
CONTEXT_ROLE_LABELS = {"AXRadioButton:AXTabButton": ("controlType", "tab")}

LANDMARKS = {
    "AXLandmarkBanner": "banner",
    "AXLandmarkComplementary": "complementary",
    "AXLandmarkContentInfo": "content info",
    "AXLandmarkMain": "main",
    "AXLandmarkNavigation": "navigation",
    "AXLandmarkSearch": "search",
    "AXLandmarkForm": "form",
}

EDITABLE_ROLES = ("AXTextField", "AXTextArea", "AXComboBox")
NO_VALUE_ROLES = ("AXCheckBox", "AXRadioButton", "AXStaticText", "AXButton", "AXMenuItem", "AXLink",
                  "AXMenuBarItem", "AXHeading", "AXImage", "AXWindow", "AXPopUpButton")


def _translate_all() -> None:
    """Never called: lists the messages above for tools/import_nvda_locale.py."""
    _("application"); _("window"); _("dialog"); _("pane"); _("button"); _("toggle button")
    _("switch"); _("check box"); _("radio button"); _("grouping"); _("edit"); _("password edit")
    _("combo box"); _("menu button"); _("menu bar"); _("menu item"); _("menu"); _("link")
    _("graphic"); _("list"); _("table"); _("tree view"); _("row"); _("tree view item"); _("column")
    _("cell"); _("tab control"); _("slider"); _("spin button"); _("progress bar"); _("scroll bar")
    _("tool bar"); _("separator"); _("heading"); _("document"); _("date edit"); _("tool tip")
    _("article"); _("status bar"); _("note"); _("figure"); _("property page"); _("landmark")
    _("list item"); _("text"); _("frame"); _("block quote"); _("form")
    pgettext("aria", "banner"); pgettext("aria", "complementary"); pgettext("aria", "content info")
    pgettext("aria", "main"); pgettext("aria", "navigation"); pgettext("aria", "search")
    pgettext("aria", "form")


def _is_file_icon(element: Any) -> bool:
    """A file or folder in Finder's icon view (its picture, named by the file)."""
    return element.role == "AXImage" and bool(element.get("AXFilename"))


def _is_collection_item(element: Any) -> bool:
    """An item of a SwiftUI collection (Spotlight's results): a cell in a section of a list."""
    if element.role != "AXCell":
        return False
    parent = element.get("AXParent")
    return parent is not None and parent.subrole in ("AXSectionList", "AXCollectionList")


def role_text(element: Any) -> str:
    role, subrole = element.role, element.subrole
    if _is_file_icon(element) or _is_collection_item(element):
        return _("list item")
    landmark = LANDMARKS.get(subrole)
    if landmark:
        return f"{pgettext('aria', landmark)} {_('landmark')}"
    key = f"{role}:{subrole}"
    if key in CONTEXT_ROLE_LABELS:
        return pgettext(*CONTEXT_ROLE_LABELS[key])
    if key in ROLE_LABELS:
        label = ROLE_LABELS[key]
    elif role in ROLE_LABELS:
        label = ROLE_LABELS[role]
    else:
        return str(element.get("AXRoleDescription", "") or "")
    if label is None:
        return ""
    text = _(label)
    if label == "heading":
        level = heading_level(element)
        if level:
            text = f"{text} {_('level %s') % level}"
    return text


def heading_level(element: Any) -> int:
    value = element.get("AXValue")
    if isinstance(value, (int, float)) and 0 < int(value) < 7:
        return int(value)
    return 0


def name_text(element: Any) -> str:
    if element.role == "AXRow":
        # Rows (System Settings' sidebar, Finder, Mail) are named by the text in their cells; a
        # row's own description is often the whole list's ("Sidebar").
        text = descendant_text(element) or _first_label_inside(element)
        if text:
            return text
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
    if element.role in ("AXLink", "AXHeading", "AXButton", "AXCell", "AXMenuItem"):
        return descendant_text(element)
    return ""


def _first_label_inside(element: Any, nodes: int = 60) -> str:
    """The first words found anywhere inside (a title, a description, a text value), for rows whose
    text is not plain static text."""
    import time
    deadline = time.monotonic() + 0.3
    queue, seen = list(element.get("AXChildren") or []), 0
    while queue and seen < nodes and time.monotonic() < deadline:
        node = queue.pop(0)
        seen += 1
        for attr in ("AXTitle", "AXDescription", "AXValue", "AXHelp"):
            value = node.get(attr)
            if isinstance(value, str) and value.strip():
                return value.strip()
        queue.extend(node.get("AXChildren") or [])
    return ""


def descendant_text(element: Any, limit: int = 400) -> str:
    """Text of the static text below an element (a link's or heading's words)."""
    parts: list[str] = []

    import time
    deadline = time.monotonic() + 0.4

    def walk(node: Any, depth: int) -> None:
        if depth > 8 or sum(len(p) for p in parts) > limit or time.monotonic() > deadline:
            return
        for child in node.get("AXChildren") or []:
            if child.role == "AXStaticText":
                # Some SwiftUI texts (System Settings' sidebar on newer macOS) have their words as a
                # description or a title instead of a value.
                for attr in ("AXValue", "AXDescription", "AXTitle"):
                    value = child.get(attr)
                    if isinstance(value, str) and value.strip():
                        parts.append(value.strip())
                        break
            elif child.role == "AXImage":
                desc = child.get("AXDescription")
                if isinstance(desc, str) and desc.strip():
                    parts.append(desc.strip())
            else:
                walk(child, depth + 1)

    walk(element, 0)
    return " ".join(parts)


def value_text(element: Any) -> str:
    role = element.role
    if role in NO_VALUE_ROLES or element.subrole == "AXSecureTextField":
        return ""
    value = element.get("AXValueDescription") or element.get("AXValue")
    if role == "AXPopUpButton":
        value = element.get("AXValue") or element.get("AXTitle")
    if value is None or isinstance(value, (list, tuple)) or hasattr(value, "role"):
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    text = str(value).strip()
    if not text and role in EDITABLE_ROLES:
        return _("blank")
    return text


def state_texts(element: Any) -> list[str]:
    states = []
    role, subrole = element.role, element.subrole
    if role == "AXCheckBox":
        value = element.get("AXValue", 0)
        if subrole in ("AXToggle", "AXSwitch"):
            states.append(_("pressed") if value else _("not pressed"))
        else:
            states.append({0: _("not checked"), 2: _("half checked")}.get(value, _("checked")))
    elif role == "AXRadioButton" and subrole != "AXTabButton":
        states.append(_("checked") if element.get("AXValue") == 1 else _("not checked"))
    elif role == "AXMenuItem" and element.get("AXMenuItemMarkChar"):
        states.append(_("checked"))
    if element.get("AXSelected") is True and (role in ("AXRow", "AXCell", "AXRadioButton", "AXTab", "AXMenuItem")
                                              or _is_file_icon(element)):
        states.append(_("selected"))
    expanded = element.get("AXExpanded")
    if expanded is not None and role in ("AXRow", "AXComboBox", "AXPopUpButton", "AXDisclosureTriangle", "AXButton", "AXLink"):
        states.append(_("expanded") if expanded else _("collapsed"))
    if element.get("AXRequired") is True:
        states.append(_("required"))
    if element.get("AXInvalid") not in (None, False, "false"):
        states.append(_("invalid entry"))
    if role in EDITABLE_ROLES and element.get("AXEditable") is False:
        states.append(_("read only"))
    if role == "AXTextArea":
        states.append(_("multi line"))
    if element.get("AXEnabled") is False and role not in ("AXCell", "AXGroup", "AXRow", "AXImage", "AXStaticText"):
        # SwiftUI reports list items (Spotlight's results, Finder's icons) as "disabled" though they
        # can be chosen: only controls are unavailable.
        states.append(_("unavailable"))
    if role == "AXLink" and element.get("AXVisited") is True:
        states.append(_("visited"))
    if element.get("AXHasPopup") is True and role in ("AXButton", "AXMenuItem", "AXMenuButton"):
        states.append(_("subMenu"))
    return states


def position_text(element: Any) -> str:
    """"3 of 10" for rows, list items and menu items."""
    if _is_file_icon(element):
        group = element.get("AXParent")
        section = group.get("AXParent") if group is not None else None
        icons = [g for g in (section.get("AXChildren") or []) if g.get("AXIdentifier")] if section is not None else []
        index = next((i for i, g in enumerate(icons) if g == group), None)
        return _("{number} of {total}").format(number=index + 1, total=len(icons)) if index is not None else ""
    if _is_collection_item(element):
        cells = [c for c in (element.get("AXParent").get("AXChildren") or []) if c.role == "AXCell"]
        index = next((i for i, c in enumerate(cells) if c == element), None)
        return _("{number} of {total}").format(number=index + 1, total=len(cells)) if index is not None else ""
    if element.role not in ("AXRow", "AXRadioButton", "AXMenuItem", "AXCell"):
        return ""
    index = element.get("AXIndex")
    parent = element.get("AXParent")
    if parent is None:
        return ""
    siblings = parent.get("AXRows") or parent.get("AXChildren") or []
    if not isinstance(index, int):
        index = next((i for i, s in enumerate(siblings) if s == element), None)
        if index is None:
            return ""
    if element.role == "AXMenuItem":
        siblings = [s for s in siblings if s.role == "AXMenuItem"]
    return _("{number} of {total}").format(number=index + 1, total=len(siblings)) if siblings else ""


def description_text(element: Any) -> str:
    help_text = element.get("AXHelp")
    return help_text.strip() if isinstance(help_text, str) and help_text.strip() else ""


def join(parts: Iterable[Optional[str]]) -> str:
    seen, out = set(), []
    for part in parts:
        if part and part not in seen:
            seen.add(part)
            out.append(part)
    return " ".join(out)


# NVDA's object presentation settings (the reader keeps this in step with its configuration).
OPTIONS: dict = {}


def shortcut_text(element: Any) -> str:
    """A menu item's or control's shortcut key, as NVDA reports it ("command S")."""
    char = element.get("AXMenuItemCmdChar")
    if char:
        mods = element.get("AXMenuItemCmdModifiers") or 0
        names = [n for bit, n in ((4, "control"), (2, "option"), (1, "shift")) if mods & bit]
        if not mods & 8:
            names.append("command")
        return " ".join(names + [str(char)])
    keys = element.get("AXKeyShortcutsValue")
    return str(keys) if keys else ""


def object_speech(element: Any, with_description: bool = True) -> str:
    """Name, role, value, states, description, shortcut key, position: what NVDA says when focus
    lands somewhere, as the object presentation settings choose."""
    return join((
        name_text(element),
        role_text(element),
        value_text(element),
        *state_texts(element),
        description_text(element) if with_description and OPTIONS.get("reportObjectDescriptions", True) else "",
        shortcut_text(element) if OPTIONS.get("reportKeyboardShortcuts", True) else "",
        position_text(element) if OPTIONS.get("reportObjectPositionInformation", True) else "",
    ))


def container_entry_text(element: Any) -> str:
    """What NVDA says when the browse cursor enters a container: "list with 3 items", "table"."""
    role = role_text(element)
    if element.role == "AXList":
        count = len(element.get("AXChildren") or [])
        return join((name_text(element), role, ngettext("with %s item", "with %s items", count) % count))
    if element.role in ("AXTable", "AXGrid"):
        rows = len(element.get("AXRows") or [])
        cols = len(element.get("AXColumns") or [])
        size = ""
        if rows and cols:
            size = _("with {rowCountTranslation} and {colCountTranslation}").format(
                rowCountTranslation=ngettext("{rowCount} row", "{rowCount} rows", rows).format(rowCount=rows),
                colCountTranslation=ngettext("{columnCount} column", "{columnCount} columns", cols).format(columnCount=cols))
        return join((name_text(element), role, size))
    return join((name_text(element), role))


def container_exit_text(element: Any) -> str:
    return _("out of %s") % role_text(element)


# Colour names, as NVDA's colors.RGB.name: the nearest of a set of named colours.
COLOR_NAMES = {
    "black": (0, 0, 0), "white": (255, 255, 255), "grey": (128, 128, 128), "light grey": (211, 211, 211),
    "dark grey": (64, 64, 64), "red": (255, 0, 0), "dark red": (139, 0, 0), "orange": (255, 165, 0),
    "yellow": (255, 255, 0), "green": (0, 128, 0), "light green": (144, 238, 144), "dark green": (0, 100, 0),
    "blue": (0, 0, 255), "light blue": (173, 216, 230), "dark blue": (0, 0, 139), "purple": (128, 0, 128),
    "pink": (255, 192, 203), "brown": (139, 69, 19), "cyan": (0, 255, 255), "magenta": (255, 0, 255),
}


def color_name(rgb) -> str:
    if rgb is None:
        return ""
    name = min(COLOR_NAMES, key=lambda n: sum((a - b) ** 2 for a, b in zip(COLOR_NAMES[n], rgb)))
    return _(name)


def formatting_speech(info: dict, previous: Optional[dict], settings: dict, everything: bool = False) -> str:
    """What NVDA says about formatting: everything (NVDA+F), or what changed since the last caret
    position for the kinds of formatting the settings report."""
    def wanted(key):
        return everything or settings.get(key, False)

    def changed(*keys):
        return everything or previous is None or any(info.get(k) != previous.get(k) for k in keys)
    parts = []
    if wanted("reportFontName") and info.get("font") and changed("font"):
        parts.append(info["font"])
    if wanted("reportFontSize") and info.get("size") and changed("size"):
        parts.append(_("%s pt") % f"{info['size']:g}")
    if wanted("reportFontAttributes") and changed("bold", "italic", "underline", "strikethrough",
                                                  "superscript", "subscript"):
        for key, on, off in (("bold", "bold", "no bold"), ("italic", "italic", "no italic"),
                             ("underline", "underlined", "not underlined"),
                             ("strikethrough", "strikethrough", "no strikethrough")):
            if info.get(key):
                parts.append(_(on))
            elif not everything and previous and previous.get(key):
                parts.append(_(off))
        if info.get("superscript"):
            parts.append(_("superscript"))
        if info.get("subscript"):
            parts.append(_("subscript"))
    if wanted("reportSmallCaps") and changed("smallCaps") and (info.get("smallCaps") or (previous or {}).get("smallCaps")):
        parts.append(_("small caps") if info.get("smallCaps") else _("no small caps"))
    if wanted("reportColor") and info.get("color") and changed("color", "background"):
        if info.get("background"):
            parts.append(_("{color} on {backgroundColor}").format(color=color_name(info["color"]),
                                                                    backgroundColor=color_name(info["background"])))
        else:
            parts.append(color_name(info["color"]))
    if (everything or settings.get("reportSpellingErrors", True)) and info.get("misspelled") and \
            (everything or changed("misspelled")):
        parts.append(_("spelling error"))
    return join(parts)
