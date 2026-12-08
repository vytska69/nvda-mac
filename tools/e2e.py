"""CI: the real NVDA for Mac, run with its speech printed, driven with real key presses: System
Settings' sidebar and pages, and NVDA's own Settings dialog, Select Synthesizer dialog and menu.
Prints what NVDA said after each key; exits 1 when an expectation fails."""
import os
import subprocess
import sys
import tempfile
import time

import Quartz as Q

KEYS = {"s": 1, "right": 124, "left": 123, "tab": 48, "down": 125, "up": 126, "escape": 53, "return": 36, "s": 1, "v": 9, "n": 45, "space": 49,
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
    wanted = expect if isinstance(expect, tuple) else (expect,)
    ok = expect is None or any(w.lower() in s.lower() for w in wanted for s in said)
    print(f"{'ok  ' if ok else 'FAIL'} {label:<38} -> {text}", flush=True)
    if not ok:
        failures.append(f"{label}: expected {expect!r}, NVDA said {text!r}")


def dump_element(element, depth=0, budget=None):
    budget = budget if budget is not None else [60]
    if budget[0] <= 0 or depth > 5:
        return
    budget[0] -= 1
    attrs = {a: element.get(a) for a in ("AXTitle", "AXDescription", "AXValue", "AXFilename", "AXEnabled",
                                         "AXSelected", "AXFocused", "AXIdentifier", "AXHelp")}
    attrs = {k: str(v)[:50] for k, v in attrs.items() if v not in (None, "")}
    print(f"       {'  ' * depth}{element.role}/{element.subrole} {attrs}", flush=True)
    for child in element.get("AXChildren") or []:
        dump_element(child, depth + 1, budget)


def finder_icon_view():
    """Finder's icon view: each file must be read by its name."""
    print("== Finder icon view", flush=True)
    folder = tempfile.mkdtemp(prefix="NVDA test ")
    for name in ("Apple.txt", "Banana report.txt", "Cherry notes.txt"):
        open(os.path.join(folder, name), "w").write("x")
    os.makedirs(os.path.join(folder, "Documents folder"))
    subprocess.run(["osascript", "-e", f'tell application "Finder" to open (POSIX file "{folder}" as alias)',
                    "-e", 'tell application "Finder" to set current view of front window to icon view',
                    "-e", 'tell application "Finder" to set index of front window to 1',
                    "-e", 'tell application "Finder" to select item 1 of front window',
                    "-e", 'tell application "Finder" to activate'])
    time.sleep(3)
    step("right arrow", "right", "list item", wait=2.5)
    step("right arrow", "right", "list item", wait=2.5)
    step("left arrow", "left", "list item", wait=2.5)
    from nvdamac.ax import Element
    focus = Element.system_wide().get("AXFocusedUIElement")
    print("     focused element and what is inside it:", flush=True)
    if focus is not None:
        dump_element(focus)
        for item in (focus.get("AXSelectedChildren") or [])[:1]:
            print("     selected item:", flush=True)
            dump_element(item)
    subprocess.run(["osascript", "-e", 'tell application "Finder" to close every window'])


def spotlight():
    """Spotlight: its search field and results must be read."""
    print("== Spotlight", flush=True)
    KEYS.update({"cmd_space": 49, "y": 16, "t": 17, "e": 14, "m": 46})
    mark = lines_count()
    _event(55, True, Q.kCGEventFlagMaskCommand)                 # Command down
    _event(49, True, Q.kCGEventFlagMaskCommand)
    _event(49, False, Q.kCGEventFlagMaskCommand)
    _event(55, False, 0)
    time.sleep(2.5)
    said, _ = spoken_since(mark)
    print(f"     Command+Space -> {' | '.join(said)}", flush=True)
    for ch in ("s", "y", "s", "t", "e", "m"):
        post(ch)
        time.sleep(0.3)
    time.sleep(2)
    said, _ = spoken_since(mark)
    print(f"     typed 'system' -> {' | '.join(said[-6:])}", flush=True)
    step("down: a result", "down", "list item", wait=2)
    step("down: next result", "down", "list item", wait=2)
    from nvdamac.ax import Element
    focus = Element.system_wide().get("AXFocusedUIElement")
    print("     focused element:", flush=True)
    if focus is not None:
        dump_element(focus)

    step("escape", "escape")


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
    KEYS["f6"] = 97
    step("F6: to the sidebar", "f6", "tree view item")
    step("down in the sidebar", "down", "tree view item", wait=3)
    step("down again", "down", "tree view item", wait=3)
    step("up", "up", "tree view item", wait=3)
    step("F6: back to the page", "f6", "button")
    step("tab to the page", "tab")
    step("tab", "tab")
    step("tab", "tab")

    print("== NVDA Settings (NVDA+Control+V)", flush=True)
    step("NVDA+Control+V", "v", "NVDA Settings: Speech", wait=2.5, nvda=True, control=True)
    from AppKit import NSWorkspace
    print("     front app:", NSWorkspace.sharedWorkspace().frontmostApplication().bundleIdentifier(),
          NSWorkspace.sharedWorkspace().frontmostApplication().processIdentifier(), "nvda pid", nvda.pid, flush=True)
    step("down: next category", "down", "Braille 3 of 17")
    step("up: back", "up", "Speech 2 of 17")
    step("tab: Synthesizer", "tab", "Synthesizer")
    step("tab: Change...", "tab", "Change")
    # --no-speech has no voices: the next control is Language/Voice with a synthesizer, else Rate.
    step("tab: Language, Voice or Rate", "tab", ("Language", "Voice", "Rate"))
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

    finder_icon_view()
    spotlight()

    print("== Exit NVDA (NVDA+Q)", flush=True)
    KEYS["q"] = 12
    step("NVDA+Q", "q", "Exit NVDA", wait=2.5, nvda=True)
    step("down: Restart", "down", "Restart")
    step("escape: Cancel", "escape")

    alive = nvda.poll() is None
    print("NVDA still running:", alive, flush=True)
    nvda.terminate()
    try:
        nvda.wait(10)
    except Exception:
        nvda.kill()
    print("--- NVDA's own windows in the log")
    print("\n".join(l for l in open(LOG, errors="replace").read().splitlines() if "nativegui" in l or "dialog" in l or "tap was turned off" in l or "next_pane" in l)[-6000:])
    print("--- NVDA log tail")
    print("\n".join(open(LOG, errors="replace").read().splitlines()[-40:]))
    if failures or not alive:
        print("FAILURES:\n" + "\n".join(failures))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
