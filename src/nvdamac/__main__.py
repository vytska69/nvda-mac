"""nvdamac (python -m nvdamac): starts the screen reader."""
from __future__ import annotations

import argparse
import logging
import sys

from . import __version__, config, i18n


_fault_file = None


def main(argv=None) -> int:
    """Starts NVDA for Mac; anything that goes wrong is logged and spoken, never a silent exit."""
    try:
        return _main(argv)
    except SystemExit:
        raise
    except BaseException as e:
        logging.getLogger(__name__).exception("NVDA for Mac could not start")
        _speak_failure(f"NVDA for Mac could not start: {e}. The log is in Library, Logs, nvda-mac.log.")
        return 1


def _speak_failure(text: str) -> None:
    """Speaks with macOS's say command, which works even when NVDA's own speech does not."""
    import subprocess
    try:
        subprocess.run(["say", text], check=False, timeout=60)
    except Exception:
        pass


def _wait_for_accessibility(speech) -> None:
    """Without the Accessibility permission NVDA for Mac can read nothing: it says so, opens the right
    page of System Settings and waits, starting as soon as the switch is turned on."""
    import time
    from . import ax
    from .macos import open_settings
    # macOS lets only the user give this permission, and NVDA cannot read System Settings before it
    # has it: VoiceOver is started to read the way there, and stopped again once NVDA runs.
    started_voiceover = _start_voiceover()
    message = i18n._("NVDA for Mac needs Accessibility permission. VoiceOver is on to help you: in the System "
                     "Settings window that opened, turn on NVDA for Mac under Accessibility. NVDA starts as soon "
                     "as it is allowed, and VoiceOver turns off.") if started_voiceover else \
        i18n._("NVDA for Mac needs Accessibility permission. In the System Settings window that opened, "
               "turn on NVDA for Mac under Accessibility. NVDA starts as soon as it is allowed.")
    open_settings("Privacy_Accessibility")
    logging.getLogger(__name__).warning("waiting for the Accessibility permission")
    last = 0.0
    while not ax.trusted(prompt=False):
        if time.monotonic() - last > 45:
            last = time.monotonic()
            try:
                speech.speak(message)
            except Exception:
                _speak_failure(message)
        _pump(1.0)
    if started_voiceover:
        _stop_voiceover()


def _voiceover_running() -> bool:
    import subprocess
    return subprocess.run(["pgrep", "-x", "VoiceOver"], capture_output=True).returncode == 0


def _start_voiceover() -> bool:
    """Starts VoiceOver (needs no permission); True if NVDA started it, so NVDA stops it later."""
    import subprocess
    if _voiceover_running():
        return False
    result = subprocess.run(["open", "/System/Library/CoreServices/VoiceOver.app"], capture_output=True)
    return result.returncode == 0


def _stop_voiceover() -> None:
    import subprocess
    subprocess.run(["osascript", "-e", 'tell application "VoiceOver" to quit'], capture_output=True, timeout=10)
    if _voiceover_running():
        subprocess.run(["killall", "VoiceOver"], capture_output=True)


def _pump(seconds: float) -> None:
    """Lets speech run (AVSpeechSynthesizer needs the run loop) while waiting."""
    try:
        from Foundation import NSDate, NSRunLoop
        NSRunLoop.currentRunLoop().runUntilDate_(NSDate.dateWithTimeIntervalSinceNow_(seconds))
    except Exception:
        import time
        time.sleep(seconds)


