"""NVDA's magnifier on macOS: a full-screen magnified view that follows the focus, the mouse or the
navigator object (whichever moved last), with NVDA's zoom steps, colour filters (normal, greyscale,
inverted), panning and the whole-screen overview.

The view is a borderless window above everything that ignores the mouse and is left out of screen
captures, so it can show a capture of what is under it.
"""
from __future__ import annotations

import logging
from typing import Any, Callable, Optional

log = logging.getLogger(__name__)

MIN_ZOOM, MAX_ZOOM, STEP = 1.0, 50.0, 0.5
FILTERS = ("normal", "grayscale", "inverted")
TRACKING = ("focus", "mouse", "navigator")


def view_rect(center: tuple[float, float], screen: tuple[float, float], zoom: float) -> tuple[float, float, float, float]:
    """The part of the screen (x, y, width, height; top-left origin) shown at a zoom around a point,
    kept inside the screen."""
    sw, sh = screen
    w, h = sw / zoom, sh / zoom
    x = min(max(center[0] - w / 2, 0), sw - w)
    y = min(max(center[1] - h / 2, 0), sh - h)
    return x, y, w, h


class Magnifier:
    def __init__(self, focus_point: Callable[[], Optional[tuple]], mouse_point: Callable[[], Optional[tuple]],
                 navigator_point: Callable[[], Optional[tuple]], zoom: float = 2.0, filter_name: str = "normal"):
        import AppKit
        self.AppKit = AppKit
        self.points = {"focus": focus_point, "mouse": mouse_point, "navigator": navigator_point}
        self.follow = {"focus": True, "mouse": True, "navigator": True}
        self.zoom, self.filter = zoom, filter_name
        self.last = {}
        self.center: tuple = (0.0, 0.0)
        self.pan = (0.0, 0.0)
        self.overview = False
        AppKit.NSApplication.sharedApplication()
        screen = AppKit.NSScreen.screens()[0].frame()
        self.screen = (screen.size.width, screen.size.height)
        self.center = (self.screen[0] / 2, self.screen[1] / 2)
        w = AppKit.NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            screen, AppKit.NSWindowStyleMaskBorderless, AppKit.NSBackingStoreBuffered, False)
        w.setLevel_(AppKit.NSScreenSaverWindowLevel - 1)
        w.setIgnoresMouseEvents_(True)
        w.setSharingType_(AppKit.NSWindowSharingNone)        # not in its own capture
        w.setReleasedWhenClosed_(False)
        w.setCollectionBehavior_(AppKit.NSWindowCollectionBehaviorCanJoinAllSpaces |
                                 AppKit.NSWindowCollectionBehaviorStationary)
        self.view = AppKit.NSImageView.alloc().initWithFrame_(w.contentView().bounds())
        self.view.setImageScaling_(AppKit.NSImageScaleAxesIndependently)
        self.view.setAutoresizingMask_(AppKit.NSViewWidthSizable | AppKit.NSViewHeightSizable)
        self.view.setWantsLayer_(True)
        w.contentView().addSubview_(self.view)
        self.window = w
        self.set_filter(filter_name)
        w.orderFrontRegardless()
        self.timer = AppKit.NSTimer.scheduledTimerWithTimeInterval_repeats_block_(1 / 20, True, lambda t: self.update())

    def set_filter(self, name: str) -> None:
        import Quartz
        self.filter = name
        filters = []
        if name == "inverted":
            filters = [Quartz.CIFilter.filterWithName_("CIColorInvert")]
        elif name == "grayscale":
            filters = [Quartz.CIFilter.filterWithName_("CIPhotoEffectMono")]
        try:
            self.view.setLayerUsesCoreImageFilters_(True)
        except Exception:
            pass
        self.view.setContentFilters_(filters)

    def _follow_point(self) -> tuple:
        newest = None
        for name, get in self.points.items():
            if not self.follow.get(name):
                continue
            try:
                point = get()
            except Exception:
                point = None
            if point is not None and point != self.last.get(name):
                self.last[name] = point
                newest = point
        return newest

    def update(self) -> None:
        import Quartz as Q
        point = self._follow_point()
        if point is not None:
            self.center, self.pan = point, (0.0, 0.0)
        zoom = 1.0 if self.overview else self.zoom
        cx, cy = self.center[0] + self.pan[0], self.center[1] + self.pan[1]
        x, y, w, h = view_rect((cx, cy), self.screen, zoom)
        image = Q.CGWindowListCreateImage(Q.CGRectMake(x, y, w, h), Q.kCGWindowListOptionOnScreenOnly,
                                          Q.kCGNullWindowID, Q.kCGWindowImageDefault)
        if image is not None:
            self.view.setImage_(self.AppKit.NSImage.alloc().initWithCGImage_size_(image, (w, h)))

    def pan_by(self, dx: float, dy: float) -> None:
        step = self.screen[0] / self.zoom / 4
        self.pan = (self.pan[0] + dx * step, self.pan[1] + dy * step)

    def close(self) -> None:
        self.timer.invalidate()
        self.window.close()
