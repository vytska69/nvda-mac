"""macOS's own places, which belong to system processes rather than the app in front: the menu bar
(with the Apple menu), the status menus on the right of it (Control Center, Wi-Fi, battery, clock,
apps' menu extras), Notification Center and the Dock.

Plain functions over accessibility elements, so the screen reader's commands can be tested with fake
elements; `MacSystem` finds the real ones.
"""
from __future__ import annotations

import logging
from typing import Any, Optional

log = logging.getLogger(__name__)

# System processes whose notifications NVDA for Mac always follows, frontmost or not.
SYSTEM_UI = ("com.apple.controlcenter", "com.apple.systemuiserver", "com.apple.notificationcenterui",
             "com.apple.dock", "com.apple.Spotlight", "com.apple.WindowManager")
NOTIFICATION_CENTER = "com.apple.notificationcenterui"


def label(element: Any) -> str:
    from .presentation import descendant_text, name_text
    for attr in ("AXTitle", "AXDescription", "AXHelp"):
        value = element.get(attr)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return name_text(element) or descendant_text(element, limit=200) or ""


def menu_bar_items(app: Any) -> list:
    """The app's menu bar: the Apple menu first, then the app's menus."""
    bar = app.get("AXMenuBar") if app is not None else None
    return list(bar.get("AXChildren") or []) if bar is not None else []


def extras(apps: list) -> list:
    """The status menus (menu extras) of every app, in the order they are on screen, right to left
    as VoiceOver reads them."""
    found = []
    for app in apps:
        bar = app.get("AXExtrasMenuBar")
        for item in (bar.get("AXChildren") or []) if bar is not None else []:
            found.append(item)

    def x(item):
        try:
            from .ocr import element_frame
            frame = element_frame(item)
            return -frame[0] if frame else 0
        except Exception:
            return 0
    return sorted(found, key=x)


def dock_items(dock: Any) -> list:
    if dock is None:
        return []
    items = []
    for child in dock.get("AXChildren") or []:
        if child.role == "AXList":
            items += [i for i in child.get("AXChildren") or [] if i.subrole != "AXSeparatorDockItem"]
    return items


def dock_label(item: Any) -> str:
    parts = [label(item)]
    badge = item.get("AXStatusLabel")
    if badge:
        parts.append(str(badge))
    if item.get("AXIsApplicationRunning") is True:
        from .i18n import _
        parts.append(_("running"))
    return " ".join(p for p in parts if p)


def desktop_area(finder: Any) -> Any:
    """Finder's desktop: the scroll area that is not in any window, holding the desktop icons."""
    for child in (finder.get("AXChildren") or []) if finder is not None else []:
        if child.role == "AXScrollArea":
            return child
    return None


def desktop_icons(area: Any) -> list:
    icons = []
    for child in (area.get("AXChildren") or []) if area is not None else []:
        if child.role in ("AXList", "AXGroup", "AXOutline"):
            icons += list(child.get("AXChildren") or [])
        elif child.role == "AXImage" or child.role == "AXButton":
            icons.append(child)
    return icons


STRUCTURE_ROLES = ("AXGroup", "AXUnknown", "AXScrollArea", "AXLayoutArea", "AXSplitGroup", "AXWindow",
                   "AXSplitter", "AXGrowArea", "AXLayoutItem", "")


def meaningful_count(window: Any, limit: int = 3, nodes: int = 300) -> int:
    """How many controls or texts a window shows to screen readers (stops at limit); 0 for a window
    that is a picture to them. Title bar buttons do not count."""
    count, seen = 0, 0
    stack = [c for c in (window.get("AXChildren") or []) if c.subrole not in
             ("AXCloseButton", "AXMinimizeButton", "AXZoomButton", "AXFullScreenButton")
             and c.role != "AXToolbar"] if window is not None else []
    import time
    from .ax import busy
    deadline = time.monotonic() + 0.5
    while stack and count < limit and seen < nodes:
        if time.monotonic() > deadline or busy():
            return limit                  # not looked through: never call a slow app inaccessible
        node = stack.pop()
        seen += 1
        if node.role not in STRUCTURE_ROLES:
            count += 1
        elif node.get("AXTitle") or node.get("AXDescription") or node.get("AXValue"):
            count += 1
        stack.extend(node.get("AXChildren") or [])
    return count


def notification_lines(center: Any) -> list[str]:
    """The text of each notification on screen (banners, or Notification Center's list)."""
    from .review import screen_text
    lines = []
    for window in (center.get("AXWindows") or []) if center is not None else []:
        text = screen_text(window)
        lines += [line for line in text.splitlines() if line.strip()]
    return lines


class MacSystem:
    """Finds the system processes (macOS only)."""

    def __init__(self):
        from AppKit import NSRunningApplication, NSWorkspace
        self.NSRunningApplication, self.NSWorkspace = NSRunningApplication, NSWorkspace

    def pid(self, bundle_id: str) -> Optional[int]:
        apps = self.NSRunningApplication.runningApplicationsWithBundleIdentifier_(bundle_id)
        return apps[0].processIdentifier() if apps and len(apps) else None

    def app(self, bundle_id: str):
        from .ax import Element
        pid = self.pid(bundle_id)
        return Element.application(pid) if pid else None

    def frontmost(self):
        from .ax import Element
        app = self.NSWorkspace.sharedWorkspace().frontmostApplication()
        return Element.application(app.processIdentifier()) if app is not None else None

    def all_apps(self) -> list:
        from .ax import Element
        return [Element.application(a.processIdentifier())
                for a in self.NSWorkspace.sharedWorkspace().runningApplications()
                if a.processIdentifier() > 0]

    def dock(self):
        return self.app("com.apple.dock")

    def notification_center(self):
        return self.app(NOTIFICATION_CENTER)

    def finder(self):
        return self.app("com.apple.finder")

    def activate(self, bundle_id: str) -> None:
        apps = self.NSRunningApplication.runningApplicationsWithBundleIdentifier_(bundle_id)
        if apps and len(apps):
            apps[0].activateWithOptions_(0)

    def control_center(self):
        return self.app("com.apple.controlcenter")


