"""Browse mode: a web page as text read with the arrow keys, NVDA's virtual buffer.

The page's accessibility tree (an AXWebArea in Safari, Chrome, Edge, Firefox, Electron apps) is
flattened into lines as NVDA does: text and links in a paragraph share a line, headings, controls,
list items and table cells start their own. Each line holds segments (a run of text, a link, an
image, a control) so quick navigation lands on an element and line speech names the elements in it
("Read link docs for more"). The caret is an offset in the joined text: the arrows read by line,
character and word. Works on any element-like objects, so it is tested with fakes.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Optional

from .i18n import _, ngettext
from .presentation import (LANDMARKS, container_entry_text, container_exit_text, descendant_text,
                           heading_level, join, name_text, object_speech, role_text, state_texts,
                           value_text)

MAX_NODES = 8000
# Read together for every node when the page is flattened.
PREFETCH = ("AXRole", "AXSubrole", "AXValue", "AXTitle", "AXDescription", "AXChildren", "AXVisited",
            "AXEnabled", "AXRoleDescription", "AXTitleUIElement", "AXSelected", "AXExpanded", "AXRequired",
            "AXValueDescription", "AXHelp")

CONTAINER_ROLES = ("AXList", "AXTable", "AXGrid", "AXOutline")
CONTROL_ROLES = ("AXButton", "AXCheckBox", "AXRadioButton", "AXTextField", "AXTextArea", "AXComboBox",
                 "AXPopUpButton", "AXMenuButton", "AXSlider", "AXIncrementor", "AXDateField",
                 "AXColorWell", "AXDisclosureTriangle", "AXProgressIndicator", "AXLevelIndicator")
EDIT_ROLES = ("AXTextField", "AXTextArea", "AXComboBox", "AXDateField")
INLINE_ROLES = ("AXStaticText", "AXLink", "AXImage")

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
    "n": ("notLinkBlock", "no more text after a block of links", "no more text before a block of links"),
    "p": ("textParagraph", "no next text paragraph", "no previous text paragraph"),
}
CONTROL_KINDS = {"link", "formField", "button", "edit", "comboBox", "checkBox", "radioButton", "graphic"}
for _level in range(1, 7):
    QUICK_NAV[str(_level)] = (f"heading{_level}", "No next heading at level {i}", "No previous heading at level {i}")

# Elements list (NVDA+F7): the element types it offers, NVDA's labels.
ELEMENT_TYPES = (("link", "links"), ("heading", "headings"), ("formField", "form fields"),
                 ("button", "buttons"), ("landmark", "landmarks"))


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
    _("Top"); _("Bottom"); _("blank"); _("Not in a table cell"); _("Edge of table")
    _("row %s"); _("column %s"); _("links"); _("headings"); _("form fields"); _("buttons")
    _("landmarks"); _('text "%s" not found')


@dataclass
class Segment:
    start: int                    # offset in the line's text
    end: int
    element: Any
    kinds: set = field(default_factory=set)
    prefix: str = ""              # spoken before the text ("link", "heading level 2")
    suffix: str = ""              # spoken after it (states, value)
    cell: Any = None              # the table cell it is in
    table: Any = None


# NVDA's document formatting settings that change what browse mode says (the reader keeps this in
# step with its configuration): reportHeadings, reportLinks, reportGraphics, reportLists,
# reportTables, reportLandmarks.
FORMATTING: dict = {}


def _reported(kind: str) -> bool:
    return FORMATTING.get(kind, True)


@dataclass
class Line:
    text: str
    segments: list = field(default_factory=list)
    containers: tuple = ()        # list/table/landmark ancestors, outermost first

    @property
    def element(self) -> Any:
        return self.segments[0].element if self.segments else None

    @property
    def kinds(self) -> set:
        return set().union(*(s.kinds for s in self.segments)) if self.segments else set()

    def speech(self) -> str:
        parts = []
        for seg in self.segments:
            prefix = seg.prefix
            if "graphic" in seg.kinds and not _reported("reportGraphics"):
                continue
            if ("heading" in seg.kinds and not _reported("reportHeadings")) or \
                    ("link" in seg.kinds and not _reported("reportLinks")) or \
                    ("graphic" in seg.kinds and not _reported("reportGraphics")):
                prefix = ""
            parts.append(join((prefix, self.text[seg.start:seg.end].strip(), seg.suffix)))
        return join(parts) if parts else self.text

    def segment_at(self, offset: int) -> Optional[Segment]:
        for seg in self.segments:
            if seg.start <= offset < max(seg.end, seg.start + 1):
                return seg
        return self.segments[-1] if self.segments else None


def _kinds(node: Any) -> set:
    from .mathspeech import is_math
    if is_math(node):
        return {"math"}
    return _kinds_of(node)


def _kinds_of(node: Any) -> set:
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
    elif role == "AXSplitter" or subrole == "AXContentSeparator":
        kinds.add("separator")
    elif subrole == "AXBlockquote" or role == "AXBlockquote":
        kinds.add("blockQuote")
    elif role in ("AXGroup",) and subrole in ("AXEmbeddedObject",):
        kinds.add("embeddedObject")
    if role in CONTROL_ROLES:
        kinds.add("formField")
        if role in ("AXButton", "AXMenuButton"):
            kinds.add("button")
        if role in EDIT_ROLES:
            kinds.add("edit")
        if role in ("AXComboBox", "AXPopUpButton"):
            kinds.add("comboBox")
        if role == "AXCheckBox":
            kinds.add("checkBox")
        if role == "AXRadioButton":
            kinds.add("radioButton")
    if role == "AXWebArea":
        kinds.add("frame")
    return kinds


def is_container(node: Any) -> bool:
    return node.role in CONTAINER_ROLES or node.subrole in LANDMARKS


class _Builder:
    """Walks the tree once, collecting lines of segments."""

    def __init__(self, max_nodes: int):
        self.lines: list[Line] = []
        self.parts: list[tuple[str, Segment]] = []     # the line being built
        self.containers: tuple = ()
        self.line_containers: tuple = ()
        self.pending_kinds: set = set()                 # "listItem" for the next line
        self.cell = self.table = None
        self.count, self.max_nodes = 0, max_nodes

    def flush(self) -> None:
        if not self.parts:
            return
        text, segments = "", []
        for piece, seg in self.parts:
            if text and not text.endswith(" ") and not piece.startswith(" "):
                text += " "
            seg.start, seg.end = len(text), len(text) + len(piece)
            text += piece
            segments.append(seg)
        if text.strip() or any(s.prefix for s in segments):
            if self.pending_kinds:
                segments[0].kinds |= self.pending_kinds
                self.pending_kinds = set()
            self.lines.append(Line(text, segments, self.line_containers))
        self.parts = []

    def add(self, piece: str, node: Any, prefix: str = "", suffix: str = "", block: bool = False) -> None:
        if block:
            self.flush()
        if not self.parts:
            self.line_containers = self.containers
        seg = Segment(0, 0, node, _kinds(node), prefix, suffix, self.cell, self.table)
        self.parts.append((piece, seg))
        if block:
            self.flush()

    def walk(self, node: Any) -> None:
        self.count += 1
        if self.count > self.max_nodes:
            return
        if hasattr(node, "prefetch"):
            node.prefetch(PREFETCH)
        role, subrole = node.role, node.subrole
        from .mathspeech import is_math
        if is_math(node):
            # A formula is one piece of the line, read as words; Enter opens it part by part.
            from .mathspeech import speak
            self.add(speak(node) or name_text(node), node, prefix=_("math"))
            return
        if role == "AXStaticText":
            value = str(node.get("AXValue", "") or "")
            if value.strip():
                self.add(value.strip(), node)
        elif role == "AXLink":
            text = name_text(node) or descendant_text(node)
            self.add(text, node, prefix=join((role_text(node), *state_texts(node))))
        elif role == "AXImage":
            self.add(name_text(node), node, prefix=role_text(node))
        elif role == "AXHeading":
            text = name_text(node) or descendant_text(node)
            self.add(text, node, prefix=role_text(node), block=True)
        elif role in CONTROL_ROLES:
            # The text is what the arrows read over; the line speaks as NVDA reads a control.
            self.add(join((name_text(node), value_text(node))), node, prefix=role_text(node), block=True)
            if self.lines and self.lines[-1].segments[-1].element is node:
                self.lines[-1]._speech_override = object_speech(node, with_description=False)
        elif is_container(node):
            self.flush()
            outer = self.containers
            self.containers = outer + (node,)
            first = len(self.lines)
            kind = "landmark" if subrole in LANDMARKS else ("table" if role in ("AXTable", "AXGrid") else "list")
            outer_table, outer_cell = self.table, self.cell
            if role in ("AXTable", "AXGrid"):
                self.table = node
            for child in node.get("AXChildren") or []:
                if role == "AXList":
                    self.flush()
                    self.pending_kinds = {"listItem"}
                self.walk(child)
                if role == "AXList":
                    self.flush()
            self.flush()
            self.pending_kinds = set()
            if len(self.lines) > first:
                self.lines[first].segments[0].kinds.add(kind)
            self.containers = outer
            self.table, self.cell = outer_table, outer_cell
        elif role == "AXCell":
            self.flush()
            outer = self.cell
            self.cell = node
            before = len(self.lines)
            for child in node.get("AXChildren") or []:
                self.walk(child)
            self.flush()
            if len(self.lines) == before:          # an empty cell still gets a line, as in NVDA
                self.add("", node, prefix=_("blank"), block=True)
            self.cell = outer
        else:
            block = role in ("AXGroup", "AXRow", "AXParagraph", "AXWebArea", "AXSplitter", "AXList") or \
                role not in INLINE_ROLES
            if block:
                self.flush()
            for child in node.get("AXChildren") or []:
                self.walk(child)
            if block:
                self.flush()


MAX_LINE_LENGTH = 100        # NVDA's "Maximum number of characters on one line"


def split_long_lines(lines: list[Line], limit: int) -> list[Line]:
    """Lines longer than the limit are broken at spaces into several, as NVDA's browse mode does;
    a piece of a link or heading keeps its role only on its first line."""
    if limit <= 0:
        return lines
    out: list[Line] = []
    for line in lines:
        if len(line.text) <= limit:
            out.append(line)
            continue
        start = 0
        text = line.text
        while start < len(text):
            end = min(start + limit, len(text))
            if end < len(text):
                space = text.rfind(" ", start, end)
                if space > start:
                    end = space + 1
            segments = []
            for seg in line.segments:
                a, b = max(seg.start, start), min(seg.end, end)
                if a < b or (seg.start == seg.end and start <= seg.start < end):
                    segments.append(Segment(a - start, b - start, seg.element, set(seg.kinds) if a == seg.start else set(),
                                            seg.prefix if a == seg.start else "", seg.suffix if b == seg.end else "",
                                            seg.cell, seg.table))
            piece = Line(text[start:end].rstrip(" ") if end < len(text) else text[start:end], segments or
                         [Segment(0, end - start, line.element)], line.containers)
            out.append(piece)
            start = end
    return out


def flatten(root: Any, max_nodes: int = MAX_NODES) -> list[Line]:
    builder = _Builder(max_nodes)
    for child in root.get("AXChildren") or []:
        builder.walk(child)
    builder.flush()
    return split_long_lines(builder.lines, MAX_LINE_LENGTH)


def line_speech(line: Line) -> str:
    return getattr(line, "_speech_override", None) or line.speech()


def cell_coordinates(cell: Any, table: Any) -> tuple[int, int]:
    """(row, column), 0-based, of a table cell."""
    rows = table.get("AXRows") or [c for c in (table.get("AXChildren") or []) if c.role == "AXRow"]
    if hasattr(cell, "get_range"):
        r, c = cell.get_range("AXRowIndexRange"), cell.get_range("AXColumnIndexRange")
        if r and c:
            return r[0], c[0]
    row = cell.get("AXParent")
    r = next((i for i, x in enumerate(rows) if x == row), 0)
    cells = (row.get("AXChildren") or []) if row is not None else []
    c = next((i for i, x in enumerate(cells) if x == cell), 0)
    return r, c


def header_text(cell: Any, table: Any, row: int, col: int, column: bool) -> str:
    """The column (or row) header of a cell, as NVDA reports when table navigation changes column
    (or row): the cell's own header elements, else the table's header for that index."""
    from .presentation import descendant_text, name_text
    attr = "AXColumnHeaderUIElements" if column else "AXRowHeaderUIElements"
    headers = cell.get(attr) or []
    if not headers:
        table_headers = table.get(attr) or []
        index = col if column else row
        if 0 <= index < len(table_headers):
            headers = [table_headers[index]]
    texts = []
    for h in headers:
        if h == cell:
            continue
        texts.append(name_text(h) or descendant_text(h))
    return join(t for t in texts if t)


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

    # Positions ----------------------------------------------------------------------------------
    @property
    def index(self) -> int:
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

    @property
    def segment(self) -> Optional[Segment]:
        line = self.current
        return line.segment_at(self.caret - self.starts[self.index]) if line else None

    @property
    def element(self) -> Any:
        seg = self.segment
        return seg.element if seg else None

    def _containers_speech(self, old: int, new: int) -> list[str]:
        if not self.lines or old == new:
            return []
        before = self.lines[old].containers if 0 <= old < len(self.lines) else ()
        after = self.lines[new].containers
        same = 0
        while same < min(len(before), len(after)) and before[same] == after[same]:
            same += 1
        def shown(c):
            if c.role in ("AXList", "AXOutline"):
                return _reported("reportLists")
            if c.role in ("AXTable", "AXGrid"):
                return _reported("reportTables")
            return _reported("reportLandmarks")
        out = [container_exit_text(c) for c in reversed(before[same:]) if shown(c)]
        out += [container_entry_text(c) for c in after[same:] if shown(c)]
        return out

    def _go_line(self, new: int) -> str:
        old = self.index
        self.caret = self.starts[new]
        return join((*self._containers_speech(old, new), line_speech(self.lines[new])))

    def _go_segment(self, i: int, seg: Segment) -> str:
        old = self.index
        self.caret = self.starts[i] + seg.start
        line = self.lines[i]
        if len(line.segments) == 1:
            text = line_speech(line)
        else:
            text = join((seg.prefix, line.text[seg.start:seg.end].strip(), seg.suffix))
        return join((*self._containers_speech(old, i), text))

    # Movement: each returns what to speak ---------------------------------------------------------
    def line(self) -> str:
        return line_speech(self.current) if self.current else _("blank")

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

    def _segments(self, forward: bool):
        """(line index, segment) after (or before) the caret, in order."""
        here = self.index
        offset = self.caret - self.starts[here] if self.lines else 0
        if forward:
            for seg in self.lines[here].segments if self.lines else []:
                if seg.start > offset:
                    yield here, seg
            for i in range(here + 1, len(self.lines)):
                for seg in self.lines[i].segments:
                    yield i, seg
        else:
            if self.lines:
                for seg in reversed(self.lines[here].segments):
                    if seg.start < offset:
                        yield here, seg
            for i in range(here - 1, -1, -1):
                for seg in reversed(self.lines[i].segments):
                    yield i, seg

    def _is_text(self, i: int) -> bool:
        line = self.lines[i]
        return bool(line.text.strip()) and not (line.kinds & CONTROL_KINDS) and "heading" not in line.kinds

    def _line_search(self, forward: bool, match) -> Optional[int]:
        indexes = range(self.index + 1, len(self.lines)) if forward else range(self.index - 1, -1, -1)
        return next((i for i in indexes if match(i)), None)

    def quick_nav(self, key: str, forward: bool) -> str:
        kind, next_error, previous_error = QUICK_NAV[key]
        found = None
        if kind == "textParagraph":            # NVDA's P: a line of text with a sentence or more
            found = self._line_search(forward, lambda i: self._is_text(i) and len(self.lines[i].text.split()) >= 3)
        elif kind == "notLinkBlock":           # NVDA's N: the text after (before) a block of links
            def after_links(i):
                j = i - 1 if forward else i + 1
                return self._is_text(i) and 0 <= j < len(self.lines) and "link" in self.lines[j].kinds
            found = self._line_search(forward, after_links)
        if kind in ("textParagraph", "notLinkBlock"):
            if found is not None:
                return self._go_line(found)
            return _(next_error if forward else previous_error)
        for i, seg in self._segments(forward):
            if kind in seg.kinds:
                return self._go_segment(i, seg)
        error = next_error if forward else previous_error
        return _(error).format(i=key) if "{i}" in error else _(error)

    def move_to(self, element: Any) -> bool:
        """Puts the caret on an element (focus moved there, e.g. by Tab)."""
        for i, line in enumerate(self.lines):
            for seg in line.segments:
                if seg.element == element:
                    self.caret = self.starts[i] + seg.start
                    return True
        return False

    def position(self) -> tuple:
        """Where the caret is, in terms that survive a rebuild: (element, offset in it, line text, line number)."""
        seg, line = self.segment, self.current
        if line is None:
            return None, 0, "", 0
        offset = self.caret - self.starts[self.index]
        return (seg.element if seg else None, offset - (seg.start if seg else 0), line.text, self.index)

    def restore(self, position: tuple) -> None:
        """Puts the caret back where position() was taken, in a rebuilt buffer (NVDA keeps the caret
        on the same content when a page changes)."""
        element, inside, text, index = position
        if element is not None:
            for i, line in enumerate(self.lines):
                for seg in line.segments:
                    if seg.element == element:
                        self.caret = self.starts[i] + seg.start + min(inside, max(seg.end - seg.start - 1, 0))
                        return
        if text:
            matches = [i for i, line in enumerate(self.lines) if line.text == text]
            if matches:
                self.caret = self.starts[min(matches, key=lambda i: abs(i - index))]
                return
        if self.lines:
            self.caret = self.starts[min(index, len(self.lines) - 1)]

    def container_move(self, forward: bool) -> Optional[str]:
        """NVDA's comma / Shift+comma: past the end (to the start) of the list, table or landmark
        the caret is in."""
        here = self.current
        if here is None or not here.containers:
            return None
        inner = here.containers[-1]
        if forward:
            target = self._line_search(True, lambda i: inner not in self.lines[i].containers)
        else:
            i = self.index
            while i > 0 and inner in self.lines[i - 1].containers:
                i -= 1
            target = i
        if target is None:
            return None
        return self._go_line(target)

    # Selection (Shift+arrows) and copy, as NVDA's browse mode -----------------------------------
    anchor: Optional[int] = None

    def selection(self) -> tuple[int, int]:
        if self.anchor is None:
            return self.caret, self.caret
        return min(self.anchor, self.caret), max(self.anchor, self.caret)

    def selected_text(self) -> str:
        a, b = self.selection()
        return self.text[a:b]

    def select(self, move) -> str:
        """Extends the selection with a caret move; returns the text that changed."""
        if self.anchor is None:
            self.anchor = self.caret
        before = self.caret
        move()
        a, b = sorted((before, self.caret))
        return self.text[a:b]

    def select_all(self) -> str:
        self.anchor, self.caret = 0, len(self.text)
        return self.text

    def lines_from_caret(self) -> list[tuple[int, str]]:
        return [(i, line_speech(self.lines[i])) for i in range(self.index, len(self.lines))]

    def go_to_index(self, i: int) -> None:
        if 0 <= i < len(self.lines):
            self.caret = self.starts[i]

    # Tables -------------------------------------------------------------------------------------
    def table_move(self, d_row: int, d_col: int) -> str:
        """NVDA's table navigation: to the cell next to the current one in a direction."""
        seg = self.segment
        if seg is None or seg.cell is None or seg.table is None:
            return _("Not in a table cell")
        row, col = cell_coordinates(seg.cell, seg.table)
        target = (row + d_row, col + d_col)
        for i, line in enumerate(self.lines):
            for s in line.segments:
                if s.table == seg.table and s.cell is not None and s.cell != seg.cell and \
                        cell_coordinates(s.cell, s.table) == target:
                    self.caret = self.starts[i] + s.start
                    header = ""
                    if d_col:
                        header = join((header_text(s.cell, s.table, *target, column=True),
                                       _("column %s") % (target[1] + 1)))
                    elif d_row:
                        header = join((header_text(s.cell, s.table, *target, column=False),
                                       _("row %s") % (target[0] + 1)))
                    return join((header, self._cell_text(s.cell)))
        return _("Edge of table")

    def _cell_text(self, cell: Any) -> str:
        return join(line_speech(l) for l in self.lines if l.segments and l.segments[0].cell == cell)

    # Elements list and find -----------------------------------------------------------------------
    def elements(self, kind: str) -> list[tuple[str, int, Segment]]:
        """(label, line index, segment) of each element of a kind, for the elements list."""
        out = []
        for i, line in enumerate(self.lines):
            for seg in line.segments:
                if kind in seg.kinds:
                    text = line.text[seg.start:seg.end].strip() or line_speech(line)
                    if kind == "heading":
                        level = next((k[-1] for k in seg.kinds if k.startswith("heading") and k[-1].isdigit()), "")
                        text = f"{level} {text}".strip()
                    elif kind == "landmark":
                        text = join(container_entry_text(c) for c in line.containers[-1:]) or text
                    out.append((text, i, seg))
        return out

    def go_to(self, i: int, seg: Segment) -> str:
        return self._go_segment(i, seg)

    def find(self, text: str, forward: bool = True) -> Optional[str]:
        if not text:
            return None
        haystack, needle = self.text.lower(), text.lower()
        pos = haystack.find(needle, self.caret + 1) if forward else haystack.rfind(needle, 0, self.caret)
        if pos < 0:
            return None
        old = self.index
        self.caret = pos
        return join((*self._containers_speech(old, self.index), line_speech(self.current)))


def web_area_of(element: Any, limit: int = 60) -> Optional[Any]:
    """The AXWebArea an element is in, if it is in a web page."""
    node = element
    for _i in range(limit):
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
