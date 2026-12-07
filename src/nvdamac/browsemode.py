"""Browse mode: a web page as text read with the arrow keys, NVDA's virtual buffer.

The page's accessibility tree (an AXWebArea in Safari, Chrome, Edge, Firefox, Electron apps) is
flattened into lines: one per heading, link, control, image and run of text. The caret is an offset
in the joined text, so arrows read by line, character and word as in NVDA, and the quick
navigation keys (H, K, F, ...) jump between lines of a kind. Works on any element-like objects, so
it is tested with fakes.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from .i18n import _
from .presentation import (LANDMARKS, container_entry_text, container_exit_text, descendant_text,
                           heading_level, join, name_text, object_speech, role_text, state_texts)

MAX_NODES = 6000

CONTAINER_ROLES = ("AXList", "AXTable", "AXGrid", "AXOutline")
CONTROL_ROLES = ("AXButton", "AXCheckBox", "AXRadioButton", "AXTextField", "AXTextArea", "AXComboBox",
                 "AXPopUpButton", "AXMenuButton", "AXSlider", "AXIncrementor", "AXDateField",
                 "AXColorWell", "AXDisclosureTriangle", "AXProgressIndicator", "AXLevelIndicator")
EDIT_ROLES = ("AXTextField", "AXTextArea", "AXComboBox", "AXDateField")

# Quick navigation: key -> (kind, NVDA's "no next"/"no previous" messages).
QUICK_NAV = {
    "h": ("heading", "no next heading", "no previous heading"),
    "k": ("link", "no next link", "no previous link"),
    "u": ("unvisitedLink", "no next unvisited link", "no previous unvisited link"),
    "v": ("visitedLink", "no next visited link", "no previous visited link"),
    "f": ("formField", "no next form field", "no previous form field"),
    "b": ("button", "no next button", "no previous button"),
    "e": ("edit", "no next edit field", "no previous edit field"),
    "t": ("table", "no next table", "no previous table"),
    "l": ("list", "no next list", "no previous list"),
    "i": ("listItem", "no next list item", "no previous list item"),
    "g": ("graphic", "no next graphic", "no previous graphic"),
    "c": ("comboBox", "no next combo box", "no previous combo box"),
    "x": ("checkBox", "no next check box", "no previous check box"),
    "r": ("radioButton", "no next radio button", "no previous radio button"),
    "d": ("landmark", "no next landmark", "no previous landmark"),
    "s": ("separator", "no next separator", "no previous separator"),
    "m": ("frame", "no next frame", "no previous frame"),
    "q": ("blockQuote", "no next block quote", "no previous block quote"),
    "o": ("embeddedObject", "no next embedded object", "no previous embedded object"),
}
for _level in range(1, 7):
    QUICK_NAV[str(_level)] = (f"heading{_level}", "No next heading at level {i}", "No previous heading at level {i}")


def _translate_all() -> None:
    """Never called: lists the messages above for tools/import_nvda_locale.py."""
    _("no next heading"); _("no previous heading"); _("no next link"); _("no previous link")
    _("no next unvisited link"); _("no previous unvisited link"); _("no next visited link")
    _("no previous visited link"); _("no next form field"); _("no previous form field")
    _("no next button"); _("no previous button"); _("no next edit field"); _("no previous edit field")
    _("no next table"); _("no previous table"); _("no next list"); _("no previous list")
    _("no next list item"); _("no previous list item"); _("no next graphic"); _("no previous graphic")
    _("no next combo box"); _("no previous combo box"); _("no next check box"); _("no previous check box")
    _("no next radio button"); _("no previous radio button"); _("no next landmark")
    _("no previous landmark"); _("no next separator"); _("no previous separator"); _("no next frame")
    _("no previous frame"); _("no next block quote"); _("no previous block quote")
    _("no next embedded object"); _("no previous embedded object")
    _("No next heading at level {i}"); _("No previous heading at level {i}")
    _("Top"); _("Bottom"); _("blank")


@dataclass
class Line:
    text: str
    element: Any
    kinds: set = field(default_factory=set)
    containers: tuple = ()        # (element, ...) list/table/landmark ancestors, outermost first


def _kinds(node: Any) -> set:
    role, subrole = node.role, node.subrole
    kinds = set()
    if role == "AXHeading":
        kinds.add("heading")
        level = heading_level(node)
        if level:
            kinds.add(f"heading{level}")
    elif role == "AXLink":
        kinds.add("link")
        kinds.add("visitedLink" if node.get("AXVisited") is True else "unvisitedLink")
    elif role == "AXImage":
        kinds.add("graphic")
    elif role in ("AXSplitter",) or subrole == "AXContentSeparator":
        kinds.add("separator")
    elif role in ("AXGroup",) and subrole == "AXBlockquote":
        kinds.add("blockQuote")
    if role in CONTROL_ROLES:
        kinds.add("formField")
        if role == "AXButton" or role == "AXMenuButton":
            kinds.add("button")
        if role in EDIT_ROLES:
            kinds.add("edit")
        if role in ("AXComboBox", "AXPopUpButton"):
            kinds.add("comboBox")
        if role == "AXCheckBox":
            kinds.add("checkBox")
        if role == "AXRadioButton":
            kinds.add("radioButton")
    if role in ("AXWebArea",) or subrole in ("AXFrame",):
        kinds.add("frame")
    return kinds


def line_text(node: Any) -> str:
    """How a line reads in browse mode: the role first for headings and links, as NVDA does."""
    role = node.role
    if role == "AXStaticText":
        return str(node.get("AXValue", "") or "").strip()
    if role in ("AXHeading", "AXLink"):
        return join((role_text(node), *state_texts(node), name_text(node) or descendant_text(node)))
    if role == "AXImage":
        return join((role_text(node), name_text(node)))
    return object_speech(node, with_description=False)


def is_container(node: Any) -> bool:
    return node.role in CONTAINER_ROLES or node.subrole in LANDMARKS


def flatten(root: Any, max_nodes: int = MAX_NODES) -> list[Line]:
    """The page's lines, in reading order."""
    lines: list[Line] = []
    count = 0

    def add(node: Any, containers: tuple, extra_kinds: set) -> None:
        text = line_text(node)
        if text:
            lines.append(Line(text, node, _kinds(node) | extra_kinds, containers))

    def walk(node: Any, containers: tuple, extra_kinds: set) -> None:
        nonlocal count
        count += 1
        if count > max_nodes:
            return
        role = node.role
        if is_container(node):
            containers = containers + (node,)
            first = len(lines)
            kind = "landmark" if node.subrole in LANDMARKS else ("table" if role in ("AXTable", "AXGrid") else "list")
            for i, child in enumerate(node.get("AXChildren") or []):
                walk(child, containers, {"listItem"} if role == "AXList" else set())
            if len(lines) > first:
                lines[first].kinds.add(kind)
            return
        if role in ("AXStaticText", "AXHeading", "AXLink", "AXImage") or role in CONTROL_ROLES:
            add(node, containers, extra_kinds)
            return
        start = len(lines)
        for child in node.get("AXChildren") or []:
            walk(child, containers, extra_kinds if len(lines) == start else set())
            if len(lines) > start:
                extra_kinds = set()

    for child in root.get("AXChildren") or []:
        walk(child, (), set())
    return lines


