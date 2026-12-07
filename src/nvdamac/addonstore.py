"""NVDA's Add-on Store (addonStore.nvaccess.org, nvaccess/addon-datastore), spoken.

Lists the store's add-ons for NVDA's current API, installs one (download, sha256 check, unzip into
the add-ons folder) and loads its global plugins. Most add-ons are written for Windows; those that
only use NVDA's portable API (see addons.py) work here.
"""
from __future__ import annotations

import hashlib
import io
import json
import logging
import shutil
import threading
import urllib.request
import zipfile
from typing import Any, Callable, Optional

from . import addons
from .i18n import _, pgettext
from .modes import Modal

log = logging.getLogger(__name__)

BASE_URL = "https://addonStore.nvaccess.org"
API_VERSION = "2025.1.0"
CHANNEL = "stable"


def listing_url(lang: str) -> str:
    return f"{BASE_URL}/{lang.split('_')[0]}/{CHANNEL}/{API_VERSION}.json"


def fetch(lang: str, opener: Callable[[str], bytes] = None) -> list[dict]:
    """The store's add-ons, by name."""
    opener = opener or (lambda url: urllib.request.urlopen(url, timeout=30).read())
    for candidate in (lang, "en"):
        try:
            data = json.loads(opener(listing_url(candidate)))
            if isinstance(data, list):
                return sorted(data, key=lambda a: a.get("displayName", "").lower())
        except Exception as e:
            log.warning("add-on store %s: %s", candidate, e)
    return []


def install(addon: dict, opener: Callable[[str], bytes] = None) -> str:
    """Downloads, checks and unpacks an add-on; returns its folder name."""
    opener = opener or (lambda url: urllib.request.urlopen(url, timeout=120).read())
    data = opener(addon["URL"])
    if addon.get("sha256") and hashlib.sha256(data).hexdigest() != addon["sha256"].lower():
        raise ValueError("the download does not match the store's checksum")
    target = addons.addons_dir() / addon["addonId"]
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for member in z.namelist():                  # no paths that leave the add-on's folder
            if member.startswith("/") or ".." in member.split("/"):
                raise ValueError(f"unsafe path in the add-on: {member}")
        z.extractall(target)
    return target.name


def installed() -> list[str]:
    root = addons.addons_dir()
    return sorted(p.name for p in root.iterdir() if p.is_dir()) if root.is_dir() else []


def manifest(name: str) -> dict:
    """An installed add-on's manifest.ini (name, summary, version, author, ...)."""
    path = addons.addons_dir() / name / "manifest.ini"
    result = {}
    try:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if "=" in line and not line.lstrip().startswith(("#", "[")):
                key, _sep, value = line.partition("=")
                result[key.strip()] = value.strip().strip('"')
    except OSError:
        pass
    return result


def version_key(version: str) -> tuple:
    import re
    return tuple(int(n) for n in re.findall(r"\d+", version or "")) or (0,)


def status(addon: dict) -> str:
    """NVDA's add-on status for a store entry: Available, Update Available, Enabled or Disabled."""
    name = addon.get("addonId", "")
    if name not in installed():
        return pgettext("addonStore", "Available")
    store_version = addon.get("addonVersionName", "")
    if version_key(store_version) > version_key(manifest(name).get("version", "")):
        return pgettext("addonStore", "Update Available")
    return pgettext("addonStore", "Disabled") if addons.is_disabled(name) else pgettext("addonStore", "Enabled")


def updates(store: list[dict]) -> list[dict]:
    """Store entries newer than the installed add-ons."""
    have = set(installed())
    return [a for a in store if a.get("addonId") in have and
            version_key(a.get("addonVersionName", "")) > version_key(manifest(a["addonId"]).get("version", ""))]


def remove(name: str) -> None:
    shutil.rmtree(addons.addons_dir() / name, ignore_errors=True)


def _translate_all() -> None:
    _("Add-on Store"); pgettext("addonStore", "Loading add-ons..."); _("Error"); pgettext("addonStore", "No add-on selected.")
    pgettext("addonStore", "Downloading"); pgettext("addonStore", "Enabled")
    pgettext("addonStore", "Installed add-ons"); pgettext("addonStore", "Pending removal")
    pgettext("addonStore", "Install failed"); pgettext("addonStore", "Unable to download add-on: {name}")
    pgettext("addonStore", "Available"); pgettext("addonStore", "Update Available"); pgettext("addonStore", "Disabled")
    pgettext("addonStore", "Enabled, pending restart"); pgettext("addonStore", "Disabled, pending restart")


