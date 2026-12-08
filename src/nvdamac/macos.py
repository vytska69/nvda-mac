"""macOS glue: which app is in front, its accessibility notifications, and the run loop.

NVDA's winEventHooks and IAccessibleHandler, for AXObserver: one observer per application, created
when the app first comes to the front.
"""
from __future__ import annotations

import logging
import os

import ApplicationServices as AS
import objc
from AppKit import NSObject, NSWorkspace
from PyObjCTools import AppHelper

from .ax import Element
from .i18n import _

log = logging.getLogger(__name__)

# Application-level notifications each observer listens for.
NOTIFICATIONS = (
    "AXFocusedUIElementChanged",
    "AXFocusedWindowChanged",
    "AXValueChanged",
    "AXMenuOpened",
    "AXMenuClosed",
    "AXMenuItemSelected",
    "AXSelectedChildrenChanged",
    "AXSelectedTextChanged",
    "AXLoadComplete",
    "AXTitleChanged",
    "AXLiveRegionChanged",
    "AXAnnouncementRequested",
    "AXLayoutChanged",
    "AXRowCountChanged",
    "AXWindowCreated",
    "AXHelpTagCreated",
    "AXSelectedRowsChanged",
    "AXSelectedCellsChanged",
)


# AXObserver callbacks must be PyObjC closures made with callbackFor; they hand the notification to
# the one Apps object (a bound method of it is not accepted: "Callable argument is not a PyObjC closure").
_apps = None


@objc.callbackFor(AS.AXObserverCreateWithInfoCallback)
def _info_callback(observer, ref, name, info, refcon):
    if _apps is not None:
        _apps._notification_info(observer, ref, name, info, refcon)


@objc.callbackFor(AS.AXObserverCreate)
def _plain_callback(observer, ref, name, refcon):
    if _apps is not None:
        _apps._notification(observer, ref, name, refcon)


