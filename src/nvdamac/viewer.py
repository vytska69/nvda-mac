"""NVDA's Speech Viewer and Braille Viewer: floating windows that show what NVDA says and what it
puts on the braille display, for sighted helpers and developers."""
from __future__ import annotations

import logging
from typing import Any, Optional

log = logging.getLogger(__name__)


class LogRing(logging.Handler):
    """Keeps the latest log lines for NVDA+N > View log."""

    def __init__(self, size: int = 3000):
        super().__init__(logging.INFO)
        import collections
        self.lines = collections.deque(maxlen=size)
        self.setFormatter(logging.Formatter("%(levelname)s - %(name)s (%(asctime)s):\n%(message)s"))

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self.lines.extend(self.format(record).splitlines())
        except Exception:
            pass


log_ring = LogRing()


class TextWindow:
    """A small floating window with a read-only text view, appended to line by line."""

    MAX_CHARS = 200000

    def __init__(self, title: str, font_size: float = 13.0, braille: bool = False):
        import AppKit
        self.AppKit = AppKit
        AppKit.NSApplication.sharedApplication()
        style = (AppKit.NSWindowStyleMaskTitled | AppKit.NSWindowStyleMaskClosable | AppKit.NSWindowStyleMaskResizable
                 | AppKit.NSWindowStyleMaskUtilityWindow)
        rect = AppKit.NSMakeRect(60, 60, 520, 160 if braille else 360)
        self.window = AppKit.NSPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            rect, style, AppKit.NSBackingStoreBuffered, False)
        self.window.setTitle_(title)
        self.window.setFloatingPanel_(True)
        self.window.setHidesOnDeactivate_(False)
        self.window.setReleasedWhenClosed_(False)
        self.window.setLevel_(AppKit.NSFloatingWindowLevel)
        scroll = AppKit.NSScrollView.alloc().initWithFrame_(self.window.contentView().bounds())
        scroll.setHasVerticalScroller_(True)
        scroll.setAutoresizingMask_(AppKit.NSViewWidthSizable | AppKit.NSViewHeightSizable)
        self.text = AppKit.NSTextView.alloc().initWithFrame_(scroll.contentView().bounds())
        self.text.setEditable_(False)
        self.text.setAutoresizingMask_(AppKit.NSViewWidthSizable)
        self.text.setFont_(AppKit.NSFont.systemFontOfSize_(font_size * (2 if braille else 1)))
        scroll.setDocumentView_(self.text)
        self.window.contentView().addSubview_(scroll)
        self.window.orderFrontRegardless()

    def append(self, line: str) -> None:
        storage = self.text.textStorage()
        if storage.length() > self.MAX_CHARS:
            storage.deleteCharactersInRange_((0, storage.length() - self.MAX_CHARS // 2))
        attrs = {self.AppKit.NSFontAttributeName: self.text.font(),
                 self.AppKit.NSForegroundColorAttributeName: self.AppKit.NSColor.textColor()}
        storage.appendAttributedString_(self.AppKit.NSAttributedString.alloc().initWithString_attributes_(
            line + "\n", attrs))
        self.text.scrollRangeToVisible_((storage.length(), 0))

    def set_text(self, text: str) -> None:
        self.text.setString_(text)

    @property
    def visible(self) -> bool:
        return bool(self.window.isVisible())

    def close(self) -> None:
        self.window.close()


class Viewers:
    """The open viewers of a screen reader; it calls spoken(text) for everything said."""

    def __init__(self, reader: Any):
        self.reader = reader
        self.speech: Optional[TextWindow] = None
        self.braille: Optional[TextWindow] = None

    def toggle_speech(self) -> bool:
        from .i18n import _
        if self.speech is not None and self.speech.visible:
            self.speech.close()
            self.speech = None
            return False
        self.speech = TextWindow(_("NVDA Speech Viewer"))
        return True

    def toggle_braille(self) -> bool:
        from .i18n import _
        if self.braille is not None and self.braille.visible:
            self.braille.close()
            self.braille = None
            return False
        self.braille = TextWindow(_("NVDA Braille Viewer"), braille=True)
        return True

    def spoken(self, text: str) -> None:
        if not text:
            return
        try:
            if self.speech is not None:
                if not self.speech.visible:
                    self.speech = None
                else:
                    self.speech.append(text)
            if self.braille is not None:
                if not self.braille.visible:
                    self.braille = None
                else:
                    from . import braille, louis
                    display = self.reader.braille
                    table = display.table if display is not None else louis.resolve(
                        self.reader.conf["braille"]["translationTable"], "en")
                    cells, _positions = braille.translate(table, text)
                    self.braille.set_text(f"{cells}\n{text}")
        except Exception:
            log.exception("viewer")


class ScreenCurtain:
    """NVDA's screen curtain: every screen black, for privacy; the mouse and apps work as before."""

    def __init__(self):
        import AppKit
        AppKit.NSApplication.sharedApplication()
        self.windows = []
        for screen in AppKit.NSScreen.screens():
            w = AppKit.NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
                screen.frame(), AppKit.NSWindowStyleMaskBorderless, AppKit.NSBackingStoreBuffered, False)
            w.setBackgroundColor_(AppKit.NSColor.blackColor())
            w.setLevel_(AppKit.NSScreenSaverWindowLevel)
            w.setIgnoresMouseEvents_(True)
            w.setReleasedWhenClosed_(False)
            w.setCollectionBehavior_(AppKit.NSWindowCollectionBehaviorCanJoinAllSpaces |
                                     AppKit.NSWindowCollectionBehaviorStationary)
            w.orderFrontRegardless()
            self.windows.append(w)

    def close(self) -> None:
        for w in self.windows:
            w.close()
        self.windows = []
