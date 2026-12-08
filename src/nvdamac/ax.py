"""Thin wrapper over the macOS Accessibility API (AXUIElement), the counterpart of NVDA's
IAccessible/UIA layer.

Everything that talks to ApplicationServices lives here, so the rest of the screen reader works on
plain Python objects and can be tested off a Mac (tests pass fake elements with the same methods).
"""
from __future__ import annotations

from typing import Any, Optional

try:  # macOS only; the import fails elsewhere, which the tests rely on not mattering.
    import ApplicationServices as AS
except ImportError:  # pragma: no cover - exercised only off macOS
    AS = None

# Attributes that make apps expose their whole tree to an assistive client that is not VoiceOver:
# Chromium (Chrome, Edge, Brave, ...) waits for AXEnhancedUserInterface, Electron apps for
# AXManualAccessibility (its documented switch for third-party screen readers).
ENABLE_TREE_ATTRIBUTES = ("AXEnhancedUserInterface", "AXManualAccessibility")


import time as _time

_busy = {"until": 0.0}


def busy() -> bool:
    """True for a few seconds after an app was slow to answer (one loading a page): NVDA's searches
    through many elements stop early then, so NVDA stays quick to answer keys."""
    return _time.monotonic() < _busy["until"]


def trusted(prompt: bool = True) -> bool:
    """Whether this process may use the Accessibility API; with prompt, macOS asks the user."""
    options = {AS.kAXTrustedCheckOptionPrompt: bool(prompt)}
    return bool(AS.AXIsProcessTrustedWithOptions(options))