def _main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="nvdamac", description="NVDA for macOS: a screen reader")
    ap.add_argument("--language", help="NVDA language (lt, de, pt_BR, ...; auto = macOS's); saved")
    ap.add_argument("--synth", choices=("system", "espeak", "nvSpeechPlayer"), help="system voices, eSpeak NG or NV Speech Player; saved")
    ap.add_argument("--voice", help="voice: a language (lt-LT) or a voice identifier; saved")
    ap.add_argument("--rate", type=float, help="speech rate, 0.0-1.0; saved")
    ap.add_argument("--symbol-level", choices=("none", "some", "most", "all"), help="punctuation level; saved")
    ap.add_argument("--list-voices", action="store_true", help="print the system voices and exit")
    ap.add_argument("--list-languages", action="store_true", help="print NVDA's languages and exit")
    ap.add_argument("--no-speech", action="store_true", help="print what would be spoken instead")
    ap.add_argument("--no-keyboard", action="store_true", help="do not take key commands")
    ap.add_argument("--disable-addons", action="store_true", help="start without add-ons (until the next restart)")
    ap.add_argument("--debug-logging", action="store_true", help="log at debug level (until the next restart)")
    ap.add_argument("-v", "--verbose", action="store_true")
    ap.add_argument("--check-screen-recording", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--check-input-monitoring", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--check-accessibility", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--check-keyboard", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--probe-synth", help=argparse.SUPPRESS)
    ap.add_argument("--test-synths", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--self-test", action="store_true",
                    help="check that the synthesisers, braille tables and translations load, then exit")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING,
                        format="%(asctime)s %(name)s %(levelname)s %(message)s")
    from .viewer import log_ring
    for handler in logging.getLogger().handlers:
        handler.setLevel(logging.INFO if args.verbose else logging.WARNING)
    logging.getLogger().setLevel(logging.INFO)
    logging.getLogger().addHandler(log_ring)          # NVDA+N > View log
    from . import bundle
    if bundle.root() is not None:                     # the installed app: a log file to send with bug reports
        import os
        log_file = os.path.expanduser("~/Library/Logs/nvda-mac.log")
        try:
            import faulthandler
            global _fault_file
            _fault_file = open(log_file, "a", encoding="utf-8")
            faulthandler.enable(_fault_file)            # a crash in C code leaves its trace in the log
            handler = logging.FileHandler(log_file, encoding="utf-8")
            handler.setLevel(logging.INFO)
            handler.setFormatter(logging.Formatter("%(asctime)s %(name)s %(levelname)s %(message)s"))
            logging.getLogger().addHandler(handler)
        except OSError:
            pass
    if args.self_test:
        return self_test()
    if args.probe_synth:
        return _probe_synth(args.probe_synth, args.language or "en")
    if args.test_synths:
        return _test_synths()
    if args.check_input_monitoring:
        from .permissions import input_monitoring
        print("yes" if input_monitoring() else "no")
        return 0
    if args.check_accessibility:
        from .permissions import accessibility
        print("yes" if accessibility() else "no")
        return 0
    if args.check_keyboard:
        from .permissions import keyboard
        print("yes" if keyboard() else "no")
        return 0
    if args.check_screen_recording:
        from .permissions import screen_recording
        print("yes" if screen_recording() else "no")
        return 0

    if args.list_languages:
        print("\n".join(i18n.available_languages()))
        return 0

    first_start = not config.path().exists()
    conf = config.load()
    changed = False
    for value, section, key in ((args.language, "general", "language"), (args.voice, "speech", "voice"),
                                (args.synth, "speech", "synth"),
                                (args.rate, "speech", "rate"), (args.symbol_level, "speech", "symbolLevel")):
        if value is not None:
            conf[section][key] = value
            changed = True
    if changed:
        config.save(conf)
    lang = i18n.set_language(conf["general"]["language"])

    if sys.platform != "darwin":
        print("nvdamac runs on macOS only", file=sys.stderr)
        return 2

    from .speech import LogSpeech, Speech

    if args.list_voices:
        for identifier, name, language in Speech.voices():
            print(f"{language}\t{name}\t{identifier}")
        return 0

    from . import ax
    from .core import ScreenReader

    level = conf["speech"]["symbolLevel"]
    # Nothing is taken over (keyboard, Caps Lock) until every permission is allowed.
    from . import permissions
    voiceover_was_on = permissions.voiceover_running()
    waiting_speech = LogSpeech(level) if args.no_speech else Speech(conf["speech"]["voice"], conf["speech"]["rate"], level)
    if not conf["general"].get("skipPermissionCheck", False):
        def say_waiting(text):
            # Until it has its permissions NVDA does not speak itself: VoiceOver, when it is on, says
            # what to do (and reads System Settings); when it is off NVDA stays quiet.
            logging.getLogger(__name__).warning("%s", text)
            if not args.no_speech and permissions.voiceover_running():
                permissions.voiceover_say(text)
        permissions.wait_for_all(say_waiting, _pump, i18n._, use_voiceover=not args.no_speech)
    elif not ax.trusted(prompt=True):
        _wait_for_accessibility(waiting_speech)
    if permissions.voiceover_running() and not args.no_speech:
        # Two screen readers at once talk over each other and fight for the keyboard: VoiceOver rests
        # while NVDA runs, and comes back when NVDA stops if it was on before.
        permissions.stop_voiceover()
        if voiceover_was_on:
            import atexit
            from . import guard
            atexit.register(permissions.start_voiceover)
            guard.voiceover_was_on(True)              # VoiceOver comes back even if NVDA crashes
    if True:
        # Tab must reach every control, as on Windows: macOS's keyboard navigation goes on while NVDA
        # runs (System Settings' pages are unreachable without it) and back as it was afterwards.
        try:
            from . import guard, system
            before = system.keyboard_navigation_on()
            if before is None or not int(before) & 2:
                import atexit
                atexit.register(system.set_keyboard_ui_mode, before)
                guard.keyboard_mode(before)
        except Exception:
            logging.getLogger(__name__).exception("keyboard navigation")

    speech = None
    if args.no_speech:
        speech = LogSpeech(level)
    elif conf["speech"]["synth"] != "system":
        from . import synth
        try:
            speech = synth.make(conf["speech"]["synth"], conf["speech"]["voice"], conf["speech"]["rate"], level, lang)
        except Exception as e:
            print(f"{conf['speech']['synth']}: {e}; using the system voices", file=sys.stderr)
    if speech is None:
        speech = Speech(conf["speech"]["voice"], conf["speech"]["rate"], level)
    reader = ScreenReader(speech, conf, system=ax.Element.system_wide())
    reader.save_config = lambda: config.save(conf)
    if conf["braille"]["enabled"]:
        from . import braille
        reader.braille = braille.connect(reader.braille_key)
        if reader.braille is not None:
            from . import louis
            reader.braille.table = louis.resolve(conf["braille"]["translationTable"], lang)
    from . import addons
    reader.addons_disabled = args.disable_addons
    if args.debug_logging:
        logging.getLogger().setLevel(logging.DEBUG)
    if not args.disable_addons:
        addons.load(reader)
    logging.getLogger(__name__).info("NVDA for Mac %s, language %s", __version__, lang)
    if conf["general"].get("playStartAndExitSounds", True) and not args.no_speech:
        try:
            from .system import play_wave
            play_wave("start")
        except Exception:
            pass
    speech.speak(i18n._("NVDA started"))
    if first_start and conf["general"].get("showWelcomeDialogAtStartup", True):
        reader.welcome()

    from . import macos
    try:
        macos.run(reader, use_keyboard=not args.no_keyboard)
    finally:
        if reader.base_conf["general"].get("saveConfigurationOnExit", True):
            config.save(reader.base_conf)
    return 0


