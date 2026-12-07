"""nvdamac (python -m nvdamac): starts the screen reader."""
from __future__ import annotations

import argparse
import logging
import sys

from . import __version__, config, i18n


def main(argv=None) -> int:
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
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING,
                        format="%(asctime)s %(name)s %(levelname)s %(message)s")
    from .viewer import log_ring
    for handler in logging.getLogger().handlers:
        handler.setLevel(logging.INFO if args.verbose else logging.WARNING)
    logging.getLogger().setLevel(logging.INFO)
    logging.getLogger().addHandler(log_ring)          # NVDA+N > View log

    if args.list_languages:
        print("\n".join(i18n.available_languages()))
        return 0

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

    if not ax.trusted(prompt=True):
        print("Allow this app (or your terminal) in System Settings > Privacy & Security > "
              "Accessibility, then start nvdamac again.", file=sys.stderr)
        return 1

    level = conf["speech"]["symbolLevel"]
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
    addons.load(reader)
    logging.getLogger(__name__).info("NVDA for Mac %s, language %s", __version__, lang)
    speech.speak(i18n._("NVDA started"))

    from . import macos
    try:
        macos.run(reader, use_keyboard=not args.no_keyboard)
    finally:
        config.save(conf)
    return 0


if __name__ == "__main__":
    sys.exit(main())