class Element:
    """One accessibility element (a window, button, text field, ...) of some application."""

    __slots__ = ("ref", "cache")

    def __init__(self, ref: Any):
        self.ref = ref
        self.cache: Optional[dict] = None

    @classmethod
    def system_wide(cls) -> "Element":
        return cls(AS.AXUIElementCreateSystemWide())

    @classmethod
    def application(cls, pid: int) -> "Element":
        return cls(AS.AXUIElementCreateApplication(pid))

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Element) and bool(AS.CFEqual(self.ref, other.ref))

    def __hash__(self) -> int:
        return int(AS.CFHash(self.ref))

    # Attributes ---------------------------------------------------------------------------
    def prefetch(self, attributes: tuple) -> None:
        """Reads several attributes in one call (one IPC round trip instead of one per attribute):
        browse mode does this for every node of a page."""
        try:
            err, values = AS.AXUIElementCopyMultipleAttributeValues(self.ref, list(attributes), 0, None)
        except Exception:
            return
        if err != 0 or values is None:
            return
        cache = {}
        for name, value in zip(attributes, values):
            if value is None or _is_ax_error(value):
                cache[name] = None
            else:
                cache[name] = _wrap(value)
        self.cache = cache

    def get(self, attribute: str, default: Any = None) -> Any:
        if self.cache is not None and attribute in self.cache:
            value = self.cache[attribute]
            return default if value is None else value
        started = _time.monotonic()
        err, value = AS.AXUIElementCopyAttributeValue(self.ref, attribute, None)
        took = _time.monotonic() - started
        if took > 0.4 or err == -25204:           # kAXErrorCannotComplete: the app did not answer
            _busy["until"] = _time.monotonic() + 3.0
        if err != 0 or value is None:
            return default
        return _wrap(value)

    def set(self, attribute: str, value: Any) -> bool:
        return AS.AXUIElementSetAttributeValue(self.ref, attribute, value) == 0

    def attribute_names(self) -> list[str]:
        err, names = AS.AXUIElementCopyAttributeNames(self.ref, None)
        return list(names) if err == 0 and names else []

    def actions(self) -> list[str]:
        err, names = AS.AXUIElementCopyActionNames(self.ref, None)
        return list(names) if err == 0 and names else []

    def action_description(self, action: str) -> str:
        """The spoken name of an action; apps' custom actions (SwiftUI .accessibilityAction, Cocoa
        accessibilityCustomActions) come as "Name:Archive\nTarget:...", the part VoiceOver reads."""
        try:
            err, text = AS.AXUIElementCopyActionDescription(self.ref, action, None)
        except Exception:
            err, text = 1, None
        if err == 0 and text:
            return str(text)
        if action.startswith("Name:"):
            return action[5:].split("\n")[0]
        return action

    def perform(self, action: str = "AXPress") -> bool:
        return AS.AXUIElementPerformAction(self.ref, action) == 0

    def pid(self) -> Optional[int]:
        err, pid = AS.AXUIElementGetPid(self.ref, None)
        return pid if err == 0 else None

    # Convenience used by the object model ---------------------------------------------------
    @property
    def role(self) -> str:
        return self.get("AXRole", "") or ""

    @property
    def subrole(self) -> str:
        return self.get("AXSubrole", "") or ""

    @property
    def parent(self) -> Optional["Element"]:
        return self.get("AXParent")

    @property
    def children(self) -> list["Element"]:
        return self.get("AXChildren", []) or []

    def focused(self) -> Optional["Element"]:
        """The focused element below this one (on the system-wide element: anywhere)."""
        return self.get("AXFocusedUIElement")

    def get_range(self, attribute: str = "AXSelectedTextRange") -> Optional[tuple[int, int]]:
        """A CFRange attribute (the selection in a text field) as (location, length)."""
        value = self.get(attribute)
        if value is None:
            return None
        try:
            ok, rng = AS.AXValueGetValue(value, AS.kAXValueCFRangeType, None)
        except Exception:
            return None
        if not ok or rng is None:
            return None
        if hasattr(rng, "location"):
            return int(rng.location), int(rng.length)
        return int(rng[0]), int(rng[1])

    def parameterized(self, attribute: str, parameter: Any) -> Any:
        err, value = AS.AXUIElementCopyParameterizedAttributeValue(self.ref, attribute, parameter, None)
        return _wrap(value) if err == 0 else None

    def line_text(self, index: int) -> Optional[str]:
        """The visual line (with soft wraps) of a text element that holds the character index."""
        line = self.parameterized("AXLineForIndex", index)
        if not isinstance(line, int):
            return None
        rng = self.parameterized("AXRangeForLine", line)
        if rng is None:
            return None
        text = self.parameterized("AXStringForRange", rng)
        return text if isinstance(text, str) else None

    def formatting(self) -> Optional[dict]:
        """Font, size, bold, italic, underline of the text at the caret (NVDA+F)."""
        rng = self.get_range("AXSelectedTextRange")
        if rng is None:
            return None
        param = AS.AXValueCreate(AS.kAXValueCFRangeType, AS.CFRangeMake(rng[0], 1))
        text = self.parameterized("AXAttributedStringForRange", param)
        if text is None or not hasattr(text, "attributesAtIndex_effectiveRange_") or text.length() == 0:
            return None
        attrs, _rng = text.attributesAtIndex_effectiveRange_(0, None)
        font = attrs.get("AXFont") or {}
        name = str(font.get("AXFontName", "") or "")
        script = attrs.get("AXSuperscript") or 0
        return {
            "color": _color_rgb(attrs.get("AXForegroundColor")),
            "background": _color_rgb(attrs.get("AXBackgroundColor")),
            "strikethrough": bool(attrs.get("AXStrikethrough")),
            "superscript": script > 0, "subscript": script < 0,
            "misspelled": bool(attrs.get("AXMarkedMisspelled") or attrs.get("AXMisspelled")),
            "font": str(font.get("AXFontFamily", "") or name),
            "size": float(font.get("AXFontSize", 0) or 0),
            "bold": any(w in name for w in ("Bold", "Black", "Heavy", "Semibold")),
            "italic": any(w in name for w in ("Italic", "Oblique")),
            "underline": bool(attrs.get("AXUnderline")),
            "smallCaps": "SmallCaps" in name or name.endswith(("SC", "-SC")) or "Small Caps" in name,
        }

    def bounds_for_range(self, start: int, length: int):
        """(x, y, width, height) on screen of a range of text (the caret's character)."""
        param = AS.AXValueCreate(AS.kAXValueCFRangeType, AS.CFRangeMake(start, max(length, 1)))
        value = self.parameterized("AXBoundsForRange", param)
        if value is None:
            return None
        ok, rect = AS.AXValueGetValue(value, AS.kAXValueCGRectType, None)
        return (rect.origin.x, rect.origin.y, rect.size.width, rect.size.height) if ok else None

    def focus(self) -> bool:
        return self.set("AXFocused", True)

    def enable_full_tree(self) -> None:
        """Ask an application element to expose everything, as it would for VoiceOver."""
        for attribute in ENABLE_TREE_ATTRIBUTES:
            self.set(attribute, True)


def _color_rgb(color: Any) -> Optional[tuple]:
    """(r, g, b) 0-255 of a CGColor from an attributed string."""
    if color is None:
        return None
    try:
        import Quartz as Q
        comps = Q.CGColorGetComponents(color)
        n = Q.CGColorGetNumberOfComponents(color)
        values = [comps[i] for i in range(n)]
    except Exception:
        return None
    if len(values) >= 3:
        return tuple(int(v * 255) for v in values[:3])
    if values:
        return (int(values[0] * 255),) * 3
    return None


def _wrap(value: Any) -> Any:
    """AXUIElementRefs (also inside lists) become Elements; everything else is left alone."""
    if AS is not None and _is_element(value):
        return Element(value)
    if isinstance(value, (list, tuple)) or type(value).__name__.startswith("__NSArray"):
        return [_wrap(v) for v in value]
    return value


def _is_ax_error(value: Any) -> bool:
    """Multiple-attribute reads return an AXValue of type kAXValueAXErrorType for missing ones."""
    try:
        return AS.CFGetTypeID(value) == AS.AXValueGetTypeID() and \
            AS.AXValueGetType(value) == AS.kAXValueAXErrorType
    except Exception:
        return False


def _is_element(value: Any) -> bool:
    try:
        return AS.CFGetTypeID(value) == AS.AXUIElementGetTypeID()
    except Exception:
        return False
