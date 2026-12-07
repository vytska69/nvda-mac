"""macOS glue: which app is in front, its accessibility notifications, and the run loop.

NVDA's winEventHooks and IAccessibleHandler, for AXObserver: one observer per application, created
when the app first comes to the front.
"""
from __future__ import annotations

import logging

import ApplicationServices as AS
import objc
from AppKit import NSObject, NSWorkspace
from PyObjCTools import AppHelper

from .ax import Element

log = logging.getLogger(__name__)

# Application-level notifications each observer listens for.
NOTIFICATIONS = (
    "AXFocusedUIElementChanged",
    "AXFocusedWindowChanged",
    "AXValueChanged",
    "AXMenuOpened",
    "AXMenuItemSelected",
    "AXSelectedChildrenChanged",
    "AXSelectedTextChanged",
    "AXLoadComplete",
    "AXTitleChanged",
)


class Apps(NSObject):
    """Follows the frontmost application and feeds its notifications to the screen reader."""

    def initWithReader_(self, reader):
        self = objc.super(Apps, self).init()
        if self is None:
            return None
        self.reader = reader
        self.observers = {}       # pid -> AXObserver (kept alive here)
        center = NSWorkspace.sharedWorkspace().notificationCenter()
        center.addObserver_selector_name_object_(self, "activated:", "NSWorkspaceDidActivateApplicationNotification", None)
        center.addObserver_selector_name_object_(self, "terminated:", "NSWorkspaceDidTerminateApplicationNotification", None)
        return self

    @objc.python_method
    def start(self):
        app = NSWorkspace.sharedWorkspace().frontmostApplication()
        if app is not None:
            self._activate(app, announce=False)

    def activated_(self, note):
        self._activate(note.userInfo()["NSWorkspaceApplicationKey"])

    def terminated_(self, note):
        app = note.userInfo()["NSWorkspaceApplicationKey"]
        self.observers.pop(app.processIdentifier(), None)

    @objc.python_method
    def _activate(self, app, announce=True):
        pid = app.processIdentifier()
        element = Element.application(pid)
        element.enable_full_tree()
        if pid not in self.observers:
            self._observe(pid, element)
        if announce:
            self.reader.app_activated(element, app.localizedName() or "")
        focus = element.get("AXFocusedUIElement")
        if focus is not None:
            self.reader.focus_changed(focus)

    @objc.python_method
    def _observe(self, pid, element):
        err, observer = AS.AXObserverCreate(pid, self._notification, None)
        if err != 0:
            log.warning("no observer for pid %s (error %s)", pid, err)
            return
        for name in NOTIFICATIONS:
            AS.AXObserverAddNotification(observer, element.ref, name, None)
        AS.CFRunLoopAddSource(AS.CFRunLoopGetCurrent(), AS.AXObserverGetRunLoopSource(observer),
                              AS.kCFRunLoopDefaultMode)
        self.observers[pid] = observer

    @objc.python_method
    def _notification(self, observer, ref, name, refcon):
        try:
            element = Element(ref)
            if name in ("AXFocusedUIElementChanged", "AXMenuItemSelected"):
                self.reader.focus_changed(element)
            elif name == "AXFocusedWindowChanged":
                focus = element.get("AXFocusedUIElement")
                self.reader.focus_changed(focus if focus is not None else element)
            elif name == "AXValueChanged":
                self.reader.value_changed(element)
            elif name == "AXSelectedTextChanged":
                self.reader.selection_changed(element)
            elif name == "AXLoadComplete":
                self.reader.page_loaded(element)
            elif name == "AXSelectedChildrenChanged":
                selected = element.get("AXSelectedChildren") or []
                if selected:
                    self.reader.focus_changed(selected[0])
        except Exception:
            log.exception("notification %s failed", name)


def run(reader, use_keyboard=True):
    """Starts watching apps (and the keyboard) and runs until the quit command."""
    from .keyboard import CONTROL, COMMAND, OPTION, SHIFT, KeyboardTap

    apps = Apps.alloc().initWithReader_(reader)
    reader.on_quit = lambda: AppHelper.callLater(0.8, AppHelper.stopEventLoop)
    masks = {"control": CONTROL, "option": OPTION, "command": COMMAND, "shift": SHIFT}
    modifier = 0
    for part in reader.conf["keyboard"]["nvdaModifier"].split("+"):
        modifier |= masks.get(part.strip(), 0)
    tap = KeyboardTap(reader.handle_key, reader.speech.cancel, modifier or CONTROL | OPTION) if use_keyboard else None
    apps.start()
    AppHelper.runConsoleEventLoop(installInterrupt=True)
    del tap