def AppKit_NSApp():
    from AppKit import NSApplication
    return NSApplication.sharedApplication()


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
        self._observe_system()
        app = NSWorkspace.sharedWorkspace().frontmostApplication()
        if app is not None:
            self._activate(app, announce=False)

    @objc.python_method
    def _observe_system(self):
        # macOS's own places (status menus, Control Center, Notification Center, the Dock, Spotlight)
        # are separate processes that are never frontmost: follow them all the time.
        from AppKit import NSRunningApplication
        from .system import NOTIFICATION_CENTER, SYSTEM_UI
        self.notification_pids = set()
        for bundle_id in SYSTEM_UI:
            for running in NSRunningApplication.runningApplicationsWithBundleIdentifier_(bundle_id) or []:
                pid = running.processIdentifier()
                if pid not in self.observers:
                    self._observe(pid, Element.application(pid))
                if bundle_id == NOTIFICATION_CENTER:
                    self.notification_pids.add(pid)

    def activated_(self, note):
        self._activate(note.userInfo()["NSWorkspaceApplicationKey"])

    def terminated_(self, note):
        app = note.userInfo()["NSWorkspaceApplicationKey"]
        self.observers.pop(app.processIdentifier(), None)

    @objc.python_method
    def _activate(self, app, announce=True):
        self._observe_system()                 # a system process may have restarted (Dock, Control Center)
        pid = app.processIdentifier()
        if pid == os.getpid():
            return                        # NVDA's own window or menu: spoken by NVDA itself
        element = Element.application(pid)
        element.enable_full_tree()
        if pid not in self.observers:
            self._observe(pid, element)
        if announce:
            url = app.executableURL()
            module = url.lastPathComponent().split(".")[0] if url is not None else ""
            self.reader.app_activated(element, app.localizedName() or "", module)
        focus = element.get("AXFocusedUIElement")
        if focus is not None:
            if focus.role in ("AXOutline", "AXTable", "AXList"):
                # Some apps (System Settings) report their sidebar as focused when they come to the front
                # while the keyboard is not really there yet: the arrows did nothing until Tab. Give it
                # the keyboard for real.
                focus.set("AXFocused", True)
            self.reader.focus_changed(focus)
        elif announce:
            window = element.get("AXFocusedWindow") or element.get("AXMainWindow")
            if window is not None:
                self.reader.check_accessible(window)

    @objc.python_method
    def _observe(self, pid, element):
        # The info callback also gets the notification's userInfo (an announcement's text).
        global _apps
        _apps = self
        try:
            err, observer = AS.AXObserverCreateWithInfoCallback(pid, _info_callback, None)
        except Exception:
            log.debug("info callback", exc_info=True)
            err, observer = AS.AXObserverCreate(pid, _plain_callback, None)
        if err != 0:
            log.warning("no observer for pid %s (error %s)", pid, err)
            return
        for name in NOTIFICATIONS:
            AS.AXObserverAddNotification(observer, element.ref, name, None)
        AS.CFRunLoopAddSource(AS.CFRunLoopGetCurrent(), AS.AXObserverGetRunLoopSource(observer),
                              AS.kCFRunLoopDefaultMode)
        self.observers[pid] = observer

    @objc.python_method
    def _notification_info(self, observer, ref, name, info, refcon):
        if name == "AXAnnouncementRequested":
            text = info.get("AXAnnouncementKey") if info is not None else None
            self.reader.announce(str(text) if text else "")
            return
        self._notification(observer, ref, name, refcon)

    @objc.python_method
    def _notification(self, observer, ref, name, refcon):
        try:
            element = Element(ref)
            if name == "AXHelpTagCreated" or (name == "AXWindowCreated" and element.role == "AXHelpTag"):
                self.reader.tooltip_shown(element)
                return
            if name == "AXWindowCreated":
                err, pid = AS.AXUIElementGetPid(ref, None)
                if err == 0 and pid in getattr(self, "notification_pids", ()):
                    self.reader.notification_banner(element)
                return
            if name == "AXMenuOpened":
                self.reader.menu_opened(element)
                return
            if name == "AXMenuClosed":
                self.reader.menu_closed(element)
                return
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
            elif name == "AXLiveRegionChanged":
                self.reader.live_region_changed(element)
                self.reader.content_changed(element)
            elif name in ("AXLayoutChanged", "AXRowCountChanged"):
                self.reader.content_changed(element)
            elif name in ("AXSelectedRowsChanged", "AXSelectedCellsChanged"):
                # A list's or sidebar's selection moved (System Settings, Finder, Mail): read the
                # selected row when that list has the focus, as NVDA reads list items.
                attr = "AXSelectedRows" if name == "AXSelectedRowsChanged" else "AXSelectedCells"
                self.reader.selection_moved(element, element.get(attr) or [])
            elif name == "AXSelectedChildrenChanged":
                selected = element.get("AXSelectedChildren") or []
                if selected:
                    self.reader.focus_changed(selected[0])
        except Exception:
            log.exception("notification %s failed", name)


class Mouse:
    """Mouse tracking: what is under the pointer, read when the pointer rests on something new."""

    def __init__(self, reader):
        from AppKit import NSEvent, NSEventMaskMouseMoved, NSScreen

        self.reader = reader
        self.system = AS.AXUIElementCreateSystemWide()
        self.NSEvent, self.NSScreen = NSEvent, NSScreen
        self.pending = False
        self.monitor = NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(NSEventMaskMouseMoved, self._moved)

    def _moved(self, event):
        if self.reader.conf["mouse"].get("audioCoordinatesOnMouseMove"):
            # NVDA's mouse audio coordinates: pitch for height, left/right balance for across.
            from .addonapi import beep
            point = self.NSEvent.mouseLocation()
            frame = self.NSScreen.screens()[0].frame()
            across = max(0.0, min(1.0, point.x / max(frame.size.width, 1)))
            up = max(0.0, min(1.0, point.y / max(frame.size.height, 1)))
            beep(220 * 2 ** (up * 3), 30, int(100 * (1 - across)), int(100 * across))
        if not self.pending and self.reader.conf["mouse"]["enableMouseTracking"]:
            self.pending = True
            AppHelper.callLater(0.15, self._read)          # wait for the pointer to rest a moment

    def _read(self):
        self.pending = False
        point = self.NSEvent.mouseLocation()
        height = self.NSScreen.screens()[0].frame().size.height   # AX counts from the top
        x, y = point.x, height - point.y
        err, ref = AS.AXUIElementCopyElementAtPosition(self.system, x, y, None)
        if err == 0 and ref is not None:
            element = Element(ref)
            self.reader.mouse_moved(element, text_at_point(element, x, y,
                                                           self.reader.conf["mouse"].get("mouseTextUnit", "paragraph")))