# Keyboard navigation -----------------------------------------------------------------------------
KEYBOARD_UI_MODE = "AppleKeyboardUIMode"
KEYBOARD_UI_CHANGED = "com.apple.KeyboardUIModeDidChange"         # what WebKit and AppKit listen for


def keyboard_ui_mode() -> Optional[int]:
    import CoreFoundation as CF
    value = CF.CFPreferencesCopyAppValue(KEYBOARD_UI_MODE, CF.kCFPreferencesAnyApplication)
    return int(value) if value is not None else None


def set_keyboard_ui_mode(mode: Optional[int]) -> None:
    """macOS's "Keyboard navigation" (System Settings, Keyboard): with it on, Tab moves to every
    control (buttons, switches, pop-up menus) as on Windows; with it off, only to text fields and
    lists, so System Settings' pages cannot be reached from the keyboard. Running apps are told."""
    import CoreFoundation as CF
    CF.CFPreferencesSetAppValue(KEYBOARD_UI_MODE, mode, CF.kCFPreferencesAnyApplication)
    CF.CFPreferencesAppSynchronize(CF.kCFPreferencesAnyApplication)
    try:
        from Foundation import NSDistributedNotificationCenter
        NSDistributedNotificationCenter.defaultCenter().postNotificationName_object_userInfo_deliverImmediately_(
            KEYBOARD_UI_CHANGED, None, None, True)
    except Exception:
        log.debug("keyboard navigation notification", exc_info=True)


def keyboard_navigation_on() -> Optional[int]:
    """Turns keyboard navigation on; returns what it was (None: never set), to put back at exit."""
    before = keyboard_ui_mode()
    if not before or not int(before) & 2:
        set_keyboard_ui_mode(2)
        refresh_frontmost()
    return before


def refresh_frontmost() -> None:
    """Running apps read keyboard navigation again when they are activated: switch to Finder and back
    to the app in front (the others catch up when the user switches to them)."""
    try:
        import time
        from AppKit import NSRunningApplication, NSWorkspace
        front = NSWorkspace.sharedWorkspace().frontmostApplication()
        finder = NSRunningApplication.runningApplicationsWithBundleIdentifier_("com.apple.finder")
        if front is None or not finder or front.bundleIdentifier() == "com.apple.finder":
            return
        log.info("keyboard navigation on; refreshing %s", front.bundleIdentifier())
        finder[0].activateWithOptions_(0)
        for _ in range(20):               # until Finder is really in front (up to 2 seconds)
            time.sleep(0.1)
            now = NSWorkspace.sharedWorkspace().frontmostApplication()
            if now is not None and now.bundleIdentifier() == "com.apple.finder":
                break
        time.sleep(0.3)
        front.activateWithOptions_(0)
    except Exception:
        log.debug("refresh frontmost", exc_info=True)


# Mouse ------------------------------------------------------------------------------------------
def mouse_position() -> tuple[float, float]:
    import Quartz as Q
    point = Q.CGEventGetLocation(Q.CGEventCreate(None))
    return point.x, point.y


def mouse_move(x: float, y: float) -> None:
    import Quartz as Q
    Q.CGEventPost(Q.kCGHIDEventTap, Q.CGEventCreateMouseEvent(None, Q.kCGEventMouseMoved, (x, y), Q.kCGMouseButtonLeft))


def mouse_click(x: float, y: float, right: bool = False) -> None:
    import Quartz as Q
    button = Q.kCGMouseButtonRight if right else Q.kCGMouseButtonLeft
    down, up = ((Q.kCGEventRightMouseDown, Q.kCGEventRightMouseUp) if right
                else (Q.kCGEventLeftMouseDown, Q.kCGEventLeftMouseUp))
    for kind in (down, up):
        Q.CGEventPost(Q.kCGHIDEventTap, Q.CGEventCreateMouseEvent(None, kind, (x, y), button))


def mouse_button(x: float, y: float, right: bool, down: bool) -> None:
    """Presses or releases a button (NVDA's mouse button lock)."""
    import Quartz as Q
    if right:
        kind, button = (Q.kCGEventRightMouseDown if down else Q.kCGEventRightMouseUp), Q.kCGMouseButtonRight
    else:
        kind, button = (Q.kCGEventLeftMouseDown if down else Q.kCGEventLeftMouseUp), Q.kCGMouseButtonLeft
    Q.CGEventPost(Q.kCGHIDEventTap, Q.CGEventCreateMouseEvent(None, kind, (x, y), button))


def mouse_scroll(dx: int, dy: int) -> None:
    import Quartz as Q
    Q.CGEventPost(Q.kCGHIDEventTap, Q.CGEventCreateScrollWheelEvent(None, Q.kCGScrollEventUnitLine, 2, dy, dx))


_playing: list = []


def play_wave(name: str, volume: float = 1.0) -> None:
    """One of NVDA's sounds (waves/<name>.wav): start, exit, browseMode, focusMode, error, ..."""
    import pathlib
    import AppKit
    path = pathlib.Path(__file__).parent / "waves" / f"{name}.wav"
    sound = AppKit.NSSound.alloc().initWithContentsOfFile_byReference_(str(path), True)
    if sound is not None:
        sound.setVolume_(max(0.0, min(1.0, volume)))
        _playing[:] = [s for s in _playing if s.isPlaying()] + [sound]
        sound.play()