class Buffer:
    """The flattened page and the browse cursor in it."""

    def __init__(self, root: Any, lines: Optional[list[Line]] = None):
        self.root = root
        self.lines = lines if lines is not None else flatten(root)
        self.starts: list[int] = []
        pos = 0
        for line in self.lines:
            self.starts.append(pos)
            pos += len(line.text) + 1
        self.text = "\n".join(line.text for line in self.lines)
        self.caret = 0

    # Positions --------------------------------------------------------------------------------
    @property
    def index(self) -> int:
        """The line the caret is on."""
        lo, hi = 0, len(self.starts) - 1
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if self.starts[mid] <= self.caret:
                lo = mid
            else:
                hi = mid - 1
        return max(lo, 0)

    @property
    def current(self) -> Optional[Line]:
        return self.lines[self.index] if self.lines else None

    def _containers_speech(self, old: int, new: int) -> list[str]:
        if not self.lines or old == new:
            return []
        before = self.lines[old].containers if 0 <= old < len(self.lines) else ()
        after = self.lines[new].containers
        same = 0
        while same < min(len(before), len(after)) and before[same] == after[same]:
            same += 1
        out = [container_exit_text(c) for c in reversed(before[same:])]
        out += [container_entry_text(c) for c in after[same:]]
        return out

    def _go_line(self, new: int) -> str:
        old = self.index
        self.caret = self.starts[new]
        return join((*self._containers_speech(old, new), self.lines[new].text))

    # Movement: each returns what to speak -----------------------------------------------------
    def line(self) -> str:
        return self.current.text if self.current else _("blank")

    def next_line(self) -> str:
        if not self.lines:
            return _("blank")
        if self.index + 1 >= len(self.lines):
            return _("Bottom")
        return self._go_line(self.index + 1)

    def previous_line(self) -> str:
        if not self.lines:
            return _("blank")
        if self.index == 0:
            return _("Top")
        return self._go_line(self.index - 1)

    def top(self) -> str:
        return self._go_line(0) if self.lines else _("blank")

    def bottom(self) -> str:
        return self._go_line(len(self.lines) - 1) if self.lines else _("blank")

    def char(self) -> str:
        return self.text[self.caret] if self.caret < len(self.text) else ""

    def next_char(self) -> Optional[str]:
        if self.caret + 1 >= len(self.text):
            return None
        old = self.index
        self.caret += 1
        return self._char_with_containers(old)

    def previous_char(self) -> Optional[str]:
        if self.caret == 0:
            return None
        old = self.index
        self.caret -= 1
        return self._char_with_containers(old)

    def _char_with_containers(self, old: int) -> str:
        prefix = self._containers_speech(old, self.index) if old != self.index else []
        return "\x00".join((*prefix, self.char())) if prefix else self.char()

    _WORD = re.compile(r"\w+|[^\w\s]+", re.UNICODE)

    def word(self) -> str:
        for m in self._WORD.finditer(self.text):
            if m.start() <= self.caret < m.end():
                return m.group(0)
        return ""

    def next_word(self) -> Optional[str]:
        for m in self._WORD.finditer(self.text):
            if m.start() > self.caret:
                self.caret = m.start()
                return m.group(0)
        return None

    def previous_word(self) -> Optional[str]:
        prev = None
        for m in self._WORD.finditer(self.text):
            if m.start() >= self.caret:
                break
            prev = m
        if prev is None:
            return None
        self.caret = prev.start()
        return prev.group(0)

    def quick_nav(self, key: str, forward: bool) -> str:
        kind, next_error, previous_error = QUICK_NAV[key]
        indices = range(self.index + 1, len(self.lines)) if forward else range(self.index - 1, -1, -1)
        for i in indices:
            if kind in self.lines[i].kinds:
                return self._go_line(i)
        error = next_error if forward else previous_error
        return _(error).format(i=key) if "{i}" in error else _(error)

    def move_to(self, element: Any) -> bool:
        """Puts the caret on the line of an element (focus moved there, e.g. by Tab)."""
        for i, line in enumerate(self.lines):
            if line.element == element:
                self.caret = self.starts[i]
                return True
        return False

    def lines_from_caret(self) -> list[tuple[int, str]]:
        return [(i, self.lines[i].text) for i in range(self.index, len(self.lines))]

    def go_to_index(self, i: int) -> None:
        if 0 <= i < len(self.lines):
            self.caret = self.starts[i]


def web_area_of(element: Any, limit: int = 60) -> Optional[Any]:
    """The AXWebArea an element is in, if it is in a web page."""
    node = element
    for _ in range(limit):
        if node is None:
            return None
        if node.role == "AXWebArea":
            return node
        node = node.get("AXParent")
    return None


def is_focus_mode_element(element: Any) -> bool:
    """Elements that need focus mode (typing goes to them): edits, combo boxes, sliders..."""
    return element.role in EDIT_ROLES or element.role in ("AXSlider", "AXIncrementor") or \
        element.subrole in ("AXApplicationGroup",)
