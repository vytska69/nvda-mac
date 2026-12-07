"""Where things are when NVDA for Mac runs from the installed app (built with PyInstaller by
tools/build_installer.sh): eSpeak NG and liblouis with their data travel inside the app, so nothing
has to be installed with Homebrew."""
from __future__ import annotations

import os
import sys
from typing import Optional


def root() -> Optional[str]:
    """The app's bundled files (Contents/Frameworks), or None when running from source."""
    return getattr(sys, "_MEIPASS", None) if getattr(sys, "frozen", False) else None


def path(*parts: str) -> Optional[str]:
    base = root()
    if base is None:
        return None
    candidate = os.path.join(base, *parts)
    return candidate if os.path.exists(candidate) else None
