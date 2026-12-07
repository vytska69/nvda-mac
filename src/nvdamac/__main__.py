"""python -m nvdamac: starts the screen reader."""
from __future__ import annotations

import argparse
import logging
import sys

from . import __version__
from .presentation import Labels


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="nvdamac", description="NVDA-style screen reader for macOS")
    ap.add_argument("--language", default="lt", help="language of spoken roles and states (lt, en)")
    ap.add_argument("--voice", default=None, help="system voice language, e.g. lt-LT or en-US")
    ap.add_argument("--rate", type=float, default=None, help="speech rate, 0.0-1.0 (system default if unset)")
    ap.add_argument("--no-speech", action="store_true", help="print what would be spoken instead")
    ap.add_argument("--no-keyboard", action="store_true", help="do not take NVDA key commands")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING,
                        format="%(asctime)s %(name)s %(levelname)s %(message)s")

    if sys.platform != "darwin":
        print("nvdamac runs on macOS only", file=sys.stderr)
        return 2

    from . import ax
    from .core import ScreenReader
    from .speech import LogSpeech, Speech

    if not ax.trusted(prompt=True):
        print("Allow this app (or your terminal) in System Settings > Privacy & Security > "
              "Accessibility, then start nvdamac again.", file=sys.stderr)
        return 1

    labels = Labels(args.language)
    speech = LogSpeech() if args.no_speech else Speech(args.voice, args.rate)
    reader = ScreenReader(speech, labels, system=ax.Element.system_wide())
    speech.speak(labels("NVDA for Mac started") + f" {__version__}")

    from . import macos
    macos.run(reader, use_keyboard=not args.no_keyboard)
    return 0


if __name__ == "__main__":
    sys.exit(main())