def _probe_synth(name: str, language: str) -> int:
    """Child process of synth.probe: start the synthesiser, say a word, report whether sound began."""
    import faulthandler
    import time
    faulthandler.enable()                       # where a crash happens goes to the parent's log
    from . import synth
    speech = synth.make(name, None, None, "some", language)
    output = getattr(speech, "output", None)
    if output is not None:
        output.gains = (0.0, 0.0)              # the trial makes sound through the real path, inaudibly
    speech.speak("a", raw=True)
    end = time.monotonic() + 5
    while speech.last_audio == 0 and time.monotonic() < end:
        _pump(0.1)
    _pump(0.5)
    print("ok" if speech.last_audio else "silent", flush=True)
    return 0


def _test_synths() -> int:
    """For CI: the Settings dialog's synthesizer combo box moved through every synthesizer, as a user
    does with the arrows, speaking after each change; NVDA must stay alive and speaking."""
    import faulthandler
    import sys as _sys
    import time
    from .core import ScreenReader
    from .speech import Speech
    faulthandler.enable(_sys.stderr)
    reader = ScreenReader(Speech(None, None, "some"), config.load())
    print("focus:", type(reader.speech).__name__, flush=True)
    for key in ("downArrow", "downArrow", "upArrow", "upArrow"):
        before = time.monotonic()
        reader.cmd_dialog_synthesizer()            # NVDA+Control+S: Select Synthesizer
        reader.handle_key(key)
        reader.handle_key("enter")                 # OK applies the choice
        reader.say("testing the synthesizer")
        end = time.monotonic() + 6
        while reader.speech.last_audio < before and time.monotonic() < end:
            _pump(0.1)
        _pump(0.5)
        print(key, "->", reader.conf["speech"]["synth"], type(reader.speech).__name__,
              "heard" if reader.speech.last_audio >= before else "SILENT", flush=True)
    print("synth test done", flush=True)
    return 0


def self_test() -> int:
    """For the installer build: everything that travels inside the app loads and works."""
    import ctypes
    failures = 0

    def check(name, func):
        nonlocal failures
        try:
            print(f"{name}: {func()}")
        except Exception as e:
            failures += 1
            print(f"{name}: FAILED {e!r}")

    from . import louis, symbols
    check("languages", lambda: len(i18n.available_languages()))
    check("symbols", lambda: symbols.process("Hi 😀, 1.5", "some", "en"))

    def espeak_voice():
        from .espeak import find_library, initialize
        lib = ctypes.CDLL(find_library())
        if initialize(lib, 2) <= 0:
            raise RuntimeError("espeak_Initialize")
        return find_library()
    check("eSpeak NG", espeak_voice)

    def speech_player():
        from .speechplayer import SpeechPlayerSpeech
        s = SpeechPlayerSpeech(output=False)
        s.speak("Hello")
        buf = (ctypes.c_short * 512)()
        total = 0
        while (n := s._render(512, ctypes.addressof(buf))) > 0:
            total += n
        if total < 1000:
            raise RuntimeError(f"only {total} samples")
        return f"{total} samples"
    check("NV Speech Player", speech_player)

    def braille():
        lib = louis.get()
        if lib is None:
            raise RuntimeError("liblouis did not load")
        return lib.translate("en-ueb-g2.ctb", "the knowledge")[0] + " " + lib.translate("lt-6dot.utb", "Ąžuolas")[0]
    check("liblouis", braille)
    print("self-test", "FAILED" if failures else "ok")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
