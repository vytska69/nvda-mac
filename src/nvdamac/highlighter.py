"""NVDA's Focus Highlight (vision enhancement): coloured frames on screen around the system focus
(blue), the navigator object (pink) and the browse mode cursor (yellow), for sighted helpers and
low vision users. A transparent window above everything that ignores the mouse."""
from __future__ import annotations

import logging
from typing import Callable, Optional

import objc
from AppKit import NSView

log = logging.getLogger(__name__)

COLORS = {"focus": (0.0, 0.47, 1.0), "navigator": (1.0, 0.0, 1.0), "browse": (1.0, 1.0, 0.0)}


class NVDAMacHighlightView(NSView):
    def initWithFrame_(self, frame):
        self = objc.super(NVDAMacHighlightView, self).initWithFrame_(frame)
        if self is None:
            return None
        self.rects = {}
        return self

    def isFlipped(self):
        return True                                  # top-left origin, as accessibility positions

    def drawRect_(self, _rect):
        import AppKit
        for name, frame in self.rects.items():
            if not frame:
                continue
            r, g, b = COLORS[name]
            AppKit.NSColor.colorWithCalibratedRed_green_blue_alpha_(r, g, b, 1.0).set()
            x, y, w, h = frame
            path = AppKit.NSBezierPath.bezierPathWithRect_(AppKit.NSMakeRect(x - 3, y - 3, w + 6, h + 6))
            path.setLineWidth_(4 if name == "focus" else 3)
            if name == "navigator":
                path.setLineDash_count_phase_([8.0, 4.0], 2, 0.0)
            path.stroke()


class Highlighter:
    def __init__(self, frames: dict[str, Callable[[], Optional[tuple]]]):
        import AppKit
        AppKit.NSApplication.sharedApplication()
        screen = AppKit.NSScreen.screens()[0].frame()
        self.frames = frames
        w = AppKit.NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            screen, AppKit.NSWindowStyleMaskBorderless, AppKit.NSBackingStoreBuffered, False)
        w.setOpaque_(False)
        w.setBackgroundColor_(AppKit.NSColor.clearColor())
        w.setLevel_(AppKit.NSScreenSaverWindowLevel - 2)
        w.setIgnoresMouseEvents_(True)
        w.setSharingType_(AppKit.NSWindowSharingNone)
        w.setReleasedWhenClosed_(False)
        w.setCollectionBehavior_(AppKit.NSWindowCollectionBehaviorCanJoinAllSpaces |
                                 AppKit.NSWindowCollectionBehaviorStationary)
        self.view = NVDAMacHighlightView.alloc().initWithFrame_(w.contentView().bounds())
        w.setContentView_(self.view)
        w.orderFrontRegardless()
        self.window = w
        self.timer = AppKit.NSTimer.scheduledTimerWithTimeInterval_repeats_block_(0.25, True, lambda t: self.update())

    def update(self) -> None:
        rects = {}
        for name, get in self.frames.items():
            try:
                rects[name] = get()
            except Exception:
                rects[name] = None
        if rects != self.view.rects:
            self.view.rects = rects
            self.view.setNeedsDisplay_(True)

    def close(self) -> None:
        self.timer.invalidate()
        self.window.close()