def text_at_point(element, x: float, y: float, unit: str):
    """The text under the mouse, by NVDA's mouse text unit (character, word, line, paragraph)."""
    try:
        point = AS.AXValueCreate(AS.kAXValueCGPointType, AS.CGPointMake(x, y))
        rng = element.parameterized("AXRangeForPosition", point)
        if rng is None:
            return None
        ok, r = AS.AXValueGetValue(rng, AS.kAXValueCFRangeType, None)
        if not ok:
            return None
        text = element.get("AXValue")
        if not isinstance(text, str) or not text:
            return None
        i = min(r.location, len(text) - 1)
        if unit == "character":
            return text[i]
        if unit == "word":
            import re
            m = next((m for m in re.finditer(r"\w+|\S", text) if m.start() <= i < m.end()), None)
            return m.group(0) if m else None
        if unit == "line":
            line = element.parameterized("AXLineForIndex", i)
            return element.line_text(line) if line is not None else None
        start = text.rfind("\n", 0, i) + 1
        end = text.find("\n", i)
        return text[start:end if end >= 0 else len(text)]
    except Exception:
        return None


def open_settings(pane: str) -> None:
    """Opens System Settings at a Privacy & Security pane (Privacy_Accessibility, Privacy_ListenEvent,
    Privacy_ScreenCapture)."""
    import subprocess
    from .permissions import open_pane
    open_pane(pane)


