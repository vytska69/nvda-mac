"""NVDA add-ons: global plugins and app modules from
~/Library/Application Support/nvda-mac/addons/<name>/globalPlugins and .../appModules (an app module
is named after the app's executable, lower case: safari.py, mail.py; its gestures work in that app).

The parts of NVDA's add-on API that do not depend on Windows are provided as modules of the same
names (addonapi.py: `globalPluginHandler`, `appModuleHandler`, `ui`, `api`, `speech`, `scriptHandler`,
`controlTypes`, `NVDAObjects`, `tones`, ...), with event_ handlers and overlay classes, so a plugin such as

    import globalPluginHandler, ui
    class GlobalPlugin(globalPluginHandler.GlobalPlugin):
        __gestures = {"kb:NVDA+shift+h": "hello"}
        def script_hello(self, gesture):
            ui.message("Hello")

runs unchanged. Gestures are NVDA's "kb:" names; NVDA is Control+Option.
"""
from __future__ import annotations

import importlib.util
import logging
import pathlib
from typing import Any

from . import config

log = logging.getLogger(__name__)


def addons_dir() -> pathlib.Path:
    return config.path().parent / "addons"


def gesture_name(nvda_gesture: str) -> str:
    """"kb:NVDA+shift+h" -> "nvda+shift+h"; "kb:control+alt+x" -> "control+option+x"."""
    name = nvda_gesture.split(":", 1)[-1]
    parts = [p.strip() for p in name.split("+")]
    mapping = {"nvda": "nvda", "control": "control", "ctrl": "control", "alt": "option", "shift": "shift",
               "windows": "command", "upArrow": "upArrow", "downArrow": "downArrow",
               "leftArrow": "leftArrow", "rightArrow": "rightArrow"}
    out = [mapping.get(p, mapping.get(p.lower(), p.lower() if len(p) == 1 or p.lower().startswith("f") else p))
           for p in parts]
    order = {"nvda": 0, "control": 1, "option": 2, "command": 3, "shift": 4}
    *mods, key = out
    return "+".join(sorted(mods, key=lambda m: order.get(m, 9)) + [key])


def is_disabled(name: str) -> bool:
    return (addons_dir() / name / ".disabled").exists()


def set_disabled(name: str, disabled: bool) -> None:
    marker = addons_dir() / name / ".disabled"
    if disabled:
        marker.touch()
    else:
        marker.unlink(missing_ok=True)


def load(reader: Any) -> list:
    """Loads every add-on's global plugins and binds their gestures; returns the plugins."""
    root = addons_dir()
    if not root.is_dir():
        return []
    from . import addonapi
    addonapi.install(reader)
    import builtins
    if not hasattr(builtins, "_"):
        from .i18n import _
        builtins._ = _
    plugins = []
    paths = [(p, None) for p in sorted(root.glob("*/globalPlugins/*.py"))] + \
            [(p, p.stem.lower()) for p in sorted(root.glob("*/appModules/*.py"))]
    loaded = {str(p) for p in getattr(reader, "_loaded_addon_paths", [])}
    for path, app in paths:
        if is_disabled(path.parent.parent.name) or str(path) in loaded:
            continue
        reader.__dict__.setdefault("_loaded_addon_paths", []).append(path)
        try:
            spec = importlib.util.spec_from_file_location(f"nvdamac_addon_{path.parent.parent.name}_{path.stem}", path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            plugin = module.AppModule(0, app) if app else module.GlobalPlugin()
        except Exception:
            log.exception("add-on %s failed to load", path)
            continue
        plugins.append(plugin)
        reader.plugins.append((app, plugin))
        gestures = addonapi.gestures_of(plugin)
        target = reader.app_gestures.setdefault(app, {}) if app else reader.addon_gestures
        for gesture, func in gestures.items():
            target[gesture_name(gesture)] = lambda func=func: func(None)
        log.info("add-on %s: %d gestures", path, len(gestures))
    return plugins