class Store(Modal):
    """Up/Down through the add-ons, Space for the description, Enter installs, a letter jumps,
    Escape closes."""

    def __init__(self, say: Callable[[str], None], reader: Any, lang: str,
                 run_async: Callable[[Callable[[], Any], Callable[[Any], None]], None] = None):
        super().__init__(say)
        self.reader, self.items, self.pos = reader, [], 0
        self.run_async = run_async or _thread_then_main
        say(f"{_('Add-on Store')} {pgettext('addonStore', 'Loading add-ons...')}")
        self.run_async(lambda: fetch(lang), self._loaded)

    def _loaded(self, items: list) -> None:
        self.items = items
        self.say(self._item() if items else pgettext("addonStore", "No add-on selected."))

    def _item(self) -> str:
        a = self.items[self.pos]
        return (f"{a.get('displayName', '')} {a.get('addonVersionName', '')} {a.get('publisher', '')} {status(a)} "
                f"{_('{number} of {total}').format(number=self.pos + 1, total=len(self.items))}")

    def handle(self, gesture: str, char: str) -> bool:
        if gesture == "escape":
            self.closed = True
        elif not self.items:
            pass
        elif gesture in ("downArrow", "upArrow"):
            self.pos = max(0, min(len(self.items) - 1, self.pos + (1 if gesture == "downArrow" else -1)))
            self.say(self._item())
        elif gesture == "space":
            self.say(self.items[self.pos].get("description", ""))
        elif gesture == "enter":
            addon = self.items[self.pos]
            self.say(f"{pgettext('addonStore', 'Downloading')} {addon.get('displayName', '')}")

            def done(result):
                if isinstance(result, Exception):
                    self.say(f"{pgettext('addonStore', 'Install failed')} {result}")
                else:
                    addons.load(self.reader)
                    self.say(f"{addon.get('displayName', '')} {pgettext('addonStore', 'Enabled')}")
            self.run_async(lambda: _safe(lambda: install(addon)), done)
        elif len(char) == 1 and char.isprintable():
            for k in list(range(self.pos + 1, len(self.items))) + list(range(0, self.pos + 1)):
                if self.items[k].get("displayName", "").lower().startswith(char.lower()):
                    self.pos = k
                    self.say(self._item())
                    break
        return True


class Installed(Modal):
    """The installed add-ons: Up/Down, Space for the description, D disables or enables one, U updates
    those the store has newer versions of, Delete removes one, Escape closes."""

    def __init__(self, say: Callable[[str], None], reader: Any = None, lang: str = "en",
                 run_async: Callable[[Callable[[], Any], Callable[[Any], None]], None] = None):
        super().__init__(say)
        self.reader, self.lang = reader, lang
        self.run_async = run_async or _thread_then_main
        self.items, self.pos = installed(), 0
        say(f"{pgettext('addonStore', 'Installed add-ons')} {self._item() if self.items else pgettext('addonStore', 'No add-on selected.')}")

    def _item(self) -> str:
        name = self.items[self.pos]
        m = manifest(name)
        state = pgettext("addonStore", "Disabled") if addons.is_disabled(name) else pgettext("addonStore", "Enabled")
        return f"{m.get('summary', name)} {m.get('version', '')} {state}"

    def _update_all(self) -> None:
        self.say(pgettext("addonStore", "Loading add-ons..."))

        def work():
            found = updates(fetch(self.lang))
            for addon in found:
                install(addon)
            return found

        def done(result):
            if isinstance(result, Exception):
                self.say(f"{pgettext('addonStore', 'Install failed')} {result}")
            elif not result:
                self.say(pgettext("addonStore", "No actions available for the selected add-ons"))
            else:
                self.say(", ".join(f"{a.get('displayName', '')} {a.get('addonVersionName', '')}" for a in result) +
                         " " + pgettext("addonStore", "Enabled, pending restart"))
        self.run_async(work, done)

    def handle(self, gesture: str, char: str) -> bool:
        if gesture == "escape":
            self.closed = True
        elif gesture == "u" or char.lower() == "u":
            self._update_all()
        elif self.items and gesture in ("downArrow", "upArrow"):
            self.pos = max(0, min(len(self.items) - 1, self.pos + (1 if gesture == "downArrow" else -1)))
            self.say(self._item())
        elif self.items and gesture == "space":
            self.say(manifest(self.items[self.pos]).get("description", ""))
        elif self.items and (gesture == "d" or char.lower() == "d"):
            name = self.items[self.pos]
            disabled = not addons.is_disabled(name)
            addons.set_disabled(name, disabled)
            self.say(pgettext("addonStore", "Disabled, pending restart") if disabled
                     else pgettext("addonStore", "Enabled, pending restart"))
        elif self.items and gesture in ("delete", "backspace", "command+backspace"):
            name = self.items.pop(self.pos)
            remove(name)
            self.pos = min(self.pos, max(len(self.items) - 1, 0))
            self.say(f"{pgettext('addonStore', 'Pending removal')} {name}")
        return True


def _safe(func: Callable[[], Any]) -> Any:
    try:
        return func()
    except Exception as e:
        log.exception("add-on store")
        return e


def _thread_then_main(work: Callable[[], Any], then: Callable[[Any], None]) -> None:
    """Runs work off the main thread and its result back on it (the run loop owns speech)."""
    def run():
        result = _safe(work)
        try:
            from PyObjCTools import AppHelper
            AppHelper.callAfter(then, result)
        except ImportError:
            then(result)
    threading.Thread(target=run, daemon=True).start()