def run(reader, use_keyboard=True):
    """Starts watching apps (and the keyboard) and runs until the quit command."""
    from .keyboard import CONTROL, COMMAND, OPTION, SHIFT, KeyboardTap

    from AppKit import NSApplicationActivationPolicyAccessory
    # No Dock icon, but NVDA's own dialogs can come to the front and take the keyboard.
    AppKit_NSApp().setActivationPolicy_(NSApplicationActivationPolicyAccessory)
    apps = Apps.alloc().initWithReader_(reader)
    reader.on_quit = lambda: AppHelper.callLater(0.8, AppHelper.stopEventLoop)
    masks = {"control": CONTROL, "option": OPTION, "command": COMMAND, "shift": SHIFT}
    modifier = 0
    for part in reader.conf["keyboard"]["nvdaModifier"].split("+"):
        modifier |= masks.get(part.strip(), 0)
    caps = None
    if use_keyboard and reader.conf["keyboard"].get("useCapsLockAsNVDAModifierKey", True):
        from .capslock import F18_KEYCODE, CapsLockKey, toggle_caps_lock
        try:
            caps = CapsLockKey()
        except Exception:
            log.exception("Caps Lock as the NVDA key")
    if caps is not None:
        import atexit
        import signal
        atexit.register(caps.restore)          # Caps Lock is Caps Lock again when NVDA for Mac stops
        if caps.active:
            from . import guard
            guard.caps_lock_original(caps.original)   # ...also if it crashes
        signal.signal(signal.SIGTERM, lambda *_a: (caps.restore(), AppHelper.stopEventLoop()))
    else:
        import signal
        signal.signal(signal.SIGTERM, lambda *_a: AppHelper.stopEventLoop())
    holder = {"tap": None}

    def make_tap(announce: bool) -> None:
        """The keyboard needs Input Monitoring; until it is allowed NVDA for Mac speaks and keeps
        trying, so the keys start working the moment the switch is turned on."""
        try:
            # With Caps Lock as the NVDA key, Control+Option is free for NVDA's table keys
            # (Control+Alt+arrows on Windows); without it, Control+Option is the NVDA key.
            caps_on = caps is not None and caps.active
            nvda_mod = 0 if caps_on and not reader.conf["keyboard"].get("useControlOptionAsNVDAModifierKey", False) \
                else (modifier or CONTROL | OPTION)
            holder["tap"] = KeyboardTap(reader.handle_key, reader.speech.cancel, nvda_mod,
                                        caps_lock_key=F18_KEYCODE if caps is not None and caps.active else None,
                                        on_caps_double=toggle_caps_lock if caps is not None else None)
            if not announce:
                reader.say(_("Keyboard ready"))
            log.info("keyboard tap ready")
        except PermissionError as e:
            log.warning("%s", e)
            if announce:
                try:
                    import Quartz as Q
                    Q.CGRequestListenEventAccess()
                except Exception:
                    pass
                open_settings("Privacy_ListenEvent")
                reader.say(_("NVDA for Mac needs Input Monitoring. In the System Settings window that opened, "
                             "turn on NVDA for Mac under Input Monitoring."), interrupt=False)
            AppHelper.callLater(3.0, lambda: make_tap(False))
    if use_keyboard:
        make_tap(True)
    from . import addonstore, ocr

    asked_screen = {"done": False}

    def need_screen_recording() -> None:
        """OCR needs Screen Recording; it is asked for the first time OCR is used, not at start."""
        from . import permissions
        if permissions.screen_recording():
            return
        if not asked_screen["done"]:
            asked_screen["done"] = True
            permissions.request("screen")
            reader.say(_("Text recognition needs Screen Recording. In System Settings, turn on NVDA for Mac "
                         "under Screen Recording, then let macOS reopen NVDA for Mac."))
        raise ValueError("no Screen Recording permission")

    def recognize(element):
        need_screen_recording()
        frame = ocr.element_frame(element)
        window = element.get("AXWindow")
        if (frame is None or frame[2] * frame[3] < 100) and window is not None:
            frame = ocr.element_frame(window)
        if frame is None:
            raise ValueError("no position on screen")
        language = reader.conf.get("ocr", {}).get("language", "auto")
        return ocr.recognize(frame, None if language == "auto" else [language])
    reader.ocr_recognize = recognize

    def capture_allowed():
        import Quartz as Q
        try:
            return bool(Q.CGPreflightScreenCaptureAccess())
        except Exception:
            return True

    def request_capture():
        import Quartz as Q
        try:
            Q.CGRequestScreenCaptureAccess()
        except Exception:
            pass
        open_settings("Privacy_ScreenCapture")
    reader.screen_capture_allowed, reader.request_screen_capture = capture_allowed, request_capture

    def recognize_element(element):
        frame = ocr.element_frame(element)
        if frame is None or frame[2] * frame[3] < 16 or frame[2] * frame[3] > 250000:
            return []
        return ocr.recognize(frame)
    reader.ocr_element = recognize_element
    reader.element_frame = ocr.element_frame

    def set_clipboard(text):
        from AppKit import NSPasteboard, NSPasteboardTypeString
        board = NSPasteboard.generalPasteboard()
        board.clearContents()
        board.setString_forType_(text, NSPasteboardTypeString)
    reader.set_clipboard = set_clipboard

    def element_at(x, y):
        err, ref = AS.AXUIElementCopyElementAtPosition(AS.AXUIElementCreateSystemWide(), x, y, None)
        return Element(ref) if err == 0 and ref is not None else None
    reader.element_at = element_at
    # A hung app must not hang speech: accessibility calls give up after 1.5 s.
    AS.AXUIElementSetMessagingTimeout(AS.AXUIElementCreateSystemWide(), 1.5)

    def clipboard_text():
        from AppKit import NSPasteboard, NSPasteboardTypeString
        return NSPasteboard.generalPasteboard().stringForType_(NSPasteboardTypeString)

    def battery_status():
        import re
        import subprocess
        out = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True).stdout
        m = re.search(r"(\d+)%", out)
        if not m:
            return None
        return int(m.group(1)), "AC Power" in out
    from .keyboard import post_key, post_text
    reader.clipboard_text = clipboard_text
    reader.type_text = post_text
    reader.send_key = lambda name: post_key(name, modifier or CONTROL | OPTION)
    reader.battery_status = battery_status
    reader.run_async = addonstore._thread_then_main
    reader.call_later = lambda delay, func: AppHelper.callLater(delay, func)
    reader.native_gui = True                          # NVDA's dialogs and menu as real windows
    reader.call_main = AppHelper.callAfter          # work from other threads (Remote Access) runs here
    from . import system
    reader.system = system.MacSystem()
    reader.mouse_click, reader.mouse_move, reader.mouse_position = system.mouse_click, system.mouse_move, system.mouse_position
    reader.mouse_button, reader.mouse_scroll = system.mouse_button, system.mouse_scroll
    reader.play_sound = system.play_wave

    def caps_lock_on():
        import Quartz as Q
        return bool(Q.CGEventSourceFlagsState(Q.kCGEventSourceStateCombinedSessionState) & Q.kCGEventFlagMaskAlphaShift)
    reader.caps_lock_on = caps_lock_on
    apps.start()
    try:
        mouse = Mouse(reader)
    except Exception:
        log.exception("no mouse tracking")
        mouse = None
    # Focus anywhere, also where notifications do not reach: System Settings and other apps show parts
    # of their windows from helper processes NVDA does not observe. The system-wide focus is checked a
    # few times a second, and right after each key the app gets.
    system_wide = Element.system_wide()
    last_seen = {"focus": None}

    def poll_focus(deep: bool = False):
        from . import nativegui
        if nativegui.own_window_active() or AppKit_NSApp().isActive():
            return                        # NVDA's own window: it speaks it itself (no Accessibility API on itself)
        try:
            focus = system_wide.get("AXFocusedUIElement")
            if deep and focus is not None:
                # After a key: the focus may have moved inside a page that keeps reporting itself.
                from .core import FOCUS_CONTAINERS, focused_descendant
                if focus.role in FOCUS_CONTAINERS:
                    inner = focused_descendant(focus)
                    current = reader.focus
                    if inner is not focus and not (current is not None and inner == current):
                        last_seen["focus"] = focus
                        reader.focus_changed(inner)
                        return
            if focus is not None and focus.role in ("AXOutline", "AXTable", "AXList"):
                # A list that keeps the focus while its selection moves (System Settings' sidebar):
                # follow the selected row even when no notification comes.
                rows = focus.get("AXSelectedRows") or focus.get("AXSelectedChildren") or []
                if rows and not (last_seen.get("row") is not None and rows[0] == last_seen["row"]):
                    last_seen["row"], last_seen["focus"] = rows[0], focus
                    reader.selection_moved(focus, rows)
                    return
            if focus is not None and not (last_seen["focus"] is not None and focus == last_seen["focus"]):
                last_seen["focus"] = focus
                current = reader.focus
                if current is None or not focus == current:
                    if focus.role not in ("AXApplication",):
                        reader.focus_changed(focus)
        except Exception:
            log.debug("focus poll", exc_info=True)
    reader.poll_focus = poll_focus

    keyboard_check = {"last": 0.0}

    def poll_loop():
        poll_focus()
        import time as _t
        if _t.monotonic() - keyboard_check["last"] > 10:
            # Keyboard navigation stays on while NVDA runs, whatever turned it off meanwhile.
            keyboard_check["last"] = _t.monotonic()
            try:
                from . import system
                mode = system.keyboard_ui_mode()
                if not mode or not int(mode) & 2:
                    system.set_keyboard_ui_mode(2)
            except Exception:
                log.debug("keyboard navigation check", exc_info=True)
        AppHelper.callLater(0.3, poll_loop)
    AppHelper.callLater(1.0, poll_loop)
    # NVDA's "Automatically connect after NVDA starts" (Remote Access) and update check.
    remote_conf = reader.conf.get("remote", {})
    if remote_conf.get("autoConnect") and remote_conf.get("key"):
        AppHelper.callLater(2.0, lambda: reader.remote_connect(dict(remote_conf)))
    if reader.conf.get("update", {}).get("autoCheck", True):
        AppHelper.callLater(15.0, lambda: reader.cmd_check_for_update(quiet=True))
    if reader.conf.get("addonStore", {}).get("automaticUpdates", "notify") == "notify" and not reader.addons_disabled:
        AppHelper.callLater(25.0, reader.check_addon_updates)
    log.info("NVDA for Mac is running")
    # A real application event loop: NVDA's own windows get their keys and mouse clicks through it.
    AppHelper.runEventLoop(installInterrupt=True)
    if caps is not None:
        caps.restore()
    del holder, mouse
