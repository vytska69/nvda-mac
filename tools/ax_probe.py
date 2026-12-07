"""CI diagnostic: what NVDA for Mac sees in System Settings (its tree, and the focus as Tab and the
arrows move it). Prints, never fails."""
import subprocess
import sys
import time

from nvdamac import ax, keyboard
from nvdamac.ax import Element
from nvdamac.presentation import object_speech


def line(element, depth):
    try:
        speech = object_speech(element)
    except Exception as e:
        speech = f"<{e}>"
    attrs = {a: element.get(a) for a in ("AXTitle", "AXDescription", "AXValue", "AXIdentifier")}
    attrs = {k: (str(v)[:40]) for k, v in attrs.items() if v not in (None, "")}
    return f"{'  ' * depth}{element.role}/{element.subrole} pid={element.pid()} {attrs} -> {speech!r}"


def dump(element, depth=0, budget=[400]):
    if budget[0] <= 0 or depth > 14:
        return
    budget[0] -= 1
    print(line(element, depth))
    for child in element.get("AXChildren") or []:
        dump(child, depth + 1)


def focus_report(label):
    focus = Element.system_wide().get("AXFocusedUIElement")
    print(f"--- after {label}: focus", line(focus, 0) if focus is not None else None)
    if focus is not None and focus.role == "AXGroup":
        print("    attrs:", focus.attribute_names())
        print("    focused attr:", focus.get("AXFocused"), "parent:", line(focus.get("AXParent"), 0) if focus.get("AXParent") is not None else None)
        budget = [40]

        def walk(node, depth):
            if budget[0] <= 0 or depth > 6:
                return
            budget[0] -= 1
            print("    " + line(node, depth), "focused" if node.get("AXFocused") else "")
            for child in node.get("AXChildren") or []:
                walk(child, depth + 1)
        walk(focus, 0)
    if focus is not None and focus.role in ("AXOutline", "AXTable", "AXList"):
        rows = focus.get("AXSelectedRows") or focus.get("AXSelectedChildren") or []
        print("    selected:", [line(r, 0) for r in rows[:1]])


def main():
    print("trusted:", ax.trusted(False))
    subprocess.run(["open", "x-apple.systempreferences:com.apple.Bluetooth-Settings.extension"])
    time.sleep(6)
    from AppKit import NSRunningApplication
    apps = NSRunningApplication.runningApplicationsWithBundleIdentifier_("com.apple.systempreferences")
    if not apps:
        print("System Settings is not running")
        return
    apps[0].activateWithOptions_(0)
    time.sleep(2)
    app = Element.application(apps[0].processIdentifier())
    app.enable_full_tree()
    windows = app.get("AXWindows") or []
    print("windows:", len(windows))
    focus_report("open")
    for key in ("tab", "tab", "tab"):
        keyboard.post_key(key)
        time.sleep(1.2)
        focus_report(key)
    from nvdamac import system
    print("=== keyboard navigation turned on while System Settings runs; before:", system.keyboard_navigation_on())
    time.sleep(1)
    for key in ("tab", "tab"):
        keyboard.post_key(key)
        time.sleep(1.2)
        focus_report(key)
    from Foundation import NSDistributedNotificationCenter
    NSDistributedNotificationCenter.defaultCenter().postNotificationName_object_userInfo_deliverImmediately_(
        "com.apple.KeyboardUIModeDidChange", None, None, True)
    finder = NSRunningApplication.runningApplicationsWithBundleIdentifier_("com.apple.finder")
    if finder:
        finder[0].activateWithOptions_(0)
        time.sleep(1.5)
    apps[0].activateWithOptions_(0)
    time.sleep(1.5)
    print("=== after switching apps away and back")
    for key in ("tab", "tab", "tab"):
        keyboard.post_key(key)
        time.sleep(1.2)
        focus_report(key)
    subprocess.run(["osascript", "-e", 'tell application "System Settings" to quit'])
    time.sleep(3)
    subprocess.run(["open", "-b", "com.apple.systempreferences"])
    time.sleep(6)
    print("=== after reopening System Settings")
    for key in ("tab", "tab", "tab"):
        keyboard.post_key(key)
        time.sleep(1.2)
        focus_report(key)
    if "--dump" in sys.argv:
        for window in windows[:1]:
            dump(window)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback
        traceback.print_exc()
    sys.exit(0)
