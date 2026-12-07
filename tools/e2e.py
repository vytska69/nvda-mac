"""CI: the real NVDA for Mac, run with its speech printed, driven with real key presses: System
Settings' sidebar and pages, and NVDA's own Settings dialog, Select Synthesizer dialog and menu.
Prints what NVDA said after each key; exits 1 when an expectation fails."""
import os
import subprocess
import sys
import tempfile
import time

import Quartz as Q

KEYS = {"tab": 48, "down": 125, "up": 126, "escape": 53, "return": 36, "s": 1, "v": 9, "n": 45, "space": 49,
        "f18": 79}
LOG = os.path.join(tempfile.mkdtemp(), "nvda.out")


def post(key, control=False, shift=False, nvda=False):
    if nvda:
        _event(KEYS["f18"], True, 0)
    flags = (Q.kCGEventFlagMaskControl if control else 0) | (Q.kCGEventFlagMaskShift if shift else 0)
    _event(KEYS[key], True, flags)
    _event(KEYS[key], False, flags)
    if nvda:
        _event(KEYS["f18"], False, 0)


def _event(code, down, flags):
    event = Q.CGEventCreateKeyboardEvent(None, code, down)
    Q.CGEventSetFlags(event, flags)
    Q.CGEventPost(Q.kCGHIDEventTap, event)
    time.sleep(0.03)


def spoken_since(mark):
    with open(LOG, encoding="utf-8", errors="replace") as f:
        lines = f.read().splitlines()
    return [line[len("speak: "):] for line in lines[mark:] if line.startswith("speak: ")], len(lines)


def lines_count():
    with open(LOG, encoding="utf-8", errors="replace") as f:
        return len(f.read().splitlines())


failures = []


def step(label, key, expect=None, wait=1.5, **mods):
    mark = lines_count()
    post(key, **mods)
    time.sleep(wait)
    said, _ = spoken_since(mark)
    text = " | ".join(said)
    ok = expect is None or any(expect.lower() in s.lower() for s in said)
    print(f"{'ok  ' if ok else 'FAIL'} {label:<38} -> {text}", flush=True)
    if not ok:
        failures.append(f"{label}: expected {expect!r}, NVDA said {text!r}")


def main():
    env = dict(os.environ, NVDAMAC_CONFIG_DIR=tempfile.mkdtemp())
    out = open(LOG, "w")
    nvda = subprocess.Popen([sys.executable, "-m", "nvdamac", "--no-speech", "-v"], stdout=out,
                            stderr=subprocess.STDOUT, env=env)
    for _ in range(60):
        time.sleep(1)
        if "keyboard tap ready" in open(LOG).read() or nvda.poll() is not None:
            break
    time.sleep(2)
    print("NVDA running:", nvda.poll() is None, flush=True)

    print("== System Settings", flush=True)
    subprocess.run(["open", "x-apple.systempreferences:com.apple.systempreferences.GeneralSettings"])
    time.sleep(7)
    subprocess.run(["osascript", "-e", 'tell application "System Settings" to activate'])
    time.sleep(2)
    for i in range(4):
        step(f"tab {i + 1}", "tab")
    step("shift+tab", "tab", shift=True)
    # To the sidebar: Shift+Tab until NVDA says a sidebar row or the sidebar.
    for i in range(25):
        mark = lines_count()
        post("tab", shift=True)
        time.sleep(1.2)
        said, _ = spoken_since(mark)
        print(f"     shift+tab -> {' | '.join(said)}", flush=True)
        if any("tree view" in s for s in said):
            break
    for mods in ({"control": True, "shift": True}, {"control": True}):
        step(f"{'+'.join(mods)}+tab: to the sidebar?", "tab", **mods)
    step("down in the sidebar", "down", "tree view item")
    step("down again", "down", "tree view item")
    step("up", "up", "tree view item")
    step("tab to the page", "tab")
    step("tab", "tab")
    step("tab", "tab")

    print("== NVDA Settings (NVDA+Control+V)", flush=True)
    step("NVDA+Control+V", "v", "NVDA Settings: Speech", wait=2.5, nvda=True, control=True)
    from AppKit import NSWorkspace
    print("     front app:", NSWorkspace.sharedWorkspace().frontmostApplication().bundleIdentifier(),
          NSWorkspace.sharedWorkspace().frontmostApplication().processIdentifier(), "nvda pid", nvda.pid, flush=True)
    step("down: next category", "down", "Braille 3 of 16")
    step("up: back", "up", "Speech 2 of 16")
    step("tab: Synthesizer", "tab", "Synthesizer")
    step("tab: Change...", "tab", "Change")
    step("tab: Voice", "tab", "Voice")
    step("down: changes the voice", "down")
    step("control+tab: next category", "tab", "Braille", control=True)
    step("escape: Cancel", "escape")

    print("== Select Synthesizer (NVDA+Control+S)", flush=True)
    step("NVDA+Control+S", "s", "Select Synthesizer", wait=2.5, nvda=True, control=True)
    step("down: next synthesizer", "down", "eSpeak")
    step("escape: Cancel", "escape")

    print("== NVDA menu (NVDA+N)", flush=True)
    step("NVDA+N", "n", "NVDA menu", wait=2.5, nvda=True)
    step("down", "down", "submenu")
    step("escape", "escape")
    step("escape", "escape")

    alive = nvda.poll() is None
    print("NVDA still running:", alive, flush=True)
    nvda.terminate()
    try:
        nvda.wait(10)
    except Exception:
        nvda.kill()
    print("--- NVDA's own windows in the log")
    print("\n".join(l for l in open(LOG, errors="replace").read().splitlines() if "nativegui" in l or "dialog" in l)[-6000:])
    print("--- NVDA log tail")
    print("\n".join(open(LOG, errors="replace").read().splitlines()[-40:]))
    if failures or not alive:
        print("FAILURES:\n" + "\n".join(failures))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
