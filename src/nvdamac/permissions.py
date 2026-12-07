"""The permissions a screen reader needs on macOS, asked for before NVDA for Mac takes over anything.

macOS lets only the user grant them (no app can give them to itself): Accessibility (reading apps),
Input Monitoring (the keyboard commands) and Screen Recording (OCR, the magnifier, unlabeled
buttons). NVDA for Mac asks for each in turn, opens System Settings at the right page, says what to
turn on, and waits; it takes the keyboard and Caps Lock only once all three are allowed. VoiceOver
(already running, or started here) reads System Settings meanwhile.
"""
from __future__ import annotations

import logging
import subprocess
import sys
import time
from typing import Callable

log = logging.getLogger(__name__)

PANES = {"accessibility": "Privacy_Accessibility", "input": "Privacy_ListenEvent", "screen": "Privacy_ScreenCapture"}


def accessibility() -> bool:
    import ApplicationServices as AS
    return bool(AS.AXIsProcessTrustedWithOptions({AS.kAXTrustedCheckOptionPrompt: False}))


def input_monitoring() -> bool:
    import Quartz as Q
    try:
        return bool(Q.CGPreflightListenEventAccess())
    except Exception:
        return True


def screen_recording() -> bool:
    import Quartz as Q
    try:
        return bool(Q.CGPreflightScreenCaptureAccess())
    except Exception:
        return True


def screen_recording_fresh() -> bool:
    """Screen Recording is often seen only by a new process; ask one (this same program)."""
    if screen_recording():
        return True
    try:
        exe = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, "-m", "nvdamac"]
        out = subprocess.run(exe + ["--check-screen-recording"], capture_output=True, text=True, timeout=20)
        return out.stdout.strip().endswith("yes")
    except Exception:
        return False


def request(kind: str) -> None:
    """Shows macOS's own request (and adds NVDA for Mac to the list in System Settings)."""
    try:
        if kind == "accessibility":
            import ApplicationServices as AS
            AS.AXIsProcessTrustedWithOptions({AS.kAXTrustedCheckOptionPrompt: True})
        elif kind == "input":
            import Quartz as Q
            Q.CGRequestListenEventAccess()
        elif kind == "screen":
            import Quartz as Q
            Q.CGRequestScreenCaptureAccess()
    except Exception:
        log.debug("request %s", kind, exc_info=True)
    open_pane(PANES[kind])


def open_pane(pane: str) -> None:
    """System Settings at a Privacy & Security page. macOS 13 and later (26, 27 too) name the page
    with the PrivacySecurity extension; the old preference pane name opens the wrong page there."""
    import platform
    major = int((platform.mac_ver()[0] or "13").split(".")[0])
    scheme = ("com.apple.settings.PrivacySecurity.extension" if major >= 13 else "com.apple.preference.security")
    subprocess.run(["open", f"x-apple.systempreferences:{scheme}?{pane}"], check=False)


def missing() -> list[str]:
    checks = (("accessibility", accessibility), ("input", input_monitoring), ("screen", screen_recording))
    return [name for name, ok in checks if not ok()]


def voiceover_running() -> bool:
    return subprocess.run(["pgrep", "-x", "VoiceOver"], capture_output=True).returncode == 0


def start_voiceover() -> None:
    subprocess.run(["open", "/System/Library/CoreServices/VoiceOver.app"], capture_output=True)


def stop_voiceover() -> None:
    subprocess.run(["osascript", "-e", 'tell application "VoiceOver" to quit'], capture_output=True, timeout=10)
    if voiceover_running():
        subprocess.run(["killall", "VoiceOver"], capture_output=True)


def wait_for_all(speak: Callable[[str], None], pump: Callable[[float], None], _: Callable[[str], str],
                 use_voiceover: bool = True) -> bool:
    """Asks for each missing permission until all are allowed. True if VoiceOver was started here."""
    messages = {
        "accessibility": _("NVDA for Mac needs Accessibility permission. In the System Settings window that "
                           "opened, turn on NVDA for Mac under Accessibility."),
        "input": _("Now NVDA for Mac needs Input Monitoring for its keyboard commands. In System Settings, "
                   "turn on NVDA for Mac under Input Monitoring."),
        "screen": _("Last, NVDA for Mac needs Screen Recording for OCR and the magnifier. In System Settings, "
                    "turn on NVDA for Mac under Screen Recording. If macOS offers to quit and reopen NVDA for "
                    "Mac, choose that."),
    }
    started_voiceover = False
    todo = missing()
    if not todo:
        return False
    if use_voiceover and not voiceover_running():
        start_voiceover()                 # NVDA cannot read System Settings yet; VoiceOver can
        started_voiceover = True
    speak(_("NVDA for Mac will start when it has the permissions it needs. VoiceOver reads System "
            "Settings until then."))
    for kind in ("accessibility", "input", "screen"):
        check = {"accessibility": accessibility, "input": input_monitoring, "screen": screen_recording_fresh}[kind]
        if check():
            continue
        request(kind)
        log.warning("waiting for the %s permission", kind)
        last = 0.0
        while not check():
            if time.monotonic() - last > 45:
                last = time.monotonic()
                speak(messages[kind])
            pump(2.0 if kind == "screen" else 1.0)
        log.info("%s permission allowed", kind)
    return started_voiceover
