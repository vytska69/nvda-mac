"""NVDA add-ons: global plugins and app modules from
~/Library/Application Support/nvda-mac/addons/<name>/globalPlugins and .../appModules (an app module
is named after the app's executable, lower case: safari.py, mail.py; its gestures work in that app).

The parts of NVDA's add-on API that do not depend on Windows are provided as modules of the same
names (`globalPluginHandler`, `ui`, `api`, `speech`, `scriptHandler`), so a plugin such as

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
import sys
import types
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


def _install_api(reader: Any) -> None:
    """The NVDA modules plugins import."""

    class GlobalPlugin:
        def __init__(self):
            pass

        def terminate(self):
            pass

    gph = types.ModuleType("globalPluginHandler")
    gph.GlobalPlugin = GlobalPlugin
    ui = types.ModuleType("ui")
    ui.message = lambda text, *a, **k: reader.say(str(text))
    api = types.ModuleType("api")
    api.getFocusObject = lambda: reader.focus
    api.getNavigatorObject = lambda: reader.navigator
    api.setNavigatorObject = lambda obj: setattr(reader, "navigator", obj)
    speech = types.ModuleType("speech")
    speech.speakMessage = lambda text, *a, **k: reader.say(str(text))
    speech.speakText = speech.speakMessage
    speech.cancelSpeech = reader.speech.cancel
    script_handler = types.ModuleType("scriptHandler")

    def script(**kwargs):
        def wrap(func):
            func.__nvdamac_gestures__ = list(kwargs.get("gestures", [])) + ([kwargs["gesture"]] if "gesture" in kwargs else [])
            return func
        return wrap
    script_handler.script = script
    add_on_handler = types.ModuleType("addonHandler")
    add_on_handler.initTranslation = lambda: None
    class AppModule:
        def __init__(self, processID=0, appName=""):
            self.processID, self.appName = processID, appName

        def terminate(self):
            pass

    amh = types.ModuleType("appModuleHandler")
    amh.AppModule = AppModule
    for module in (gph, amh, ui, api, speech, script_handler, add_on_handler):
        sys.modules[module.__name__] = module


def load(reader: Any) -> list:
    """Loads every add-on's global plugins and binds their gestures; returns the plugins."""
    root = addons_dir()
    if not root.is_dir():
        return []
    _install_api(reader)
    import builtins
    if not hasattr(builtins, "_"):
        from .i18n import _
        builtins._ = _
    plugins = []
    paths = [(p, None) for p in sorted(root.glob("*/globalPlugins/*.py"))] + \
            [(p, p.stem.lower()) for p in sorted(root.glob("*/appModules/*.py"))]
    for path, app in paths:
        try:
            spec = importlib.util.spec_from_file_location(f"nvdamac_addon_{path.parent.parent.name}_{path.stem}", path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            plugin = module.AppModule(0, app) if app else module.GlobalPlugin()
        except Exception:
            log.exception("add-on %s failed to load", path)
            continue
        plugins.append(plugin)
        gestures = {}
        for attr in dir(type(plugin)):
            if attr.endswith("__gestures") and isinstance(getattr(type(plugin), attr), dict):
                gestures.update(getattr(type(plugin), attr))
        for attr in dir(plugin):
            func = getattr(plugin, attr)
            for g in getattr(func, "__nvdamac_gestures__", []):
                gestures[g] = attr[len("script_"):] if attr.startswith("script_") else attr
        target = reader.app_gestures.setdefault(app, {}) if app else reader.addon_gestures
        for gesture, script_name in gestures.items():
            func = getattr(plugin, f"script_{script_name}", None)
            if func is not None:
                target[gesture_name(gesture)] = lambda func=func: func(None)
        log.info("add-on %s: %d gestures", path, len(gestures))
    return plugins
