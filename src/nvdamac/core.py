"""The screen reader: focus, the navigator object, browse and focus mode, and the commands.

NVDA's eventHandler, api, browseMode/treeInterceptorHandler, editableText and globalCommands, for
macOS. Platform glue (observers, the keyboard tap, the run loop) is in macos.py; this module only
gets elements, key presses and notifications, so tests drive it with fakes.
"""
from __future__ import annotations

import logging
import time
from typing import Any, Callable, Optional

from . import browsemode, symbols
from .browsemode import Buffer, QUICK_NAV, is_focus_mode_element, web_area_of
from .modes import Action, Chooser, ElementsList, Find, Menu, Setting, _label
from .i18n import _, ngettext, pgettext
from .presentation import descendant_text, join, name_text, object_speech
from .textreview import LINE_KEYS, caret_speech
from .settings import SettingsDialog

log = logging.getLogger(__name__)

# NVDA-key commands, named as NVDA names gestures; the NVDA key is Control+Option by default.
GLOBAL_GESTURES = {
    # NVDA's own keys (globalCommands.py, laptop layout: Macs have no numpad), the NVDA key being Caps
    # Lock; Windows' Alt is Option. Mac additions at the end.
    "nvda+1": "toggle_input_help",
    "nvda+shift+z": "toggle_sleep_mode",
    "nvda+l": "report_current_line",
    "nvda+leftBracket": "left_mouse_click", "nvda+rightBracket": "right_mouse_click",
    "nvda+control+leftBracket": "toggle_left_mouse_button", "nvda+control+rightBracket": "toggle_right_mouse_button",
    "nvda+shift+s": "report_current_selection",
    "nvda+f12": "report_time",
    "nvda+control+shift+upArrow": "increase_synth_setting", "nvda+control+shift+downArrow": "decrease_synth_setting",
    "nvda+control+shift+pageUp": "increase_large_synth_setting",
    "nvda+control+shift+pageDown": "decrease_large_synth_setting",
    "nvda+control+shift+rightArrow": "next_synth_setting", "nvda+control+shift+leftArrow": "previous_synth_setting",
    "nvda+2": "toggle_typed_characters", "nvda+3": "toggle_typed_words", "nvda+4": "toggle_command_keys",
    "nvda+option+k": "toggle_braille_auto_scroll", "nvda+option+l": "increase_braille_auto_scroll_rate",
    "nvda+option+j": "decrease_braille_auto_scroll_rate",
    "nvda+p": "cycle_symbol_level",
    "nvda+shift+m": "move_mouse_to_navigator", "nvda+shift+n": "move_navigator_to_mouse",
    "nvda+pageUp": "review_mode_next", "nvda+pageDown": "review_mode_previous",
    "nvda+shift+o": "report_navigator",
    "nvda+shift+delete": "report_location", "nvda+delete": "report_caret_location",
    "nvda+backspace": "navigator_to_focus", "nvda+shift+backspace": "navigator_move_focus",
    "nvda+shift+upArrow": "navigator_parent", "nvda+shift+rightArrow": "navigator_next",
    "nvda+shift+leftArrow": "navigator_previous", "nvda+shift+downArrow": "navigator_first_child",
    "nvda+enter": "activate_navigator",
    "nvda+control+home": "review_top", "nvda+control+end": "review_bottom",
    "nvda+upArrow": "review_previous_line", "nvda+shift+period": "review_current_line",
    "nvda+downArrow": "review_next_line",
    "nvda+shift+pageUp": "review_previous_page", "nvda+shift+pageDown": "review_next_page",
    "nvda+control+leftArrow": "review_previous_word", "nvda+control+period": "review_current_word",
    "nvda+control+rightArrow": "review_next_word",
    "nvda+home": "review_start_of_line", "nvda+end": "review_end_of_line",
    "nvda+leftArrow": "review_previous_character", "nvda+period": "review_current_character",
    "nvda+rightArrow": "review_next_character",
    "nvda+option+home": "review_start_of_selection", "nvda+option+end": "review_end_of_selection",
    "nvda+s": "toggle_speech",
    "nvda+control+space": "move_to_document",
    "nvda+space": "toggle_browse_mode",
    "nvda+q": "quit",
    "nvda+n": "menu",
    "nvda+shift+a": "review_say_all",
    "nvda+a": "say_all",
    "nvda+shift+f": "report_formatting",
    "nvda+f": "report_formatting_pressed",
    "nvda+option+d": "report_details_summary",
    "nvda+tab": "report_focus",
    "nvda+shift+end": "report_status_line_pressed",
    "nvda+control+shift+period": "report_focus_accelerator",
    "nvda+m": "toggle_mouse_tracking",
    "nvda+t": "report_title",
    "nvda+b": "speak_foreground",
    "nvda+f1": "navigator_dev_info",
    "nvda+control+shift+f1": "log_mark_then_copy",
    "nvda+u": "cycle_progress_bar_output",
    "nvda+5": "toggle_dynamic_content", "nvda+6": "toggle_caret_moves_review", "nvda+7": "toggle_focus_moves_navigator",
    "nvda+shift+b": "report_battery",
    "nvda+f2": "pass_next_key",
    "nvda+control+f1": "report_app_module_info",
    "nvda+control+g": "dialog_general", "nvda+control+s": "dialog_synthesizer", "nvda+control+v": "dialog_voice",
    "nvda+control+a": "dialog_braille", "nvda+control+u": "dialog_audio", "nvda+control+k": "dialog_keyboard",
    "nvda+control+m": "dialog_mouse", "nvda+control+o": "dialog_object_presentation",
    "nvda+control+b": "dialog_browse_mode", "nvda+control+d": "dialog_document_formatting",
    "nvda+control+w": "dialog_magnifier",
    "nvda+control+c": "save_configuration",
    "nvda+control+r": "revert_configuration",
    "nvda+control+z": "python_console",
    "nvda+control+t": "toggle_braille_tether",
    "nvda+option+t": "toggle_braille_mode",
    "nvda+c": "report_clipboard",
    "nvda+f9": "review_mark_start", "nvda+shift+f9": "review_move_to_start_marked", "nvda+f10": "review_copy",
    "nvda+control+f3": "reload_plugins",
    "nvda+k": "report_link_destination_pressed",
    "nvda+shift+rightBracket": "navigator_next_in_flow", "nvda+shift+leftBracket": "navigator_previous_in_flow",
    "nvda+control+p": "open_profiles",
    "nvda+option+m": "interact_with_math",
    "nvda+r": "ocr",
    "nvda+control+escape": "toggle_screen_curtain",
    "nvda+shift+w": "toggle_magnifier", "nvda+shift+equals": "magnifier_zoom_in",
    "nvda+shift+minus": "magnifier_zoom_out",
    "nvda+option+leftArrow": "magnifier_pan_left", "nvda+option+rightArrow": "magnifier_pan_right",
    "nvda+option+upArrow": "magnifier_pan_up", "nvda+option+downArrow": "magnifier_pan_down",
    "nvda+option+shift+leftArrow": "magnifier_pan_to_left_edge",
    "nvda+option+shift+rightArrow": "magnifier_pan_to_right_edge",
    "nvda+option+shift+upArrow": "magnifier_pan_to_top_edge",
    "nvda+option+shift+downArrow": "magnifier_pan_to_bottom_edge",
    "nvda+shift+i": "magnifier_cycle_filters", "nvda+shift+l": "magnifier_overview",
    "f6": "next_pane", "shift+f6": "previous_pane",
    "nvda+option+s": "cycle_sound_split",
    "nvda+option+r": "remote_toggle_connection", "nvda+option+tab": "remote_toggle_control",
    "nvda+x": "repeat_last_spoken", "nvda+control+x": "copy_last_spoken",
    "nvda+f7": "elements_list", "nvda+shift+space": "toggle_single_letter_nav",
    "nvda+control+f": "find", "nvda+f3": "find_next", "nvda+shift+f3": "find_previous",
    # Mac additions (VoiceOver's places, with keys NVDA leaves free)
    "nvda+d": "dock", "nvda+shift+d": "desktop",
    "nvda+command+m": "menu_bar", "nvda+command+e": "status_menus", "nvda+command+c": "control_center",
    "nvda+command+n": "notification_center", "nvda+command+space": "actions_menu",
    "nvda+f11": "remote_toggle_control", "nvda+shift+command+c": "remote_send_clipboard",
    "nvda+shift+y": "magnifier_cycle_tracking",
}

REVIEW_MODES = ("object", "document", "screen")

# Browse mode keys, no NVDA key: arrows read the page as in NVDA on Windows.
BROWSE_GESTURES = {
    # NVDA's browse mode keys (cursorManager, browseMode, documentBase); Command and Option variants
    # as Mac users press them too.
    "downArrow": "next_line", "upArrow": "previous_line",
    "rightArrow": "next_char", "leftArrow": "previous_char",
    "control+rightArrow": "next_word", "control+leftArrow": "previous_word",
    "option+rightArrow": "next_word", "option+leftArrow": "previous_word",
    "control+downArrow": "next_line", "control+upArrow": "previous_line",          # paragraphs
    "option+downArrow": "next_sentence", "option+upArrow": "previous_sentence",
    "control+home": "top", "control+end": "bottom",
    "command+upArrow": "top", "command+downArrow": "bottom",
    "home": "line_start", "end": "line_end",
    "command+leftArrow": "line_start", "command+rightArrow": "line_end",
    "pageDown": "page_down", "pageUp": "page_up",
    "comma": "past_container", "shift+comma": "container_start",
    "shift+rightArrow": "select_next_char", "shift+leftArrow": "select_previous_char",
    "shift+downArrow": "select_next_line", "shift+upArrow": "select_previous_line",
    "control+shift+rightArrow": "select_next_word", "control+shift+leftArrow": "select_previous_word",
    "option+shift+rightArrow": "select_next_word", "option+shift+leftArrow": "select_previous_word",
    "shift+end": "select_line_end", "shift+home": "select_line_start",
    "control+a": "select_all", "command+a": "select_all",
    "control+c": "copy", "command+c": "copy",
    "control+option+downArrow": "table_next_row", "control+option+upArrow": "table_previous_row",
    "control+option+rightArrow": "table_next_column", "control+option+leftArrow": "table_previous_column",
    "control+option+pageUp": "first_row", "control+option+pageDown": "last_row",
    "control+option+home": "first_column", "control+option+end": "last_column",
    "nvda+control+option+rightArrow": "say_all_row", "nvda+control+option+downArrow": "say_all_column",
    "nvda+control+option+leftArrow": "speak_row", "nvda+control+option+upArrow": "speak_column",
    "enter": "activate", "space": "activate",
    "escape": "stop",
}

SYMBOL_LEVELS = ("none", "some", "most", "all")
TEXT_ROLES = ("AXTextField", "AXTextArea", "AXComboBox", "AXSearchField")


def _translate_all() -> None:
    """Never called: lists messages for tools/import_nvda_locale.py."""
    _("Browse mode"); _("Focus mode"); _("No focus"); _("No next"); _("No previous")
    _("V&olume"); _("&Inflection"); _("&Language"); _("&Voice"); _("V&ariant"); _("&Rate"); _("Rate boos&t")
    _("&Pitch"); _("Exit"); _("Restart"); _("Add-on updates available"); _("Notify"); _("Disabled")
    _("Stable"); _("Beta"); _("Dev"); _("Any"); _("Font"); _("Document information"); _("Pages and spacing")
    _("Table information"); _("Elements"); _("grouping"); _("small caps"); _("no small caps"); _("Styles")
    _("Both Colors and Styles"); _("Small Caps"); _("&Bookmarks"); _("Cell &borders:")
    _("Ignore &blank lines for line indentation reporting"); _("Indent tone &duration (ms):"); _("Restart with debug logging enabled"); _("default")
    _("Restart with add-ons disabled and debug logging enabled"); _("What would you like to &do?")
    _("No objects inside"); _("NVDA started"); _("Exit NVDA"); pgettext("speechModes", "off")
    pgettext("speechModes", "talk"); _("Speech mode {mode}"); _("Symbol level %s")
    _("Speak typed characters {mode}"); _("on"); _("off"); _("Refreshed")
    pgettext("symbolLevel", "none"); pgettext("symbolLevel", "some"); pgettext("symbolLevel", "most")
    pgettext("symbolLevel", "all"); _("Mouse tracking on"); _("Mouse tracking off")
    _("Speak typed words {mode}"); _("cap %s"); _("Configuration saved"); _("Recognizing")
    _("Add-on Store"); pgettext("addonStore", "Installed add-ons"); _("Object review")
    _("Document review"); _("Screen review"); _("No formatting information"); _("bold"); _("italic")
    _("underlined"); _("There is no text on the clipboard"); _("No system battery"); _("Plugged in")
    _("Unplugged"); _("input help on. Press {gestureKeys} again to turn it off."); _("input help off")
    _("speak command keys on"); _("speak command keys off"); _("Sleep mode on"); _("Sleep mode off")
    _("(normal configuration)"); _("Configuration profiles"); _("&New"); _("NVDA Log Viewer")
    _("check box"); _("checked"); _("not checked"); _("combo box"); _("slider"); _("edit"); _("button")
    _("menu"); _("submenu"); _("OK"); _("Cancel"); _("NVDA Settings"); _("&Categories:")
    _("Configuration restored to factory defaults")
    ngettext("The clipboard contains a large amount of text. It is %s character long",
             "The clipboard contains a large amount of text. It is %s characters long", 2)
    ngettext("%d percent", "%d percent", 2)


from .morecommands import MORE_GESTURES, MoreCommands  # noqa: E402

# NVDA's own labels for its settings (gui/settingsDialogs.py).
LABELS = {
    ("speech", "sayCapForCapitals"): "Say &cap before capitals", ("speech", "beepForCapitals"): "&Beep for capitals",
    ("speech", "autoLanguageSwitching"): "Automatic language switching (when supported)",
    ("speech", "delayedCharacterDescriptions"): "delayed character descriptions on",
    ("speech", "unicodeNormalization"): "Unicode normalization",
    ("keyboard", "speechInterruptForCharacters"): "Speech &interrupt for typed characters",
    ("keyboard", "speechInterruptForEnter"): "Speech i&nterrupt for Enter key",
    ("keyboard", "beepForLowercaseWithCapslock"): "&Beep if typing lowercase letters when caps lock is on",
    ("keyboard", "useCapsLockAsNVDAModifierKey"): "Caps Lock",
    ("keyboard", "speakCommandKeys"): "Speak command &keys",
    ("mouse", "reportObjectRoleOnMouseEnter"): "Report role when mouse enters object",
    ("mouse", "audioCoordinatesOnMouseMove"): "Mouse audio coordinates on",
    ("virtualBuffers", "passThroughAudioIndication"): "Audio indication of focus and browse modes",
    ("virtualBuffers", "autoSayAllOnPageLoad"): "Automatic &Say All on page load",
    ("virtualBuffers", "autoFocusFocusableElements"): "Automatic focus mode for focus changes",
    ("virtualBuffers", "includeLayoutTables"): "Include l&ayout tables",
    ("virtualBuffers", "useScreenLayout"): "Use &screen layout (when supported)",
    ("presentation", "reportTooltips"): "Report &tooltips", ("presentation", "reportNotifications"): "Report &notifications",
    ("presentation", "reportKeyboardShortcuts"): "Report object shortcut &keys",
    ("presentation", "reportObjectPositionInformation"): "Report object &position information",
    ("presentation", "reportObjectDescriptions"): "Report object &descriptions",
    ("presentation", "reportBackgroundProgressBars"): "Report background progress bars",
    ("presentation", "reportDynamicContentChanges"): "Report dynamic &content changes",
    ("reviewCursor", "followFocus"): "Follow system &focus", ("reviewCursor", "followCaret"): "Follow System &Caret",
    ("reviewCursor", "simpleReviewMode"): "&Simple review mode",
    ("general", "playStartAndExitSounds"): "Play sounds when starting or exiting NVDA",
    ("general", "showWelcomeDialogAtStartup"): "Show this dialog when NVDA starts",
    ("general", "saveConfigurationOnExit"): "&Save configuration when exiting NVDA",
    ("braille", "showCursor"): "Show cursor", ("braille", "speakOnRouting"): "Speak when routing",
    ("braille", "autoScroll"): "Auto scroll",
}


FOCUS_CONTAINERS = ("AXGroup", "AXScrollArea", "AXSplitGroup", "AXLayoutArea", "AXUnknown")


def focused_descendant(element: Any, limit: int = 300) -> Any:
    """SwiftUI (System Settings and many apps) reports the focus on a whole page, a nameless group,
    while one control in it has the keyboard focus: that control is what NVDA reads."""
    if element.role in ("AXOutline", "AXTable", "AXList"):
        rows = element.get("AXSelectedRows") or element.get("AXSelectedChildren") or []
        # A list with the focus: its selected item, as NVDA.
        return focused_descendant(rows[0], limit) if rows and rows[0] != element else element
    if element.role == "AXGroup" and not name_text(element):
        # Finder's icon view: each icon is a nameless (and "disabled") group around the file's picture,
        # which has the name and the selection.
        kids = element.get("AXChildren") or []
        if 0 < len(kids) <= 3:
            named = [k for k in kids if k.get("AXSelected") is True and name_text(k)] or \
                [k for k in kids if name_text(k)]
            if named:
                return named[0]
    if element.role not in FOCUS_CONTAINERS or name_text(element):
        return element
    from .ax import busy
    deadline = time.monotonic() + 0.3
    queue, seen = list(element.get("AXChildren") or []), 0
    while queue and seen < limit and time.monotonic() < deadline and not busy():
        node = queue.pop(0)
        seen += 1
        if node.get("AXFocused") is True:
            return focused_descendant(node, limit - seen) if node.role in FOCUS_CONTAINERS else node
        queue.extend(node.get("AXChildren") or [])
    return element


class ScreenReader(MoreCommands):
    def __init__(self, speech: Any, conf: Optional[dict] = None, system: Any = None,
                 on_quit: Optional[Callable[[], None]] = None):
        from . import config
        self.speech = speech
        self.conf = conf or config.load()
        self._sync_formatting()
        self.system = system            # the system-wide element
        self.on_quit = on_quit
        self.focus: Any = None
        self.navigator: Any = None
        self.buffer: Optional[Buffer] = None
        self.focus_mode = False          # in a web page: keys go to the page instead of browse mode
        self.last_key: Optional[str] = None
        self.selections: dict = {}       # text element -> (range, text) last seen
        self.gestures = {**GLOBAL_GESTURES, **MORE_GESTURES}
        self.browse_gestures = dict(BROWSE_GESTURES)
        self.modal = None                # elements list, find, menu
        self.last_find = ""
        self.word = ""                   # the word being typed (speak typed words)
        self._last_char_report = (0.0, None)
        self._last_mouse_text: Optional[str] = None
        self.braille = None              # braille.Display, when one is connected
        self.addon_gestures: dict = {}   # gesture -> callable, from add-ons
        self.save_config: Callable[[], None] = lambda: None
        self.review = None               # review cursor, made from the navigator when first used
        self.virtual_document = False    # the buffer is an OCR result, not a page
        self.app_name = ""               # the frontmost app, for add-on app modules
        self.app_gestures: dict = {}     # app name -> {gesture: callable}
        self.plugins: list = []          # (app name or None, plugin): add-ons' global plugins and app modules
        self.focus_gestures: dict = {}   # gestures of the focus object's overlay classes (add-ons)
        self.ocr_recognize = None        # (element) -> lines; set by macos.run
        self.run_async = None            # (work, then); set by macos.run
        self.review_mode = "object"
        self.input_help = False
        self.sleeping_apps: set = set()
        self.base_conf = self.conf       # the normal configuration; self.conf may have a profile on top
        self.profile: Optional[str] = None
        self._last_time_report = 0.0
        self.speech_listeners: list = []  # called with everything spoken (speech viewer)
        self.viewers = None
        self._hook_speech()
        self._apply_user_gestures()

    # Helpers ------------------------------------------------------------------------------------
    play_sound: Optional[Callable[[str], None]] = None       # NVDA's waves by name; set by macos.run

    def sound(self, name: str) -> bool:
        if self.play_sound is None:
            return False
        try:
            audio = self.conf.get("audio", {})
            volume = (self.conf["speech"].get("volume", 100) if audio.get("soundVolumeFollowsVoice")
                      else audio.get("soundVolume", 100)) / 100
            try:
                self.play_sound(name, volume)
            except TypeError:
                self.play_sound(name)
            return True
        except Exception:
            log.debug("sound %s", name, exc_info=True)
            return False

    def _mode_sound(self, name: str) -> bool:
        """NVDA's audio indication of focus and browse modes (on by default): a sound, not words."""
        return self.conf["virtualBuffers"].get("passThroughAudioIndication", True) and self.sound(name)

    def _sync_formatting(self) -> None:
        from . import browsemode, config, presentation
        presentation.OPTIONS = self.conf.setdefault("presentation", {})
        speech_conf = self.conf["speech"]
        if getattr(self, "speech", None) is not None:
            for key, default in (("pitch", 50), ("volume", 100), ("inflection", 50)):
                if speech_conf.get(key, default) != getattr(self.speech, key, default):
                    getattr(self.speech, f"set_{key}", lambda v: None)(speech_conf.get(key, default))
            if speech_conf.get("variant") != getattr(self.speech, "variant", None) and hasattr(self.speech, "set_variant"):
                self.speech.set_variant(speech_conf.get("variant"))
            if bool(speech_conf.get("rateBoost", False)) != getattr(self.speech, "rate_boost", False) \
                    and hasattr(self.speech, "set_rate_boost"):
                self.speech.set_rate_boost(speech_conf.get("rateBoost", False))
            from . import i18n as _i18n
            from . import symbols as _symbols
            voice_lang = None
            if speech_conf.get("trustVoiceLanguage", True):
                try:
                    voice_lang = self.speech.voice_language()
                except Exception:
                    voice_lang = None
            # Only a language NVDA has symbols for; otherwise NVDA's own.
            if voice_lang and voice_lang.split("_")[0] not in {l.split("_")[0] for l in _i18n.available_languages()}:
                voice_lang = None
            _symbols.VOICE_LANGUAGE = voice_lang
            self.speech.say_cap = speech_conf.get("sayCapForCapitals", False)
            self.speech.beep_caps = speech_conf.get("beepForCapitals", False)
            self.speech.cap_pitch_change = speech_conf.get("capPitchChange", 30)
        browsemode.MAX_LINE_LENGTH = self.conf["virtualBuffers"].get("maxLineLength", 100)
        self._sync_dictionaries()
        settings = self.conf.setdefault("documentFormatting", dict(config.DEFAULTS["documentFormatting"]))
        browsemode.FORMATTING = settings
        from . import symbols
        if symbols.INCLUDE_CLDR != self.conf["speech"].get("includeCLDR", True):
            symbols.INCLUDE_CLDR = self.conf["speech"].get("includeCLDR", True)
            symbols.processor.cache_clear()

    def _hook_speech(self) -> None:
        """Lets listeners (the speech viewer) see what the synthesiser is given."""
        speech = self.speech
        if getattr(speech, "_nvdamac_hooked", False):
            return
        original = speech.speak

        def speak(text, *args, **kwargs):
            for listener in self.speech_listeners:
                listener(text)
            if isinstance(text, str) and self.conf["speech"].get("unicodeNormalization"):
                import unicodedata
                text = unicodedata.normalize("NFKC", text)
            if text and not kwargs.get("raw") and isinstance(text, str):
                self.last_spoken = text
            if self.speech_mode == "off":
                return None
            if self.speech_mode == "beeps":
                from .addonapi import beep
                beep(1000, 30)
                return None
            return original(text, *args, **kwargs)
        speech.speak = speak
        speech._nvdamac_hooked = True

    def _viewers(self):
        if self.viewers is None:
            from .viewer import Viewers
            self.viewers = Viewers(self)
            self.speech_listeners.append(self.viewers.spoken)
        return self.viewers

    # macOS places: menu bar, status menus, Control Center, Notification Center, Dock -----------------
    system: Any = None                   # system.MacSystem, set by macos.run
    _last_menu_bar = 0.0

    def cmd_menu_bar(self):
        """NVDA+Shift+M: opens the Apple menu (Left/Right go to the app's menus, as with Control+F2);
        twice quickly: the status menus."""
        from . import system
        now = time.monotonic()
        if now - self._last_menu_bar < self.multi_press_timeout():
            self._last_menu_bar = 0.0
            self.cmd_status_menus()
            return
        self._last_menu_bar = now
        items = system.menu_bar_items(self.system.frontmost() if self.system else None)
        if not items:
            self.say(_("No menu bar"))
            return
        items[0].perform("AXPress")
        self.menu_open = True
        self.say(join((system.label(items[0]) or "Apple", _("menu"))))

    def cmd_status_menus(self):
        """NVDA+Shift+E: the status menus on the right of the menu bar (Wi-Fi, battery, clock, apps'
        menu extras) as a list; Enter opens one."""
        from . import system
        items = system.extras(self.system.all_apps() if self.system else [])
        self.modal = Chooser(self.say, _("Status menus"),
                             [(system.label(i), lambda i=i: i.perform("AXPress")) for i in items])
        if self.modal.closed:
            self.modal = None

    def cmd_control_center(self):
        from . import system
        center = self.system.control_center() if self.system else None
        items = system.extras([center]) if center is not None else []
        target = next((i for i in items if "controlcenter" in str(i.get("AXIdentifier") or "").lower()),
                      items[-1] if items else None)
        if target is None:
            self.say(_("Control Center"))
            return
        target.perform("AXPress")
        self.say(_("Control Center"))

    def cmd_notification_center(self):
        """NVDA+Shift+N: the notifications on screen as a document; opens Notification Center first
        when none are showing."""
        from . import system
        center = self.system.notification_center() if self.system else None
        lines = system.notification_lines(center)
        if lines:
            self.show_document([_("Notification Center")] + lines)
            return
        clock = next((i for i in system.extras([self.system.control_center()] if self.system else [])
                      if "clock" in str(i.get("AXIdentifier") or "").lower()), None)
        if clock is None:
            self.say(_("No notifications"))
            return
        clock.perform("AXPress")                # the clock opens Notification Center

        def read():
            found = system.notification_lines(self.system.notification_center())
            if found:
                self.show_document([_("Notification Center")] + found)
            else:
                self.say(_("No notifications"))
        if self.call_later:
            self.call_later(1.0, read)
        else:
            read()

    def tooltip_shown(self, tip: Any) -> None:
        """A tooltip appeared (AXHelpTag): read when NVDA's "Report tooltips" is on."""
        if self.conf["presentation"].get("reportTooltips", False):
            text = descendant_text(tip) or name_text(tip)
            if text:
                self.speech.speak(text, interrupt=False)

    def notification_banner(self, window: Any) -> None:
        """A notification appeared (a window of Notification Center): read it, as NVDA reads toasts."""
        from .review import screen_text
        text = " ".join(line for line in screen_text(window).splitlines() if line.strip())
        if text and self.app_name not in self.sleeping_apps and \
                self.conf["presentation"].get("reportNotifications", True) and \
                self.conf["presentation"].get("reportDynamicContentChanges", True):
            self.speech.speak(text, interrupt=False)
            if self.braille is not None:
                self.braille.show(text)

    def cmd_dock(self):
        """NVDA+Shift+D: the Dock's apps, folders and Trash as a list; Enter opens one."""
        from . import system
        items = system.dock_items(self.system.dock() if self.system else None)
        self.modal = Chooser(self.say, _("Dock"), [(system.dock_label(i), lambda i=i: i.perform("AXPress"))
                                                   for i in items])
        if self.modal.closed:
            self.modal = None

    def cmd_desktop(self):
        """NVDA+Shift+D (Caps Lock+Shift+D, as VoiceOver): to the desktop; arrows go through its icons
        (Finder's own), Command+O or Command+Down opens one."""
        from . import system
        if self.system is not None:
            self.system.activate("com.apple.finder")
        finder = self.system.finder() if self.system else None
        area = system.desktop_area(finder)
        if area is None:
            self.say(_("Desktop"))
            return
        icons = system.desktop_icons(area)
        container = icons[0].get("AXParent") if icons else area
        try:
            (container or area).set("AXFocused", True)
            if icons and container is not None:
                container.set("AXSelectedChildren", [icons[0].ref] if hasattr(icons[0], "ref") else [icons[0]])
        except Exception:
            log.debug("desktop focus", exc_info=True)
        first = system.label(icons[0]) if icons else ""
        self.say(join((_("Desktop"), first,
                       _("{number} of {total}").format(number=1, total=len(icons)) if icons else "")))

    # NVDA's other global commands -----------------------------------------------------------------
    pass_next = False
    set_clipboard: Optional[Callable[[str], None]] = None     # set by macos.run
    element_at: Optional[Callable[[float, float], Any]] = None
    element_frame: Optional[Callable[[Any], Any]] = None
    curtain: Any = None
    _review_mark: Optional[int] = None
    _last_repeat = 0.0
    _synth_setting = 0

    def cmd_pass_next_key(self):
        self.say(_("Pass next key through"))
        self.pass_next = True

    def _center(self, element):
        frame = self.element_frame(element) if (self.element_frame and element is not None) else None
        return (frame[0] + frame[2] / 2, frame[1] + frame[3] / 2) if frame else None

    def _mouse_click(self, right: bool):
        if self.mouse_click is None or self.mouse_position is None:
            return
        self.say(_("Right click") if right else _("Left click"))
        x, y = self.mouse_position()
        self.mouse_click(x, y, right)

    def cmd_left_mouse_click(self):
        self._mouse_click(False)

    def cmd_right_mouse_click(self):
        self._mouse_click(True)

    def cmd_move_mouse_to_navigator(self):
        point = self._center(self.navigator)
        if point and self.mouse_move:
            self.mouse_move(*point)
            self._speak_navigator()

    def cmd_move_navigator_to_mouse(self):
        if self.mouse_position and self.element_at:
            element = self.element_at(*self.mouse_position())
            if element is not None:
                self.navigator, self.review = element, None
                self._speak_navigator()

    def cmd_report_current_selection(self):
        text = ""
        if self.focus is not None and not self.browse_mode:
            text = self.focus.get("AXSelectedText") or ""
        self.say(_("selected %s") % text if text else _("No selection"))

    def cmd_report_status_line(self):
        from .presentation import descendant_text
        window = self.focus.get("AXWindow") if self.focus is not None else None
        status = None
        stack = list((window.get("AXChildren") or []) if window is not None else [])
        seen = 0
        while stack and seen < 2000:
            node = stack.pop(0)
            seen += 1
            if node.subrole == "AXApplicationStatus" or node.role == "AXStatusBar" or \
                    str(node.get("AXRoleDescription") or "").lower() in ("status bar", "status"):
                status = node
                break
            stack.extend(node.get("AXChildren") or [])
        text = (descendant_text(status) or name_text(status)) if status is not None else ""
        self.say(text or _("No status line found"))

    def cmd_report_link_destination(self):
        element = self.buffer.element if self.browse_mode else self.navigator
        while element is not None and element.role != "AXLink":
            element = element.get("AXParent")
        url = element.get("AXURL") if element is not None else None
        self.say(str(url) if url else _("Not a link."))

    def cmd_repeat_last_spoken(self):
        """NVDA+X: the last thing spoken again; twice quickly, copied to the clipboard."""
        text = self.last_spoken
        now = time.monotonic()
        if now - self._last_repeat < self.multi_press_timeout() and text and self.set_clipboard:
            self._last_repeat = 0.0
            self.set_clipboard(text)
            self.say(_("Copied to clipboard"))
            self.last_spoken = text
            return
        self._last_repeat = now
        if text:
            self.say(text)
            self.last_spoken = text

    def _toggle(self, section: str, key: str, on: str, off: str):
        value = not self.conf[section].get(key, True)
        self.conf[section][key] = value
        self.say(_(on) if value else _(off))

    def cmd_toggle_dynamic_content(self):
        self._toggle("presentation", "reportDynamicContentChanges",
                     "report dynamic content changes on", "report dynamic content changes off")

    def cmd_toggle_caret_moves_review(self):
        self._toggle("reviewCursor", "followCaret", "caret moves review cursor on", "caret moves review cursor off")

    def cmd_toggle_focus_moves_navigator(self):
        self._toggle("reviewCursor", "followFocus", "focus moves navigator object on", "focus moves navigator object off")

    def cmd_toggle_screen_curtain(self):
        """NVDA+Escape: screen curtain, the screen black for privacy while the computer is used."""
        if self.curtain is None:
            try:
                from .viewer import ScreenCurtain
                self.curtain = ScreenCurtain()
            except Exception:
                log.exception("screen curtain")
                return
            if self.conf.get("screenCurtain", {}).get("playToggleSounds", True):
                self.sound("screenCurtainOn")
            self.say(_("Screen curtain enabled"))
        else:
            self.curtain.close()
            self.curtain = None
            if self.conf.get("screenCurtain", {}).get("playToggleSounds", True):
                self.sound("screenCurtainOff")
            self.say(_("Screen curtain disabled"))

    def cmd_review_start_of_line(self):
        self._review_say(self._review().start_of_line(), "blank", char=True)

    def cmd_review_end_of_line(self):
        self._review_say(self._review().end_of_line(), "blank", char=True)

    def cmd_review_top(self):
        self._review_say(self._review().top(), "blank")

    def cmd_review_bottom(self):
        self._review_say(self._review().bottom(), "blank")

    def cmd_review_say_all(self):
        review = self._review()
        self.speech.cancel()
        lines = review.text[review.pos:].splitlines()
        for line in lines:
            if line.strip():
                self.speech.speak(line, interrupt=False)

    def cmd_review_mark_start(self):
        self._review_mark = self._review().pos
        self.say(_("Start marked"))

    def cmd_review_copy(self):
        review = self._review()
        if self._review_mark is None:
            self.say(_("No start marker set"))
            return
        start, end = sorted((self._review_mark, review.pos))
        text = review.text[start:end + 1]
        if self.set_clipboard and text:
            self.set_clipboard(text)
            self.say(_("Copied to clipboard"))
            self._review_mark = None

    def _synth_controls(self) -> list:
        """NVDA's synth settings ring: the synthesizer's own settings, as in the Speech category
        (Language, Voice, Variant, Rate, Rate boost, Pitch, Volume, Inflection, whichever it has)."""
        from .settings import Button, Text, panels
        out = []
        for control in panels(self)[1].controls:
            if isinstance(control, (Text, Button)):
                continue
            if control.label.startswith("Automatic language"):
                break
            out.append(control)
        return out

    def _speak_synth_setting(self):
        controls = self._synth_controls()
        if not controls:
            return
        control = controls[self._synth_setting % len(controls)]
        self.say(f"{_(control.label).replace('&', '').rstrip(':')} {control.value_text()}")

    def cmd_next_synth_setting(self):
        self._synth_setting += 1
        self._speak_synth_setting()

    def cmd_previous_synth_setting(self):
        self._synth_setting -= 1
        self._speak_synth_setting()

    def _change_synth_setting(self, step: int):
        from .settings import CheckBox, Slider
        controls = self._synth_controls()
        if not controls:
            return
        control = controls[self._synth_setting % len(controls)]
        if isinstance(control, CheckBox):
            control.toggle()
        elif isinstance(control, Slider):
            control.change(step * 5)
        else:
            control.change(step)
        self._speak_synth_setting()

    def cmd_increase_synth_setting(self):
        self._change_synth_setting(1)

    def cmd_decrease_synth_setting(self):
        self._change_synth_setting(-1)

    def cmd_speak_foreground(self):
        """NVDA+B: the whole window in front, read from the top."""
        from .review import screen_text
        window = self.focus.get("AXWindow") if self.focus is not None else None
        if window is None:
            return
        self.say(name_text(window))
        for line in screen_text(window).splitlines():
            self.speech.speak(line, interrupt=False)

    def cmd_navigator_dev_info(self):
        """NVDA+F1: everything the navigator object exposes, in the log and as a document."""
        element = self.navigator
        if element is None:
            return
        lines = ["Developer info for navigator object:"]
        names = element.attribute_names() if hasattr(element, "attribute_names") else list(getattr(element, "attrs", {}))
        for name in names:
            try:
                value = element.get(name)
            except Exception as e:
                value = e
            lines.append(f"{name}: {str(value)[:300]!s}")
        if hasattr(element, "actions"):
            lines.append(f"actions: {', '.join(element.actions())}")
        # What is inside, a few levels down: what a bug report needs when something is read badly.
        lines.append("Inside:")
        budget = [80]

        def inside(node, depth):
            for child in node.get("AXChildren") or []:
                if budget[0] <= 0 or depth > 5:
                    return
                budget[0] -= 1
                attrs = {a: child.get(a) for a in ("AXTitle", "AXDescription", "AXValue", "AXIdentifier")}
                shown = ", ".join(f"{k[2:]}={str(v)[:60]!r}" for k, v in attrs.items() if v not in (None, ""))
                lines.append(f"{'  ' * depth}{child.role}/{child.subrole} {shown}")
                inside(child, depth + 1)
        try:
            inside(element, 1)
        except Exception as e:
            lines.append(f"({e})")
        for line in lines:
            log.info("%s", line)
        self.show_document(lines)

    def cmd_actions_menu(self):
        """NVDA+Command+Space (VoiceOver's VO+Command+Space): the actions of the navigator object,
        apps' own custom actions included (Swift and SwiftUI apps' Archive, Reply, Delete...)."""
        element = self.navigator
        if element is None or not hasattr(element, "actions"):
            return
        names = [a for a in element.actions() if a not in ("AXScrollToVisible",)]
        describe = getattr(element, "action_description", lambda a: a)
        items = [(describe(a), lambda a=a: element.perform(a)) for a in names]
        self.modal = Chooser(self.say, _("Actions"), items)
        if self.modal.closed:
            self.modal = None
            self.say(_("No actions"))

    def cmd_python_console(self):
        """NVDA+Command+Z: NVDA's Python console, spoken."""
        from .modes import PythonConsole
        import sys
        namespace = {"reader": self, "focus": self.focus, "nav": self.navigator, "speech": self.speech,
                     "conf": self.conf, "buffer": self.buffer}
        for name in ("api", "ui", "controlTypes", "tones", "speech_api"):
            if name in sys.modules:
                namespace[name] = sys.modules[name]
        self.modal = PythonConsole(self.say, self.speech.speak_character, namespace)

    def cmd_report_app_module_info(self):
        """NVDA+Shift+F1: the app's executable name (what an app module is named after) and the add-on
        app modules loaded for it."""
        loaded = [type(p).__module__.split("_")[-1] for app, p in self.plugins if app == self.app_name]
        self.say(join((self.app_name or "", ", ".join(loaded))))

    def cmd_report_location(self):
        frame = self.element_frame(self.navigator) if (self.element_frame and self.navigator is not None) else None
        if not frame:
            self.say(_("No location information"))
            return
        x, y, w, h = (int(v) for v in frame)
        self.say(f"{w} × {h}, {x}, {y}")

    def cmd_revert_configuration(self):
        from . import config
        fresh = config.load()
        self.base_conf.clear()
        self.base_conf.update(fresh)
        if self.profile:
            self.conf = config.apply_profile(self.base_conf, self.profile)
        self.speech.symbol_level = self.conf["speech"]["symbolLevel"]
        self._sync_formatting()
        self.say(_("Configuration applied"))

    def cmd_open_config_directory(self):
        import subprocess
        from . import config
        folder = config.path().parent
        folder.mkdir(parents=True, exist_ok=True)
        subprocess.run(["open", str(folder)], check=False)

    def _delayed_description(self, char: str) -> None:
        """NVDA's delayed character descriptions: after a moment on a character, its description."""
        if not self.conf["speech"].get("delayedCharacterDescriptions") or not char.strip() or not self.call_later:
            return
        caret = self.buffer.caret if self.buffer is not None else None

        def speak():
            if self.buffer is not None and self.buffer.caret == caret:
                description = symbols.description(char)
                if description:
                    self.speech.speak(description, interrupt=False, raw=True)
        self.call_later(1.0, speak)

    def cmd_toggle_delayed_descriptions(self):
        value = not self.conf["speech"].get("delayedCharacterDescriptions", False)
        self.conf["speech"]["delayedCharacterDescriptions"] = value
        self.say(_("delayed character descriptions on") if value else _("delayed character descriptions off"))

    def cmd_toggle_mouse_audio_coordinates(self):
        value = not self.conf["mouse"].get("audioCoordinatesOnMouseMove", False)
        self.conf["mouse"]["audioCoordinatesOnMouseMove"] = value
        self.say(_("Mouse audio coordinates on") if value else _("Mouse audio coordinates off"))

    PROGRESS_OUTPUTS = ("off", "speak", "beep", "both")

    def cmd_cycle_progress_bar_output(self):
        current = self.conf["presentation"].get("progressBarOutput", "beep")
        new = self.PROGRESS_OUTPUTS[(self.PROGRESS_OUTPUTS.index(current) + 1) % 4] if current in self.PROGRESS_OUTPUTS else "beep"
        self.conf["presentation"]["progressBarOutput"] = new
        self.say({"off": _("off"), "speak": _("Speak"), "beep": _("Beep"), "both": _("Speak and beep")}[new])

    _last_progress: dict = {}

    def progress_changed(self, element: Any) -> bool:
        """A progress bar moved: beeps rising with it, and/or every 10 percent spoken, as NVDA."""
        mode = self.conf["presentation"].get("progressBarOutput", "beep")
        if element.role not in ("AXProgressIndicator", "AXLevelIndicator") or mode == "off":
            return False
        value, maximum = element.get("AXValue"), element.get("AXMaxValue") or 100
        minimum = element.get("AXMinValue") or 0
        try:
            percent = 100.0 * (float(value) - float(minimum)) / max(float(maximum) - float(minimum), 1e-9)
        except (TypeError, ValueError):
            return False
        last = self._last_progress.get(element)
        if last is not None and int(last) == int(percent):
            return True
        self._last_progress = {element: percent}
        if mode in ("beep", "both"):
            from .addonapi import beep
            beep(110 * 2 ** (percent / 25.0), 40)
        if mode in ("speak", "both") and (last is None or int(percent) // 10 != int(last) // 10):
            self.speech.speak(f"{int(percent)}%", interrupt=False)
        return True

    # Magnifier (NVDA's keys and messages) ---------------------------------------------------------
    magnifier: Any = None

    def _magnifier_points(self):
        def focus():
            return self._center(self.focus)

        def navigator():
            return self._center(self.navigator)

        def mouse():
            return self.mouse_position() if self.mouse_position else None
        return focus, mouse, navigator

    def cmd_toggle_magnifier(self):
        if self.magnifier is not None:
            self.magnifier.close()
            self.magnifier = None
            self.say(pgettext("magnifier", "Magnifier disabled"))
            return
        if self.curtain is not None:
            self.say(_("Screen curtain enabled"))
            return
        if not self._need_capture():
            return
        try:
            from .magnifier import Magnifier
            settings = self.conf.setdefault("magnifier", {"zoom": 2.0, "filter": "normal"})
            self.magnifier = Magnifier(*self._magnifier_points(), zoom=settings.get("zoom", 2.0),
                                       filter_name=settings.get("filter", "normal"))
            self.magnifier.follow.update(mouse=settings.get("followMouse", True), focus=settings.get("followFocus", True),
                                         navigator=settings.get("followNavigator", True))
        except Exception:
            log.exception("magnifier")
            return
        self.say(pgettext("magnifier", "Magnifier enabled"))

    def _zoom(self, step: float):
        from .magnifier import MAX_ZOOM, MIN_ZOOM, STEP
        if self.magnifier is None:
            if step > 0:
                self.cmd_toggle_magnifier()
            return
        zoom = max(MIN_ZOOM, min(MAX_ZOOM, self.magnifier.zoom + step * STEP))
        self.magnifier.zoom = zoom
        self.conf.setdefault("magnifier", {})["zoom"] = zoom
        self.say(pgettext("magnifier", "{zoomLevel}x").format(zoomLevel=f"{zoom:.1f}"))

    def cmd_magnifier_zoom_in(self):
        self._zoom(1)

    def cmd_magnifier_zoom_out(self):
        self._zoom(-1)

    def cmd_magnifier_cycle_filters(self):
        from .magnifier import FILTERS
        if self.magnifier is None:
            return
        new = FILTERS[(FILTERS.index(self.magnifier.filter) + 1) % len(FILTERS)]
        self.magnifier.set_filter(new)
        self.conf.setdefault("magnifier", {})["filter"] = new
        names = {"normal": pgettext("magnifier", "Normal"), "grayscale": pgettext("magnifier", "Grayscale"),
                 "inverted": pgettext("magnifier", "Inverted")}
        self.say(pgettext("magnifier", "Color filter {filter}").format(filter=names[new]))

    def cmd_magnifier_overview(self):
        if self.magnifier is not None:
            self.magnifier.overview = not self.magnifier.overview

    def cmd_magnifier_cycle_tracking(self):
        """Follow all, then only the focus, the mouse or the navigator object."""
        if self.magnifier is None:
            return
        modes = ["all", "focus", "mouse", "navigator"]
        current = next((m for m in modes[1:] if all(self.magnifier.follow[k] == (k == m) for k in self.magnifier.follow)), "all")
        new = modes[(modes.index(current) + 1) % len(modes)]
        for k in self.magnifier.follow:
            self.magnifier.follow[k] = new in ("all", k)
        names = {"focus": pgettext("magnifier", "System focus"), "mouse": pgettext("magnifier", "Mouse"),
                 "navigator": pgettext("magnifier", "Navigator object")}
        self.say(", ".join(names[k] for k in self.magnifier.follow if self.magnifier.follow[k]))

    def _magnifier_pan(self, dx, dy):
        if self.magnifier is not None:
            self.magnifier.pan_by(dx, dy)

    def cmd_magnifier_pan_left(self): self._magnifier_pan(-1, 0)
    def cmd_magnifier_pan_right(self): self._magnifier_pan(1, 0)
    def cmd_magnifier_pan_up(self): self._magnifier_pan(0, -1)
    def cmd_magnifier_pan_down(self): self._magnifier_pan(0, 1)

    # NVDA Remote Access ------------------------------------------------------------------------
    remote: Any = None
    relay: Any = None
    call_main: Optional[Callable[[Callable[[], None]], None]] = None   # to the run loop; set by macos.run

    def _open_remote(self):
        from .modes import RemoteConnect
        if self.remote is not None:
            items = [Action(_("Disconnect"), self.cmd_remote_disconnect),
                     Action(pgettext("remote", "&Send clipboard").replace("&", ""), self.cmd_remote_send_clipboard)]
            self.modal = Menu(self.say, items)
            return
        self.modal = RemoteConnect(self.say, self.speech.speak_character, self.conf["remote"], self.remote_connect)

    def remote_connect(self, values: dict, use_ssl: bool = True):
        from . import remote
        settings = self.conf["remote"]
        settings.update({k: values[k] for k in ("host", "key", "mode") if k in values})
        host, mode = settings["host"], settings["mode"]
        if mode == "local":                    # NVDA's "host locally": a relay here, controlled through it
            try:
                self.relay = remote.Relay(settings["key"], settings.get("port", remote.SERVER_PORT), use_ssl=use_ssl)
            except Exception as e:
                log.exception("relay")
                self.say(f"{_('Unable to connect to the remote computer')} {e}")
                return
            host, mode = "127.0.0.1", remote.FOLLOWER
        self.remote = remote.RemoteSession(self, host, settings.get("port", remote.SERVER_PORT), settings["key"],
                                           mode, use_ssl=use_ssl, main=self.call_main)

    def cmd_remote_disconnect(self):
        if self.remote is None:
            self.say(pgettext("remote", "Not connected"))
            return
        self.remote.close()
        self.remote = None
        if self.relay is not None:
            self.relay.close()
            self.relay = None
        self.say(_("Disconnected"))

    def cmd_remote_toggle_control(self):
        """NVDA+F11: the keyboard goes to the other computer, or back here."""
        from . import remote
        if self.remote is None or self.remote.mode != remote.LEADER:
            self.say(pgettext("remote", "Not the controlling computer") if self.remote else pgettext("remote", "Not connected"))
            return
        self.remote.sending_keys = not self.remote.sending_keys
        self.say(pgettext("remote", "Controlling remote computer") if self.remote.sending_keys
                 else pgettext("remote", "Controlling local computer"))

    def cmd_remote_send_clipboard(self):
        if self.remote is None:
            self.say(pgettext("remote", "Not connected"))
            return
        text = self.clipboard_text() if self.clipboard_text else None
        if not text:
            self.say(pgettext("remote", "Unable to send clipboard"))
            return
        self.remote.push_clipboard(text)
        self.say(pgettext("remote", "Clipboard sent"))

    settings_window: Any = None

    def cmd_settings_window(self):
        """NVDA's settings as a real window (for sighted helpers, and VoiceOver users): every setting
        of the NVDA menu and the document formatting settings as pop-up menus."""
        try:
            from .settingswindow import SettingsWindow
            if self.settings_window is not None:
                self.settings_window.close()
            self.settings_window = SettingsWindow(self.menu_items(), self._formatting_settings(),
                                                  lambda: (self.save_settings(), self.say(_("Configuration saved"))))
        except Exception:
            log.exception("settings window")

    def _formatting_settings(self) -> list:
        settings = self.conf["documentFormatting"]
        on_off = lambda v: _("on") if v else _("off")  # noqa: E731

        def flag(key):
            def apply(value):
                settings[key] = value
            return apply
        labels = (("reportFontName", "&Font name"), ("reportFontSize", "Font &size"),
                  ("reportFontAttributes", "Font attrib&utes"), ("reportColor", "&Colors"),
                  ("reportSpellingErrors", "spelling error"), ("reportHeadings", "&Headings"),
                  ("reportLinks", "Lin&ks"), ("reportLists", "&Lists"), ("reportTables", "&Tables"),
                  ("reportLandmarks", "landmark"), ("reportGraphics", "&Graphics"))
        return [Setting(_label(label), [True, False], settings.get(key, True), flag(key), on_off)
                for key, label in labels]

    # Vision: focus highlight ------------------------------------------------------------------------
    highlighter: Any = None

    def cmd_toggle_highlighter(self):
        """NVDA's Focus Highlight: frames around the focus, the navigator object and the browse cursor."""
        if self.highlighter is not None:
            self.highlighter.close()
            self.highlighter = None
            self.conf.setdefault("vision", {})["highlight"] = False
            self.say(_("off"))
            return
        try:
            from .highlighter import Highlighter
            frame = lambda e: self.element_frame(e) if (self.element_frame and e is not None) else None  # noqa: E731
            self.highlighter = Highlighter({
                "focus": lambda: frame(self.focus),
                "navigator": lambda: frame(self.navigator) if self.navigator != self.focus else None,
                "browse": lambda: frame(self.buffer.element) if self.browse_mode and self.buffer.element is not None else None,
            })
        except Exception:
            log.exception("highlighter")
            return
        self.conf.setdefault("vision", {})["highlight"] = True
        self.say(_label("Visual Highlight"))

    # Update check and welcome --------------------------------------------------------------------------
    RELEASES = "https://api.github.com/repos/vytska69/nvda-mac/releases/tags/latest"

    @staticmethod
    def newer_version(assets: list[str], current: str) -> Optional[str]:
        """The version in the release's installer names, if newer than this one."""
        import re
        found = [m.group(1) for name in assets if (m := re.search(r"NVDA-for-Mac-(\d+(?:\.\d+)+)-", name))]
        if not found:
            return None
        def key(v):
            return tuple(int(x) for x in v.split("."))
        best = max(found, key=key)
        return best if key(best) > key(current) else None

    def cmd_check_for_update(self, quiet: bool = False):
        """Looks at the newest release; quiet (at start) says something only when there is an update."""
        from . import __version__

        def work():
            import json
            import urllib.request
            with urllib.request.urlopen(self.RELEASES, timeout=20) as response:
                return [a["name"] for a in json.load(response).get("assets", [])]

        def done(assets):
            if isinstance(assets, Exception):
                if not quiet:
                    self.say(_("Error checking for update."))
                return
            newer = self.newer_version(assets, __version__)
            if newer:
                self.say(_("NVDA version {version} is available.").format(version=newer), interrupt=not quiet)
                if not quiet:
                    import subprocess
                    subprocess.run(["open", "https://github.com/vytska69/nvda-mac/releases/tag/latest"], check=False)
            elif not quiet:
                self.say(_("No update available."))
        (self.run_async or (lambda w, t: t(w())))(work, done)

    def check_addon_updates(self) -> None:
        """NVDA's Add-on Store "Automatic updates: Notify": at start, says when installed add-ons have
        updates in the update channel chosen in Settings > Add-on Store."""
        from . import addonstore, i18n

        def work():
            store = addonstore.fetch(i18n.language or "en")
            channel = self.conf.get("addonStore", {}).get("defaultUpdateChannel", "stable")
            if channel != "any":
                store = [a for a in store if a.get("channel", "stable") == channel]
            return addonstore.updates(store)

        def done(found):
            if isinstance(found, list) and found:
                self.say(_("Add-on updates available"), interrupt=False)
        (self.run_async or (lambda w, t: t(w())))(work, done)

    def welcome(self) -> None:
        """NVDA's welcome dialog on the first start: the NVDA key and where everything is."""
        self.show_document([
            _("Welcome to NVDA!"),
            "NVDA for Mac reads the screen as NVDA does on Windows.",
            "The NVDA key is Caps Lock (held), or Control+Option.",
            "NVDA+N opens the NVDA menu with every setting; NVDA+1 is input help; "
            "NVDA+N › Commands Quick Reference lists the keys.",
            "Allow NVDA for Mac in System Settings › Privacy & Security › Accessibility and Input Monitoring.",
            "Escape closes this.",
        ])

    def cmd_restart(self, extra: tuple = ()):
        """Restarts NVDA (the app itself when installed), with extra options such as
        --disable-addons or --debug-logging for that run only."""
        import os
        import sys
        self.say(_("Restart NVDA"))
        if self.curtain is not None:
            self.curtain.close()
        if self.save_config is not None and self.conf["general"].get("saveConfigurationOnExit", True):
            try:
                self.save_config()
            except Exception:
                log.exception("saving the configuration")
        keep = [a for a in sys.argv[1:] if a not in ("--disable-addons", "--debug-logging")]
        program = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, "-m", "nvdamac"]
        os.execv(sys.executable, program + keep + list(extra))

    EXIT_ACTIONS = (
        ("exit", "Exit"), ("restart", "Restart"),
        ("restart_safe_debug", "Restart with add-ons disabled and debug logging enabled"),
        ("restart_debug", "Restart with debug logging enabled"),
    )

    def cmd_quit(self):
        """NVDA+Q: the Exit NVDA dialog (Exit, Restart, Restart with add-ons disabled and debug logging
        enabled, Restart with debug logging enabled), or straight out when "Show exit options when
        exiting NVDA" is off, as NVDA."""
        if not self.conf["general"].get("askToExit", self.conf["general"].get("showExitOptions", True)):
            self.exit_now()
            return
        from .settings import Combo, Panel, SettingsDialog
        chosen = {"value": "exit"}
        combo = Combo("What would you like to &do?", lambda: chosen["value"], lambda v: chosen.__setitem__("value", v),
                      [key for key, _label in self.EXIT_ACTIONS], lambda v: _(dict(self.EXIT_ACTIONS)[v]))

        def ok():
            action = chosen["value"]
            if action == "exit":
                self.exit_now()
            elif action == "restart":
                self.cmd_restart()
            elif action == "restart_safe_debug":
                self.cmd_restart(("--disable-addons", "--debug-logging"))
            elif action == "restart_debug":
                self.cmd_restart(("--debug-logging",))
        self.speech.cancel()
        dialog = SettingsDialog(lambda text: None, self.speech.speak_character, [Panel("Exit NVDA", lambda: [combo])],
                                0, on_ok=ok)
        dialog.say = self.say
        dialog.pos = 0
        self.say(f"{_('Exit NVDA')} {_('dialog')} {combo.spoken()}")
        self.modal = dialog
        self._show_mirror(dialog, "dialog", _("Exit NVDA"))

    def cmd_commands_quick_reference(self):
        """NVDA's Commands Quick Reference: every command and its keys, as a document to read."""
        lines = [_label("Commands &Quick Reference")]
        by_command: dict = {}
        for table in (self.gestures, self.browse_gestures):
            for gesture, command in table.items():
                by_command.setdefault(command, []).append(gesture.replace("nvda+", "NVDA+").replace("+", " + "))
        for command in sorted(by_command):
            lines.append(f"{self._describe(command)}: {', '.join(sorted(by_command[command]))}")
        lines.append("NVDA = Control + Option")
        self.show_document(lines)

    def cmd_about(self):
        from . import __version__
        self.show_document([f"NVDA for Mac {__version__}",
                            "A port of NVDA (NV Access, nvaccess.org) to macOS. GNU General Public License version 2.",
                            "eSpeak NG, NV Speech Player, liblouis, CLDR, BRLTTY."])

    def cmd_view_log(self):
        from .viewer import log_ring
        self.show_document([_("NVDA Log Viewer")] + list(log_ring.lines))

    def cmd_toggle_speech_viewer(self):
        self._viewers().toggle_speech()

    def cmd_toggle_braille_viewer(self):
        self._viewers().toggle_braille()

    menu_open = False                   # a menu is open (Apple menu, an app's menu, a context menu)

    @property
    def browse_mode(self) -> bool:
        return self.buffer is not None and not self.focus_mode and not self.menu_open

    def menu_opened(self, menu: Any) -> None:
        """Keys go to the menu while it is open, even over a page in browse mode."""
        self.menu_open = True

    def menu_closed(self, menu: Any) -> None:
        self.menu_open = False

    def say(self, text: str, interrupt: bool = True) -> None:
        self.speech.speak(text, interrupt)
        if self.braille is not None and text:
            self.braille.show(text)

    def _make_buffer(self, web_area: Any) -> Buffer:
        started = time.monotonic()
        buffer = Buffer(web_area)
        log.info("browse buffer: %d lines in %.2f s", len(buffer.lines), time.monotonic() - started)
        return buffer

    # Events -------------------------------------------------------------------------------------
    def event_plugins(self) -> list:
        """Add-on plugins that get events now: global plugins, then the active app's module (NVDA's order)."""
        return [p for app, p in self.plugins if app is None] + [p for app, p in self.plugins if app == self.app_name]

    def _run_event(self, name: str, element: Any, default: Callable[[], None]) -> None:
        """NVDA's event chain: each add-on's event_<name>(obj, nextHandler), then the object's own."""
        plugins = [p for p in self.event_plugins() if hasattr(p, "event_" + name)]
        overlays = False
        if self.plugins:
            from .addonapi import make_object, gestures_of, NVDAObject
            from .addons import gesture_name
            obj = make_object(element)
            overlays = type(obj) is not NVDAObject
            if name == "gainFocus":
                self.focus_gestures = {gesture_name(g): f for g, f in gestures_of(obj).items()} if overlays else {}
        if not plugins and not overlays:
            default()
            return

        def call(i: int) -> None:
            if i < len(plugins):
                try:
                    getattr(plugins[i], "event_" + name)(obj, lambda: call(i + 1))
                except Exception:
                    log.exception("event_%s in %s", name, plugins[i])
                    call(i + 1)
            else:
                getattr(obj, "event_" + name, lambda: default())()
        call(0)

    PANE_TARGETS = ("AXOutline", "AXTable", "AXList", "AXTextArea", "AXTextField", "AXWebArea", "AXBrowser")

    def _move_pane(self, delta: int) -> None:
        """F6 / Shift+F6, as in Windows apps: the focus goes to the next part of the window (System
        Settings' sidebar and page, Finder's sidebar and files, Mail's mailboxes, list and message).
        macOS apps have no such key, and Tab often stays inside one part."""
        node, split, child = self.focus, None, None
        for _depth in range(25):
            if node is None:
                break
            parent = node.get("AXParent")
            if parent is not None and parent.role == "AXSplitGroup":
                split, child = parent, node
                break
            node = parent
        if split is None:
            from .keyboard import post_key
            post_key("shift+f6" if delta < 0 else "f6")         # the app may have its own F6
            return
        panes = [c for c in split.get("AXChildren") or [] if c.role not in ("AXSplitter",)]
        if child not in panes:
            return
        for step in range(1, len(panes)):
            pane = panes[(panes.index(child) + delta * step) % len(panes)]
            target = self._pane_target(pane)
            if target is not None:
                target.set("AXFocused", True)
                self.focus_changed(target)
                return

    def _pane_target(self, pane: Any) -> Any:
        """Where F6 puts the focus in a part of a window: its list (a sidebar's), else its text, else
        its first control."""
        found: dict = {}
        queue, seen, deadline = [pane], 0, time.monotonic() + 2.0     # asked for by a key: worth waiting
        while queue and seen < 400 and time.monotonic() < deadline:
            node = queue.pop(0)
            seen += 1
            role = node.role
            if role in ("AXOutline", "AXTable", "AXList", "AXWebArea", "AXBrowser"):
                return node
            if role in ("AXTextArea", "AXTextField"):
                found.setdefault("text", node)
            elif role in ("AXButton", "AXCheckBox", "AXPopUpButton", "AXRadioButton", "AXSlider"):
                found.setdefault("control", node)
            queue.extend(node.get("AXChildren") or [])
        return found.get("text") or found.get("control")

    def cmd_next_pane(self):
        self._move_pane(1)

    def cmd_previous_pane(self):
        self._move_pane(-1)

    def selection_moved(self, container: Any, selected: list) -> None:
        """A list's, table's or sidebar's selection moved. Read the selected row when the focus is
        on that list or on one of its rows (the arrow keys move the selection, not the focus)."""
        if not selected:
            return
        row, focus = selected[0], self.focus
        if focus is not None and focus == row:
            return
        inside = focus is None or focus == container
        node = focus
        for _depth in range(4):
            if inside or node is None:
                break
            node = node.get("AXParent")
            inside = node is not None and node == container
        if inside:
            self.focus_changed(row)

    def focus_changed(self, element: Any) -> None:
        if element is None or self.app_name in self.sleeping_apps:
            return
        started = time.monotonic()
        try:
            self._focus_changed(element)
        finally:
            took = time.monotonic() - started
            if took > 0.4:              # what makes NVDA slow, for bug reports
                log.warning("focus took %.1f s in %s (%s)", took, self.app_name, getattr(element, "role", "?"))

    def _focus_changed(self, element: Any) -> None:
        element = focused_descendant(element)
        now = time.monotonic()
        if self.focus is not None and element == self.focus and now - getattr(self, "_focus_time", 0) < 0.6:
            return                  # the same focus reported twice (a notification and the poll)
        self._focus_time = now
        self._run_event("gainFocus", element, lambda: self._default_focus(element))

    def _default_focus(self, element: Any) -> None:
        self.focus = element
        if self.conf.get("reviewCursor", {}).get("followFocus", True) or self.navigator is None:
            self.navigator = element
        self.review = None
        if self.virtual_document:
            self.buffer, self.virtual_document = None, False
        web = web_area_of(element)
        if web is None:
            self.buffer, self.focus_mode = None, False
            self.say(object_speech(element))
            self._remember_selection(element)
            self._label_unlabeled(element)
            if element.role in ("AXWindow", "AXUnknown", "AXApplication"):
                self.check_accessible(element if element.role == "AXWindow" else element.get("AXWindow"))
            return
        if self.buffer is None or not self.buffer.root == web:
            self.buffer = self._make_buffer(web)
            self.focus_mode = False
            if element == web:
                self._page_ready(web)
                return
        if element == web:
            self.say(object_speech(element))
            return
        self.buffer.move_to(element)
        if is_focus_mode_element(element) and self.conf["virtualBuffers"]["autoFocusFocusableElements"]:
            if not self.focus_mode:
                self.focus_mode = True
                if self._mode_sound("focusMode"):
                    self.say(object_speech(element))
                else:
                    self.say(_("Focus mode"))
                    self.speech.speak(object_speech(element), interrupt=False)
            else:
                self.say(object_speech(element))
        else:
            if self.focus_mode and not is_focus_mode_element(element):
                self.focus_mode = False
            self.say(object_speech(element))
        self._remember_selection(element)

    def page_loaded(self, web_area: Any) -> None:
        """A page finished loading (or changed a lot): rebuild browse mode and read it."""
        current = web_area_of(self.focus) if self.focus is not None else None
        if current is None or not current == web_area:
            return          # focus is elsewhere (the address bar): browse mode starts when it enters
        self.buffer = self._make_buffer(web_area)
        self.focus_mode = False
        self._page_ready(web_area)

    def _page_ready(self, web_area: Any) -> None:
        title = name_text(web_area)
        self.say(title or object_speech(web_area))
        if not self.conf["virtualBuffers"].get("enableOnPageLoad", True):
            self.focus_mode = True                    # NVDA's "Enable browse mode on page load" off
            return
        if self.conf["virtualBuffers"]["autoSayAllOnPageLoad"] and self.buffer and self.buffer.lines:
            self.buffer.caret = 0
            self._say_all_buffer(interrupt_first=False)

    def value_changed(self, element: Any) -> None:
        """Value changes of the focused object only (sliders, progress bars); text is caret-driven."""
        if self.app_name in self.sleeping_apps or element is None:
            return
        self._run_event("valueChange", element, lambda: self._default_value_change(element))

    TERMINALS = ("terminal", "iterm2", "alacritty", "kitty", "warp", "wezterm-gui", "hyper", "tabby", "ghostty")

    def _default_value_change(self, element: Any) -> None:
        if element.role in ("AXProgressIndicator", "AXLevelIndicator"):
            window = self.focus.get("AXWindow") if self.focus is not None else None
            if window is None or element.get("AXWindow") == window or \
                    self.conf["presentation"].get("reportBackgroundProgressBars", False):
                self.progress_changed(element)
                return
        if self.focus is not None and element == self.focus and element.role in TEXT_ROLES:
            self._read_new_output(element)
            return
        if self.focus is not None and element == self.focus and element.role not in TEXT_ROLES:
            value = element.get("AXValueDescription") or element.get("AXValue")
            if value is not None:
                self.say(str(value))

    def _read_new_output(self, element: Any) -> None:
        """New text in a terminal (or another read-only text area) is read as it arrives, as NVDA
        reads console output; typing echo covers what the user types."""
        if not self.conf["presentation"].get("reportDynamicContentChanges", True):
            return
        editable = element.get("AXEditable")
        if self.app_name not in self.TERMINALS and editable is not False:
            return
        text = element.get("AXValue")
        if not isinstance(text, str):
            return
        old = getattr(self, "_output_seen", {}).get(element)
        self._output_seen = {element: text}
        if old is None or text == old:
            return
        common = 0
        limit = min(len(old), len(text))
        while common < limit and old[common] == text[common]:
            common += 1
        new = text[common:]
        if time.monotonic() - self._last_key_time < 0.3 and len(new) <= 3:
            return                                   # the echo of a key just typed, already spoken
        new = new.strip()
        if new and len(new) < 5000:
            self.speech.speak(new, interrupt=False)

    screen_capture_allowed: Optional[Callable[[], bool]] = None     # set by macos.run
    request_screen_capture: Optional[Callable[[], None]] = None

    def _can_capture(self) -> bool:
        """Screen Recording is asked for only when the user asks for something that needs it (OCR, the
        magnifier); features that would use it on their own wait until it is allowed."""
        return self.screen_capture_allowed is None or self.screen_capture_allowed()

    def _need_capture(self) -> bool:
        if self._can_capture():
            return True
        if self.request_screen_capture:
            self.request_screen_capture()
        self.say(_("NVDA for Mac needs Screen Recording for this. In the System Settings window that opened, "
                   "turn on NVDA for Mac under Screen Recording."))
        return False

    def _label_unlabeled(self, element: Any) -> None:
        """A control with no name: its picture is recognised and the text read (as VoiceOver's screen
        recognition does for unlabeled buttons)."""
        if not self.conf.get("ocr", {}).get("labelUnlabeledControls", False) or self.ocr_element is None \
                or not self._can_capture():
            return
        if element.role not in ("AXButton", "AXMenuButton", "AXPopUpButton", "AXCheckBox", "AXRadioButton",
                                "AXImage", "AXMenuBarItem", "AXCell") or name_text(element):
            return

        def done(lines):
            if isinstance(lines, list) and self.focus is not None and self.focus == element:
                text = " ".join(l for l in lines if l.strip())
                if text:
                    self.speech.speak(text, interrupt=False)
        work = lambda: self.ocr_element(element)  # noqa: E731
        if self.run_async:
            self.run_async(work, done)

    _last_key_time = 0.0
    ocr_element: Optional[Callable[[Any], list]] = None     # OCR of exactly the element; set by macos.run
    _warned_inaccessible: set = set()

    def check_accessible(self, window: Any, recheck: bool = False) -> None:
        """A window that exposes no controls or text (a game, a custom-drawn app): say so once per app
        and read it with OCR, whose text can then be clicked with Enter."""
        from .system import meaningful_count
        if window is None or self.app_name in self._warned_inaccessible:
            return
        if not self.conf.get("ocr", {}).get("autoRecognizeInaccessible", False):
            return                        # off by default: no talk of OCR unless it is wanted
        if meaningful_count(window) > 0:
            return
        if not recheck and self.call_later is not None:
            # A window still filling in (System Settings loading a page) is empty for a moment: look
            # again before saying anything.
            app = self.app_name
            self.call_later(2.5, lambda: self.app_name == app and self.check_accessible(window, recheck=True))
            return
        self._warned_inaccessible = self._warned_inaccessible | {self.app_name}
        self.speech.speak(_("This app shows nothing to screen readers. NVDA+R reads the screen."), interrupt=False)
        if self.ocr_recognize is not None \
                and self._can_capture():
            self.navigator = window
            self.cmd_ocr()

    def selection_changed(self, element: Any) -> None:
        """The caret or selection moved in a text field: read it as NVDA would for the key."""
        if self.app_name in self.sleeping_apps:
            return
        if self.focus is None or not element == self.focus or self.browse_mode:
            return
        new = element.get_range("AXSelectedTextRange")
        text = element.get("AXValue")
        if new is None or not isinstance(text, str):
            return
        old, old_text = self.selections.get(element, (None, None))
        self.selections[element] = (new, text)
        speech = caret_speech(text, old, new, self.last_key, old_text,
                              line_of=lambda i: element.line_text(i) or "", char_name=symbols.character)
        if speech and self.last_key in LINE_KEYS and new[1] == 0:
            start = text.rfind("\n", 0, new[0]) + 1
            end = text.find("\n", new[0])
            indent = self.indentation_speech(text[start:end if end >= 0 else len(text)])
            if indent:
                speech = f"{indent} {speech}"
        if speech:
            self.speech.speak(speech, raw=True)
        if self.braille is not None and self.conf["braille"].get("tetherTo", "auto") != "review":
            # The caret's line on the display, the caret shown with dots 7 and 8.
            start = text.rfind("\n", 0, new[0]) + 1
            end = text.find("\n", new[0])
            line = text[start:end if end >= 0 else len(text)]
            self.braille.show(line, cursor=new[0] - start if self.conf["braille"].get("showCursor", True) else None)
        self._report_format_changes(element)

    _last_format: Optional[dict] = None

    def _report_format_changes(self, element: Any) -> None:
        """Formatting that changed under the caret, for what the document formatting settings report
        (spelling errors by default), as NVDA does while arrowing."""
        from .presentation import formatting_speech
        settings = self.conf.get("documentFormatting", {})
        if not any(settings.get(k) for k in ("reportFontName", "reportFontSize", "reportFontAttributes",
                                             "reportColor", "reportSpellingErrors")):
            return
        info = element.formatting() if hasattr(element, "formatting") else None
        if not info:
            return
        text = formatting_speech(info, self._last_format, settings)
        self._last_format = info
        if text:
            self.speech.speak(text, interrupt=False)

    def _remember_selection(self, element: Any) -> None:
        if element.role in TEXT_ROLES and hasattr(element, "get_range"):
            rng, text = element.get_range("AXSelectedTextRange"), element.get("AXValue")
            if rng is not None and isinstance(text, str):
                self.selections = {element: (rng, text)}

    def app_activated(self, app: Any, name: str, module: str = "") -> None:
        self.app_name = (module or name).lower()
        if self.app_name in self.sleeping_apps:
            return
        if not self._triggers_off:
            self._activate_profile(self.base_conf.get("profileTriggers", {}).get(self.app_name))
        self.say(name)
        for app_name, plugin in self.plugins:
            if app_name == self.app_name and hasattr(plugin, "event_appModule_gainFocus"):
                try:
                    plugin.event_appModule_gainFocus()
                except Exception:
                    log.exception("event_appModule_gainFocus in %s", plugin)

    # Keys -----------------------------------------------------------------------------------------
    def handle_key(self, gesture: str, char: str = "") -> bool:
        """A key press; True when the screen reader used it (the app does not get it)."""
        self.last_key = gesture
        self._last_key_time = time.monotonic()
        remote = self.remote
        if remote is not None and remote.sending_keys and gesture and gesture != "nvda+f11":
            return remote.send_gesture(gesture) or True       # every key goes to the other computer
        if self.pass_next and gesture not in ("", "control"):
            self.pass_next = False
            return False
        if gesture == "control":
            self.speech.cancel()
            return False
        command = self.gestures.get(gesture)
        if self.app_name in self.sleeping_apps and command != "toggle_sleep_mode":
            return False
        if self.input_help and command != "toggle_input_help":
            self.say(f"{gesture.replace('+', ' ')} {self._describe(command)}" if command else gesture.replace("+", " "))
            return bool(command) or "nvda" in gesture
        if self.conf["keyboard"]["speakCommandKeys"] and not char and "+" in gesture:
            self.say(gesture.replace("+", " "))
        if self.modal is not None:
            modal = self.modal
            used = modal.handle(gesture, char)
            mirror = getattr(modal, "mirror", None)
            if mirror is not None:
                if modal.closed:
                    mirror.close()
                else:
                    mirror.sync(modal)
            if modal.closed and self.modal is modal:
                self.modal = None
                if isinstance(modal, (SettingsDialog,)) and self.focus is not None and not getattr(modal, "_quiet", False):
                    self.speech.speak(object_speech(self.focus), interrupt=False)   # back where it was
            return used
        overlay = self.focus_gestures.get(gesture)
        addon = (overlay and (lambda: overlay(None))) or self.app_gestures.get(self.app_name, {}).get(gesture) \
            or self.addon_gestures.get(gesture)
        if addon is not None:
            if hasattr(self, "note_script"):
                self.note_script(gesture)
            try:
                addon()
            except Exception:
                log.exception("add-on gesture %s failed", gesture)
            return True
        command = self.gestures.get(gesture)
        if command:
            log.info("gesture %s -> %s", gesture, command)
            getattr(self, "cmd_" + command)()
            return True
        if self.virtual_document and gesture == "escape":
            self.buffer, self.virtual_document = None, False
            if self.focus is not None:
                self.say(object_speech(self.focus))
            return True
        if self.buffer is not None:
            if self.browse_mode:
                if self._browse_key(gesture):
                    return True
            elif gesture == "escape":
                self.focus_mode = False
                if not self._mode_sound("browseMode"):
                    self.say(_("Browse mode"))
                return True

        self._echo(gesture, char)
        if self.poll_focus is not None and self.call_later is not None:
            self.call_later(0.12, lambda: self.poll_focus(True))        # the key may move the focus where nothing reports it
        return False

    def handle_gesture(self, gesture: str) -> bool:
        return self.handle_key(gesture)

    def _browse_key(self, gesture: str) -> bool:
        command = self.browse_gestures.get(gesture)
        if command:
            self.speech.cancel()
            if not command.startswith("select") and command != "copy":
                self.buffer.anchor = None
            getattr(self, "browse_" + command)()
            return True
        parts = gesture.split("+")
        key, modifiers = parts[-1], parts[:-1]
        self.buffer.anchor = None
        if key in QUICK_NAV and modifiers in ([], ["shift"]) and self.single_letter_nav:
            self.speech.cancel()
            self._speak_line_text(self.buffer.quick_nav(key, forward=not modifiers))
            return True
        if key == "tab" or "command" in modifiers or "control" in modifiers:
            return False                      # Tab moves focus; shortcuts reach the app
        # NVDA's "Trap all non-command gestures": other characters do not type into the page.
        return len(key) == 1 and self.conf["virtualBuffers"].get("trapNonCommandGestures", True)

    def _echo(self, gesture: str, char: str) -> None:
        if not char or not char.isprintable():
            if gesture in ("enter", "tab"):
                if gesture == "enter" and self.conf["keyboard"].get("speechInterruptForEnter", True):
                    self.speech.cancel()
                self._typed_word_done()
            return
        if any(m in gesture.split("+")[:-1] for m in ("command", "control", "nvda")):
            return
        if char.isalnum():
            self.word += char
        if char.isalpha() and char.islower() and self.conf["keyboard"].get("beepForLowercaseWithCapslock", True) \
                and self.caps_lock_on is not None and self.caps_lock_on():
            from .addonapi import beep
            beep(3000, 40)                     # NVDA: typing lowercase while caps lock is on
        if self.conf["keyboard"]["speakTypedCharacters"]:
            self.speech.speak_character(char, interrupt=self.conf["keyboard"].get("speechInterruptForCharacters", True))
        if not char.isalnum():
            self._typed_word_done(interrupt=not self.conf["keyboard"]["speakTypedCharacters"])

    def _typed_word_done(self, interrupt: bool = True) -> None:
        if self.word and self.conf["keyboard"]["speakTypedWords"]:
            self.speech.speak(self.word, interrupt=interrupt)
        self.word = ""

    # Browse mode commands ---------------------------------------------------------------------
    def _auto_focus_mode(self) -> bool:
        """NVDA's "Automatic focus mode for caret movement": arrowing onto an edit field enters it."""
        if not self.conf["virtualBuffers"].get("autoPassThroughOnCaretMove", False) or self.buffer is None:
            return False
        element = self.buffer.element
        if element is not None and is_focus_mode_element(element):
            if hasattr(element, "focus"):
                element.focus()
            self.focus_mode = True
            if not self._mode_sound("focusMode"):
                self.say(_("Focus mode"), interrupt=False)
            return True
        return False

    _indent_cache: Optional[str] = None

    def indentation_speech(self, line: str) -> str:
        """NVDA's "Line indentation reporting" for a line just moved to: the indentation when it
        changed (spoken, as a tone, or both), nothing when it is the same as the last line's."""
        from .textreview import indentation_of, indentation_report
        fmt = self.conf.get("documentFormatting", {})
        mode = fmt.get("reportLineIndentation", "off")
        if mode == "off":
            return ""
        if fmt.get("ignoreBlankLinesForRLI", False) and not line.strip():
            return ""
        indentation = indentation_of(line)
        if indentation == self._indent_cache:
            return ""
        self._indent_cache = indentation
        text, frequency = indentation_report(indentation, mode, symbols.character)
        if frequency and self.speech_mode == "talk":
            from .addonapi import beep
            beep(frequency, int(fmt.get("indentToneDuration", 40)))
        return text

    def multi_press_timeout(self) -> float:
        """NVDA's "Multiple key press timeout": how quickly a key pressed again counts as twice."""
        return self.conf["keyboard"].get("multiPressTimeout", 500) / 1000

    _last_language: Optional[str] = None

    def _speak_line_text(self, text: str) -> None:
        self.review = None
        indent = self.indentation_speech(text) if text is not None else ""
        if indent:
            text = f"{indent} {text.lstrip(' ' + chr(9) + chr(160))}".strip()
        if text:
            language = self.line_language()
            if self.conf["speech"].get("reportLanguage", False) and language and language != self._last_language:
                # NVDA's "Report language changes while reading": the language's name before the text.
                from .settings import _language_name
                self.speech.speak(_language_name(language), True)
                self._last_language = language
                self.speech.speak(text, False, language=language)
                return
            self._last_language = language or self._last_language
            if language:
                self.speech.speak(text, True, language=language)
                if self.braille is not None:
                    self.braille.show(text)
            else:
                self.say(text)
            self._sync_focus_navigator()
            self._auto_focus_mode()

    def _sync_focus_navigator(self) -> None:
        line = self.buffer.current if self.buffer else None
        if line is not None:
            self.navigator = line.element

    def browse_next_line(self): self._speak_line_text(self.buffer.next_line())
    def browse_previous_line(self): self._speak_line_text(self.buffer.previous_line())
    def browse_top(self): self._speak_line_text(self.buffer.top())
    def browse_bottom(self): self._speak_line_text(self.buffer.bottom())

    def browse_page_down(self):
        for _i in range(self.conf["virtualBuffers"].get("linesPerPage", 25)):
            text = self.buffer.next_line()
        self._speak_line_text(text)

    def browse_page_up(self):
        for _i in range(self.conf["virtualBuffers"].get("linesPerPage", 25)):
            text = self.buffer.previous_line()
        self._speak_line_text(text)

    def _speak_char_move(self, result: Optional[str], edge: str) -> None:
        if result is None:
            self.say(_(edge))
            return
        *containers, char = result.split("\x00")
        for c in containers:
            self.say(c, interrupt=False)
        self.speech.speak_character(char if char != "\n" else "", interrupt=not containers)
        self._delayed_description(char)
        if char in ("", "\n"):
            self.say(_("blank"), interrupt=not containers)
        self._sync_focus_navigator()

    def browse_next_char(self): self._speak_char_move(self.buffer.next_char(), "Bottom")
    def browse_previous_char(self): self._speak_char_move(self.buffer.previous_char(), "Top")

    def browse_next_word(self):
        word = self.buffer.next_word()
        self.say(word if word is not None else _("Bottom"))

    def browse_previous_word(self):
        word = self.buffer.previous_word()
        self.say(word if word is not None else _("Top"))

    def browse_line_start(self):
        self.buffer.caret = self.buffer.starts[self.buffer.index] if self.buffer.lines else 0
        self.speech.speak_character(self.buffer.char() or " ")

    def browse_line_end(self):
        if self.buffer.lines:
            i = self.buffer.index
            self.buffer.caret = self.buffer.starts[i] + max(len(self.buffer.lines[i].text) - 1, 0)
        self.speech.speak_character(self.buffer.char() or " ")

    def browse_activate(self):
        line = self.buffer.current
        if line is None:
            return
        if self.virtual_document:
            self._click_document_text()
            return
        seg = self.buffer.segment
        if seg is not None and "math" in seg.kinds:
            from .mathspeech import parts
            self.show_document(parts(seg.element))       # the formula part by part; Escape returns
            return
        element = line.element
        if is_focus_mode_element(element):
            if hasattr(element, "focus"):
                element.focus()
            self.focus_mode = True
            if not self._mode_sound("focusMode"):
                self.say(_("Focus mode"))
            return
        if not element.perform("AXPress") and hasattr(element, "focus"):
            element.focus()

    single_letter_nav = True

    def cmd_toggle_single_letter_nav(self):
        self.single_letter_nav = not self.single_letter_nav
        self.say(_("Single letter navigation on") if self.single_letter_nav else _("Single letter navigation off"))

    def browse_past_container(self):
        result = self.buffer.container_move(True)
        self._speak_line_text(result) if result else self.say(_("No next"))

    def browse_container_start(self):
        result = self.buffer.container_move(False)
        self._speak_line_text(result) if result else self.say(_("No previous"))

    def _select(self, move):
        changed = self.buffer.select(move)
        if changed.strip():
            self.speech.speak(_("selected %s") % changed.replace("\n", " "), raw=False)
        elif changed:
            self.speech.speak_character(changed[0])

    def browse_select_next_char(self): self._select(self.buffer.next_char)
    def browse_select_previous_char(self): self._select(self.buffer.previous_char)
    def browse_select_next_line(self): self._select(self.buffer.next_line)
    def browse_select_previous_line(self): self._select(self.buffer.previous_line)
    def browse_select_next_word(self): self._select(self.buffer.next_word)
    def browse_select_previous_word(self): self._select(self.buffer.previous_word)

    def browse_select_line_end(self):
        b = self.buffer
        self._select(lambda: setattr(b, "caret", b.starts[b.index] + len(b.current.text)))

    def browse_select_line_start(self):
        b = self.buffer
        self._select(lambda: setattr(b, "caret", b.starts[b.index]))

    def browse_select_all(self):
        text = self.buffer.select_all()
        self.say(_("selected %s") % (text[:200] + ("…" if len(text) > 200 else "")))

    def browse_copy(self):
        text = self.buffer.selected_text()
        if not text:
            self.say(_("No selection"))
            return
        if self.set_clipboard:
            self.set_clipboard(text)
        self.say(_("Copied to clipboard"))

    def browse_stop(self):
        self.speech.cancel()

    def _say_all_buffer(self, interrupt_first: bool = True) -> None:
        lines = self.buffer.lines_from_caret()
        if interrupt_first:
            self.speech.cancel()
        self.speech.speak_lines(lines, on_line=self.buffer.go_to_index)

    # Global commands ----------------------------------------------------------------------------
    def cmd_report_focus(self):
        focus = self.system.focused() if self.system is not None else self.focus
        if focus is not None:
            self.focus = focus
        self.say(object_speech(self.focus) if self.focus is not None else _("No focus"))

    def cmd_report_title(self):
        window = None
        if self.focus is not None:
            window = self.focus.get("AXWindow") or self.focus.get("AXTopLevelUIElement")
        self.say(name_text(window) if window is not None else _("No focus"))

    speech_mode = "talk"
    last_spoken = ""
    SPEECH_MODES = ("talk", "beeps", "off")

    def cmd_toggle_speech(self):
        """NVDA+S: speech mode talk, beeps, off, as NVDA."""
        new = self.SPEECH_MODES[(self.SPEECH_MODES.index(self.speech_mode) + 1) % len(self.SPEECH_MODES)]
        message = _("Speech mode {mode}").format(mode=pgettext("speechModes", new))
        if new == "talk":
            self.speech_mode = new
            self.say(message)
        else:
            self.speech_mode = "talk"
            self.say(message)
            self.speech_mode = new

    def exit_now(self):
        if self.conf["general"].get("playStartAndExitSounds", True):
            self.sound("exit")
        self.say(_("Exit NVDA"))
        if self.on_quit:
            self.on_quit()

    def cmd_report_time(self):
        """NVDA+F12: the time; twice quickly, the date."""
        now = time.monotonic()
        twice = now - self._last_time_report < self.multi_press_timeout()
        self._last_time_report = 0.0 if twice else now
        self.say(time.strftime("%A, %Y-%m-%d") if twice else time.strftime("%H:%M"))

    def cmd_say_all(self):
        if self.browse_mode:
            self._say_all_buffer()
        elif self.focus is not None:
            value = self.focus.get("AXValue")
            self.say(value if isinstance(value, str) and value else object_speech(self.focus))

    def cmd_report_current_line(self):
        if self.browse_mode:
            self.say(self.buffer.line())
        elif self.focus is not None and self.focus.role in TEXT_ROLES:
            rng = self.focus.get_range("AXSelectedTextRange")
            value = self.focus.get("AXValue") or ""
            line = (self.focus.line_text(rng[0]) if rng else None) or (value.split("\n")[0] if value else "")
            self.say(line or _("blank"))
        elif self.focus is not None:
            self.say(object_speech(self.focus))

    def cmd_toggle_browse_mode(self):
        if self.buffer is None:
            return
        self.focus_mode = not self.focus_mode
        if not self._mode_sound("focusMode" if self.focus_mode else "browseMode"):
            self.say(_("Focus mode") if self.focus_mode else _("Browse mode"))

    def cmd_refresh_buffer(self):
        if self.buffer is not None and not self.virtual_document:
            self._rebuild_buffer()
            self.say(_("Refreshed"))

    def _rebuild_buffer(self) -> None:
        position = self.buffer.position()
        self.buffer = self._make_buffer(self.buffer.root)
        self.buffer.restore(position)

    call_later: Optional[Callable[[float, Callable[[], None]], None]] = None    # set by macos.run
    _update_pending = False

    def content_changed(self, element: Any) -> None:
        """Part of the page changed (AXLayoutChanged and similar): browse mode is updated a moment
        later, once the burst of changes is over, keeping the caret on the same content."""
        if self.buffer is None or self.virtual_document or element is None:
            return
        web = web_area_of(element) if element.role != "AXWebArea" else element
        if web is None or not web == self.buffer.root or self._update_pending:
            return

        def update():
            self._update_pending = False
            if self.buffer is not None and not self.virtual_document and self.buffer.root == web:
                self._rebuild_buffer()
        if self.call_later is None:
            update()
        else:
            self._update_pending = True
            self.call_later(0.4, update)

    def cmd_cycle_symbol_level(self):
        level = self.speech.symbol_level
        level = SYMBOL_LEVELS[(SYMBOL_LEVELS.index(level) + 1) % len(SYMBOL_LEVELS)] if level in SYMBOL_LEVELS else "some"
        self.speech.symbol_level = self.conf["speech"]["symbolLevel"] = level
        self.say(_("Symbol level %s") % pgettext("symbolLevel", level))

    def cmd_toggle_typed_characters(self):
        on = not self.conf["keyboard"]["speakTypedCharacters"]
        self.conf["keyboard"]["speakTypedCharacters"] = on
        self.say(_("Speak typed characters {mode}").format(mode=_("on") if on else _("off")))

    def cmd_report_navigator(self):
        self._speak_navigator()

    def cmd_navigator_parent(self):
        self._move(self.navigator.get("AXParent") if self.navigator is not None else None, "No next")

    def cmd_navigator_first_child(self):
        children = (self.navigator.get("AXChildren") or []) if self.navigator is not None else []
        self._move(children[0] if children else None, "No objects inside")

    def cmd_navigator_next(self):
        self._move(self._sibling(+1), "No next")

    def cmd_navigator_previous(self):
        self._move(self._sibling(-1), "No previous")

    def cmd_navigator_to_focus(self):
        self.navigator = self.focus
        self._speak_navigator()

    def cmd_activate_navigator(self):
        if self.navigator is not None:
            self.navigator.perform("AXPress")

    # Modal screens, tables, characters -----------------------------------------------------------
    def _announce_browse(self, text: str) -> None:
        self._speak_line_text(text)

    def cmd_elements_list(self):
        if self.browse_mode:
            self.speech.cancel()
            self.modal = ElementsList(self.say, self.buffer, self._activate_element, self._announce_browse)

    def _activate_element(self, element: Any) -> None:
        if not element.perform("AXPress") and hasattr(element, "focus"):
            element.focus()

    def cmd_find(self):
        if self.buffer is not None:
            self.speech.cancel()
            self.focus_mode = False

            def announce(text):
                if self.modal is not None and isinstance(self.modal, Find):
                    self.last_find = self.modal.text
                self._announce_browse(text)
            self.modal = Find(self.say, self.buffer, announce, self.speech.speak_character, self.last_find)

    def _find_again(self, forward: bool):
        if self.buffer is None or not self.last_find:
            return self.cmd_find()
        result = self.buffer.find(self.last_find, forward)
        self._announce_browse(result if result is not None else _('text "%s" not found') % self.last_find)

    def cmd_find_next(self): self._find_again(True)
    def cmd_find_previous(self): self._find_again(False)

    def _table(self, d_row: int, d_col: int):
        if self.buffer is None:
            return
        self._announce_browse(self.buffer.table_move(d_row, d_col))

    def browse_table_next_row(self): self._table(1, 0)
    def browse_table_previous_row(self): self._table(-1, 0)
    def browse_table_next_column(self): self._table(0, 1)
    def browse_table_previous_column(self): self._table(0, -1)

    def cmd_table_next_column(self): self._table(0, 1)
    def cmd_table_previous_column(self): self._table(0, -1)
    def cmd_table_next_row(self): self._table(1, 0)
    def cmd_table_previous_row(self): self._table(-1, 0)

    def cmd_report_current_character(self):
        """The character at the caret; pressed twice quickly, its description ("alfa")."""
        char = ""
        if self.review is not None:
            char = self.review.char()
        elif self.browse_mode:
            char = self.buffer.char()
        elif self.focus is not None and self.focus.role in TEXT_ROLES:
            rng = self.focus.get_range("AXSelectedTextRange")
            value = self.focus.get("AXValue") or ""
            if rng and rng[0] < len(value):
                char = value[rng[0]]
        if not char or char == "\n":
            self.say(_("blank"))
            return
        now = time.monotonic()
        last_time, last_char = self._last_char_report
        self._last_char_report = (now, char)
        if last_char == char and now - last_time < self.multi_press_timeout():
            desc = symbols.description(char)
            if desc:
                self.say(_("cap %s") % desc if char.isupper() else desc)
                return
        self.speech.speak_character(char)

    def cmd_toggle_typed_words(self):
        on = not self.conf["keyboard"]["speakTypedWords"]
        self.conf["keyboard"]["speakTypedWords"] = on
        self.say(_("Speak typed words {mode}").format(mode=_("on") if on else _("off")))

    def cmd_toggle_mouse_tracking(self):
        on = not self.conf["mouse"]["enableMouseTracking"]
        self.conf["mouse"]["enableMouseTracking"] = on
        self.say(_("Mouse tracking on") if on else _("Mouse tracking off"))

    def cmd_menu(self):
        """NVDA+N: the NVDA menu, as on Windows: Preferences, Tools, Help, Configuration profiles,
        Revert / Save configuration, Exit."""
        from .settings import Item, NVDAMenu, Sub
        self.speech.cancel()

        def url(address):
            import subprocess
            return lambda: subprocess.run(["open", address], check=False)
        remote_items = ([Item(_("Disconnect"), self.cmd_remote_disconnect),
                         Item(pgettext("remote", "&Send clipboard"), self.cmd_remote_send_clipboard),
                         Item(_("Copy &link"), self.cmd_remote_copy_link),
                         Item(_("Mute remote"), self.cmd_remote_toggle_mute)]
                        if self.remote is not None else [Item(_("Connect..."), self._open_remote)])
        tree = [
            Sub("&Preferences", [
                Item("&Settings...", lambda: self.open_settings(0)),
                Sub("Speech &dictionaries", [
                    Item("&Default dictionary...", lambda: self._open_dictionary("default", "&Default dictionary...")),
                    Item("&Voice dictionary...", lambda: self._open_dictionary(self._voice_dict(), "&Voice dictionary...")),
                    Item("&Temporary dictionary...", lambda: self._open_dictionary("temporary", "&Temporary dictionary...")),
                ]),
                Item("&Punctuation/symbol pronunciation...", self._open_symbols),
                Item("I&nput gestures...", self._open_input_gestures),
            ]),
            Sub("&Tools", [
                Item("View &log", self.cmd_view_log),
                Item("&Speech viewer", self.cmd_toggle_speech_viewer),
                Item("&Braille viewer", self.cmd_toggle_braille_viewer),
                Item("&Add-on store...", self._open_store),
                Item("&Python console", self.cmd_python_console),
                Item("Reload plugins", self.cmd_reload_plugins),
                Sub(pgettext("remote", "R&emote Access"), remote_items),
            ]),
            Sub("&Help", [
                Item("&User Guide", url("https://github.com/vytska69/nvda-mac#readme")),
                Item("Commands &Quick Reference", self.cmd_commands_quick_reference),
                Item("What's &new", url("https://github.com/vytska69/nvda-mac/commits/main")),
                Item("NV Access &web site", url("https://www.nvaccess.org")),
                Item("L&icense", url("https://github.com/vytska69/nvda-mac/blob/main/LICENSE")),
                Item("We&lcome dialog...", self.welcome),
                Item("&Check for update...", self.cmd_check_for_update),
                Item("&About...", self.cmd_about),
            ]),
            Item("&Configuration profiles...", self._open_profiles),
            Item("&Revert to saved configuration", self.cmd_revert_configuration),
            Item("Reset configuration to factory defaults", self.cmd_reset_configuration),
            Item("&Save configuration", self.cmd_save_configuration),
            Item("E&xit", self.cmd_exit_menu_item),
        ]
        self.modal = NVDAMenu(self.say, tree)
        self._show_mirror(self.modal, "menu")

    def open_settings(self, category: int = 0):
        """NVDA's Settings dialog at a category (NVDA+Control+G, V, ...): a real window as on Windows."""
        from .settings import SettingsDialog, panels
        self.speech.cancel()
        dialog = SettingsDialog(self.say, self.speech.speak_character, panels(self), category)
        self.modal = dialog
        self._show_mirror(dialog, "settings")

    def _show_mirror(self, modal, kind: str, title: str = "") -> None:
        """NVDA's dialogs and menu on screen as real windows. NVDA's own keys drive them (macOS does
        not always give a background app's window the keyboard), and the window follows."""
        if not self.native_gui:
            return
        try:
            from . import nativegui
            if kind == "menu":
                modal.mirror = nativegui.MenuMirror(modal)
                return
            if kind == "settings":
                title_format = (_("NVDA Settings").replace("{", "{{").replace("}", "}}") + ": {category} (" +
                                _("normal configuration").replace("{", "{{").replace("}", "}}") + ")")

                def mouse_ok():
                    if self.modal is modal:
                        self.modal = None
                modal.mirror = nativegui.Mirror(modal, _("NVDA Settings"), title_format, on_ok=mouse_ok,
                                                on_cancel=mouse_ok)
            else:
                def mouse_ok():
                    if self.modal is modal:
                        self.handle_key("enter")
                modal.mirror = nativegui.Mirror(modal, title, buttons=("OK", "Cancel"), on_ok=mouse_ok,
                                                on_cancel=lambda: self.modal is modal and self.handle_key("escape"))
        except Exception:
            log.exception("NVDA window")

    def open_synthesizer_dialog(self):
        """NVDA+Control+S: Select Synthesizer (a combo box, OK, Cancel); the choice applies on OK."""
        from . import synth as synths
        from .settings import Combo, Panel, SettingsDialog
        self.speech.cancel()
        chosen = {"value": self.conf["speech"]["synth"]}
        combo = Combo("&Synthesizer:", lambda: chosen["value"], lambda v: chosen.__setitem__("value", v),
                      list(synths.SYNTHS), lambda v: synths.NAMES[v])

        def ok():
            if chosen["value"] != self.conf["speech"]["synth"]:
                self.set_speech_setting("synth", chosen["value"])
        dialog = SettingsDialog(lambda text: None, self.speech.speak_character,
                                [Panel("Select Synthesizer", lambda: [combo])], 0, on_ok=ok)
        dialog.say = self.say
        dialog.pos = 0
        self.say(f"{_('Select Synthesizer')} {_('dialog')} {combo.spoken()}")
        self.modal = dialog
        self._show_mirror(dialog, "dialog", _("Select Synthesizer"))

    def set_speech_setting(self, key: str, value) -> None:
        """A voice setting from the Settings dialog or the synth ring, applied to the synthesiser."""
        conf = self.conf["speech"]
        if key == "synth":
            items = [i for i in self.menu_items() if isinstance(i, Setting) and i.label.startswith(_label("&Synthesizer:"))]
            if items:
                items[0].apply(value)
            return
        if key == "voice":
            previous = (self.speech, conf["synth"], conf.get("voice"))
            conf["voice"] = value
            self.speech.set_voice(value)
            self._sync_dictionaries()
            self._check_speech_after_change(previous)
            return
        if key == "rate":
            conf["rate"] = round(value / 100, 2)
            self.speech.set_rate(conf["rate"])
            return
        conf[key] = value
        setter = {"rateBoost": "set_rate_boost"}.get(key, f"set_{key}")
        getattr(self.speech, setter, lambda v: None)(value)

    def _voice_dict(self) -> str:
        from . import speechdict
        return speechdict.voice_dictionary_name(self.conf["speech"]["synth"], self.conf["speech"].get("voice"))

    def _sync_dictionaries(self) -> None:
        from . import speechdict
        speechdict.ACTIVE = ["temporary", self._voice_dict(), "default"]

    def cmd_reset_configuration(self):
        from . import config
        import copy
        self.base_conf.clear()
        self.base_conf.update(copy.deepcopy(config.DEFAULTS))
        self.conf = self.base_conf
        self.speech.symbol_level = self.conf["speech"]["symbolLevel"]
        self._sync_formatting()
        self.say(_("Configuration restored to factory defaults"))

    def cmd_exit_menu_item(self):
        """NVDA menu > Exit: the Exit NVDA dialog, as NVDA+Q."""
        self.cmd_quit()

    def _check_speech_after_change(self, previous) -> None:
        """A synthesiser or voice that turns out silent must not leave NVDA mute: if nothing is heard
        within a few seconds of the change, NVDA goes back to what spoke before and says so."""
        if self.call_later is None:
            return
        import time
        changed_at = time.monotonic()
        speech = self.speech

        def check():
            if self.speech is speech and speech.last_audio < changed_at:
                from . import synth as synths
                old_speech, old_synth, old_voice = previous
                failed_synth, failed_voice = self.conf["speech"]["synth"], self.conf["speech"]["voice"]
                log.warning("no sound from %s / %s; going back", failed_synth, failed_voice)
                if old_speech is not speech:
                    speech.cancel()
                    self.speech = old_speech
                    self._hook_speech()
                old_speech.set_voice(old_voice)
                self.conf["speech"]["synth"], self.conf["speech"]["voice"] = old_synth, old_voice
                if old_speech is not speech:
                    self.say(_("Could not load the %s synthesizer.") % synths.NAMES.get(failed_synth, failed_synth))
                else:
                    self.say(_("This voice did not speak; back to the previous voice."))
        self.call_later(4.0, check)

    def menu_items(self) -> list:
        """The NVDA menu: settings (also shown in the settings window) and actions."""
        from . import i18n
        conf = self.conf
        voices = [None]
        try:
            voices += [v[0] for v in type(self.speech).voices()]
        except Exception:
            pass

        def set_language(lang):
            conf["general"]["language"] = lang
            i18n.set_language(lang)

        def set_synth(name):
            from . import synth
            from .i18n import resolve
            if getattr(self, "probe_synths", True):
                problem = synth.probe(name, resolve(conf["general"]["language"]))
                if problem:
                    self.say(_("Could not load the %s synthesizer.") % synth.NAMES[name])
                    return
            try:
                speech = synth.make(name, None, conf["speech"]["rate"], conf["speech"]["symbolLevel"],
                                    resolve(conf["general"]["language"]))
            except Exception as e:
                log.warning("synthesizer %s: %s", name, e)
                self.say(_("Could not load the %s synthesizer.") % synth.NAMES[name])
                return
            previous = (self.speech, conf["speech"]["synth"], conf["speech"]["voice"])
            self.speech.cancel()
            speech.enabled = self.speech.enabled
            self.speech = speech
            self._hook_speech()
            self._sync_formatting()
            conf["speech"]["synth"], conf["speech"]["voice"] = name, None
            self._check_speech_after_change(previous)

        def set_voice(voice):
            previous = (self.speech, conf["speech"]["synth"], conf["speech"]["voice"])
            conf["speech"]["voice"] = voice
            self.speech.set_voice(voice)
            self._check_speech_after_change(previous)

        def set_rate(rate):
            conf["speech"]["rate"] = rate
            self.speech.set_rate(rate)

        def set_table(table):
            from . import louis
            conf["braille"]["translationTable"] = table
            if self.braille is not None:
                self.braille.table = louis.resolve(table, i18n.resolve(conf["general"]["language"]))

        def set_input_table(table):
            conf["braille"]["inputTable"] = table

        def set_level(level):
            conf["speech"]["symbolLevel"] = self.speech.symbol_level = level

        def set_split(side):
            conf["speech"]["soundSplit"] = side
            if hasattr(self.speech, "set_balance"):
                self.speech.set_balance(side)

        def flag(section, key):
            def apply(value):
                conf[section][key] = value
            return apply

        on_off = lambda v: _("on") if v else _("off")  # noqa: E731
        from . import louis, synth
        items = [
            Setting(_label("&Synthesizer:"), list(synth.SYNTHS), conf["speech"]["synth"], set_synth,
                    lambda v: synth.NAMES[v]),
            Setting(_label("&Language"), ["auto"] + i18n.available_languages(), conf["general"]["language"], set_language,
                    lambda v: _("User default") if v == "auto" else v),
            Setting(_label("&Voice"), voices, conf["speech"]["voice"], set_voice,
                    lambda v: _("User default") if v is None else v.split(".")[-1]),
            Setting(_label("&Rate"), [None] + [round(r / 20, 2) for r in range(1, 21)], conf["speech"]["rate"], set_rate,
                    lambda v: _("User default") if v is None else f"{int(v * 100)}"),
            Setting(_label("Punctuation/symbol &level:"), list(SYMBOL_LEVELS), conf["speech"]["symbolLevel"], set_level,
                    lambda v: pgettext("symbolLevel", v)),
            Setting(_label("Speak typed &characters:"), [True, False], conf["keyboard"]["speakTypedCharacters"],
                    flag("keyboard", "speakTypedCharacters"), on_off),
            Setting(_label("Speak typed &words:"), [True, False], conf["keyboard"]["speakTypedWords"],
                    flag("keyboard", "speakTypedWords"), on_off),
            Setting(_label("Enable mouse &tracking"), [True, False], conf["mouse"]["enableMouseTracking"],
                    flag("mouse", "enableMouseTracking"), on_off),
            Setting(_label("Automatic &Say All on page load"), [True, False],
                    conf["virtualBuffers"]["autoSayAllOnPageLoad"], flag("virtualBuffers", "autoSayAllOnPageLoad"), on_off),
            Setting(_label("&Output table:"), ["auto"] + [t["file"] for t in louis.tables()],
                    conf["braille"]["translationTable"], set_table,
                    lambda v: _("Automatic ({name})").format(name=_(louis.table_name(louis.default_table(
                        i18n.resolve(conf["general"]["language"]))))) if v == "auto" else _(louis.table_name(v))),
            Setting(_label("&Input table:"), ["auto"] + [t["file"] for t in louis.tables(output=False)],
                    conf["braille"]["inputTable"], set_input_table,
                    lambda v: _("Automatic ({name})").format(name=_(louis.table_name(louis.default_input_table(
                        i18n.resolve(conf["general"]["language"]))))) if v == "auto" else _(louis.table_name(v))),
            Action(_label("Document formatting"), self._open_document_formatting),
            Action(_label("Speech &dictionaries"), self._open_dictionary),
            Action(_label("&Punctuation/symbol pronunciation..."), self._open_symbols),
            Action(_label("I&nput gestures..."), self._open_input_gestures),
            Action(_label("Speech"), lambda: self._open_group("speech")),
            Action(_label("Keyboard"), lambda: self._open_group("keyboard")),
            Action(_label("Mouse"), lambda: self._open_group("mouse")),
            Action(_label("Browse Mode"), lambda: self._open_group("browse")),
            Action(_label("Object Presentation"), lambda: self._open_group("objects")),
            Action(_label("Review Cursor"), lambda: self._open_group("review")),
            Action(_label("Visual Highlight"), self.cmd_toggle_highlighter),
            Action(_label("Check for update") + "...", self.cmd_check_for_update),
            Action(_label("Commands &Quick Reference"), self.cmd_commands_quick_reference),
            Action(_label("&About..."), self.cmd_about),
            Action(_label("View &log"), self.cmd_view_log),
            Action(_label("&Speech viewer"), self.cmd_toggle_speech_viewer),
            Action(_label("&Braille viewer"), self.cmd_toggle_braille_viewer),
            Action(_("Configuration profiles"), self._open_profiles),
            Action(pgettext("addonStore", "Installed add-ons"), self._open_installed),
            Action(_("Add-on Store"), self._open_store),
            Action(_label("&Save configuration"), lambda: (self.save_settings(), self.say(_("Configuration saved")))),
            Action(_label("&Revert to saved configuration"), self.cmd_revert_configuration),
            Action(_label("Python Console"), self.cmd_python_console),
            Action(_label(pgettext("remote", "R&emote Access")), self._open_remote),
            Action("~/Library/Application Support/nvda-mac", self.cmd_open_config_directory),
            Action(_("Restart NVDA"), self.cmd_restart),
            Action(_label("E&xit"), self.cmd_quit),
        ]
        items.insert(items.index(next(i for i in items if isinstance(i, Action))), Setting(
            _label("&Sound split mode:"), ["off", "left", "right"], conf["speech"].get("soundSplit", "off"), set_split,
            lambda v: {"off": _("off"), "left": _("Left"), "right": _("Right")}[v]))
        items.insert(items.index(next(i for i in items if isinstance(i, Action))),
                     Action(_label("&Preferences"), self.cmd_settings_window))
        return items

    # Review cursor and OCR --------------------------------------------------------------------------
    def _review(self):
        from .review import Review, object_text, screen_text
        if self.review is None:
            if self.review_mode == "screen":
                window = None
                if self.focus is not None:
                    window = self.focus.get("AXWindow") or self.focus.get("AXTopLevelUIElement")
                self.review = Review(screen_text(window) if window is not None else "")
            elif self.review_mode == "document" and self.buffer is not None:
                self.review = Review(self.buffer.text, self.buffer.caret)
            elif self.browse_mode:
                self.review = Review(self.buffer.text, self.buffer.caret)
            elif self.navigator is not None:
                self.review = Review(object_text(self.navigator))
            else:
                self.review = Review("")
        return self.review

    def _review_say(self, result: Optional[str], edge: str, char: bool = False) -> None:
        if result is None:
            self.say(_(edge))
        elif char:
            self.speech.speak_character(result if result != "\n" else "")
            if result in ("", "\n"):
                self.say(_("blank"))
        else:
            self.say(result if result.strip() else _("blank"))

    def cmd_review_previous_line(self): self._review_say(self._review().previous_line(), "Top")
    def cmd_review_current_line(self): self._review_say(self._review().line(), "blank")
    def cmd_review_next_line(self): self._review_say(self._review().next_line(), "Bottom")
    def cmd_review_previous_word(self): self._review_say(self._review().previous_word(), "Top")
    def cmd_review_current_word(self): self._review_say(self._review().word(), "blank")
    def cmd_review_next_word(self): self._review_say(self._review().next_word(), "Bottom")
    def cmd_review_previous_character(self): self._review_say(self._review().previous_char(), "Top", char=True)
    def cmd_review_next_character(self): self._review_say(self._review().next_char(), "Bottom", char=True)

    def cmd_ocr(self):
        """NVDA+R: recognise the text of the navigator object (or its window) and read it in browse mode."""
        target = self.navigator or self.focus
        if target is None or self.ocr_recognize is None or not self._need_capture():
            return
        self.say(_("Recognizing"))

        def done(lines):
            if isinstance(lines, Exception):
                self.say(str(lines))
                return
            self.show_document([l for l in lines if l.strip()])
            if self.conf.get("ocr", {}).get("autoSayAllOnResult", False) and self.buffer is not None:
                self._say_all_buffer(interrupt_first=False)
        work = lambda: self.ocr_recognize(target)  # noqa: E731
        if self.run_async:
            self.run_async(work, done)
        else:
            try:
                done(work())
            except Exception as e:
                done(e)

    mouse_click: Optional[Callable[..., None]] = None      # (x, y, right=False); set by macos.run
    mouse_move: Optional[Callable[[float, float], None]] = None
    mouse_position: Optional[Callable[[], tuple]] = None
    document_lines: list = []

    def _click_document_text(self, right: bool = False) -> None:
        """Enter on recognised text clicks it on screen, as NVDA's OCR result does."""
        index = self.buffer.index
        line = self.document_lines[index] if index < len(self.document_lines) else None
        locate = getattr(line, "locate", None)
        if locate is None or self.mouse_click is None:
            return
        offset = self.buffer.caret - self.buffer.starts[index]
        import re
        word = next((m for m in re.finditer(r"\S+", str(line)) if m.start() <= offset < m.end() or m.start() > offset), None)
        start, length = (word.start(), word.end() - word.start()) if word else (0, len(line))
        x, y = locate(start, length)
        self.buffer, self.virtual_document = None, False
        self.mouse_click(x, y, right)

    def show_document(self, lines: list[str]) -> None:
        """A text document in browse mode (an OCR result): arrows read it, Escape leaves."""
        from .browsemode import Line, Segment
        self.document_lines = list(lines)
        doc = [Line(text, [Segment(0, len(text), None)]) for text in lines] or [Line("", [Segment(0, 0, None, prefix=_("blank"))])]
        self.buffer = Buffer(None, doc)
        self.focus_mode, self.virtual_document = False, True
        self.say(self.buffer.line())

    # Profiles and key bindings ----------------------------------------------------------------
    def _activate_profile(self, name: Optional[str], announce: bool = False) -> None:
        from . import config
        if name == self.profile:
            return
        self.profile = name
        self.conf = config.apply_profile(self.base_conf, name) if name else self.base_conf
        self._sync_formatting()
        self.speech.symbol_level = self.conf["speech"]["symbolLevel"]
        if announce:
            self.say(name or _("(normal configuration)").strip("()"))

    def save_settings(self) -> None:
        from . import config
        if self.profile:
            config.save_profile(self.profile, config.diff(self.base_conf, self.conf))
        else:
            self.save_config()

    def _apply_user_gestures(self) -> None:
        from . import config
        for command, gestures in config.load_gestures().items():
            if not hasattr(self, "cmd_" + command):
                log.warning("gestures.ini: no command %s", command)
                continue
            for g in [g for g, c in self.gestures.items() if c == command]:
                del self.gestures[g]
            from .addons import gesture_name
            for g in gestures:
                self.gestures[gesture_name(g)] = command

    def _describe(self, command: Optional[str]) -> str:
        return (command or "").replace("_", " ")

    def _open_profiles(self):
        from . import config
        names = [None] + config.profile_names()
        items = [Action(n or _("(normal configuration)").strip("()"), lambda n=n: self._activate_profile(n, announce=True))
                 for n in names]
        if self.app_name:
            def create():
                config.save_profile(self.app_name, {})
                self.base_conf.setdefault("profileTriggers", {})[self.app_name] = self.app_name
                self.save_config()
                self._activate_profile(self.app_name, announce=True)
            items.append(Action(f"{_label('&New')} {self.app_name}", create))
        self.modal = Menu(self.say, items)

    # More global commands -------------------------------------------------------------------------
    def cmd_review_mode_next(self): self._review_mode(1)
    def cmd_review_mode_previous(self): self._review_mode(-1)

    def _review_mode(self, step: int):
        i = REVIEW_MODES.index(self.review_mode)
        self.review_mode = REVIEW_MODES[max(0, min(len(REVIEW_MODES) - 1, i + step))]
        self.review = None
        self.say({"object": _("Object review"), "document": _("Document review"),
                  "screen": _("Screen review")}[self.review_mode])

    def cmd_report_formatting(self):
        focus = self.focus
        info = None
        if focus is not None and focus.role in TEXT_ROLES and hasattr(focus, "formatting"):
            info = focus.formatting()
        if not info:
            self.say(_("No formatting information"))
            return
        from .presentation import formatting_speech
        self.say(formatting_speech(info, None, {}, everything=True) or _("No formatting information"))

    def cmd_report_clipboard(self):
        text = self.clipboard_text() if hasattr(self, "clipboard_text") and self.clipboard_text else None
        if not text:
            self.say(_("There is no text on the clipboard"))
        elif len(text) > 1024:
            self.say(ngettext("The clipboard contains a large amount of text. It is %s character long",
                              "The clipboard contains a large amount of text. It is %s characters long",
                              len(text)) % len(text))
        else:
            self.say(text)

    clipboard_text: Optional[Callable[[], Optional[str]]] = None
    battery_status: Optional[Callable[[], Optional[tuple]]] = None

    def cmd_report_battery(self):
        status = self.battery_status() if self.battery_status else None
        if status is None:
            self.say(_("No system battery"))
            return
        percent, plugged = status
        self.say(f"{ngettext('%d percent', '%d percent', percent) % percent} "
                 f"{_('Plugged in') if plugged else _('Unplugged')}")

    def cmd_toggle_input_help(self):
        self.input_help = not self.input_help
        self.say(_("input help on. Press {gestureKeys} again to turn it off.").format(gestureKeys="NVDA+1")
                 if self.input_help else _("input help off"))

    def cmd_toggle_command_keys(self):
        on = not self.conf["keyboard"]["speakCommandKeys"]
        self.conf["keyboard"]["speakCommandKeys"] = on
        self.say(_("speak command keys on") if on else _("speak command keys off"))

    def cmd_toggle_sleep_mode(self):
        if self.app_name in self.sleeping_apps:
            self.sleeping_apps.discard(self.app_name)
            self.say(_("Sleep mode off"))
        else:
            self.say(_("Sleep mode on"))
            self.sleeping_apps.add(self.app_name)

    def braille_key(self, block: int, argument: int) -> None:
        """A key on the braille display (scrolling is the display's own): lines and routing keys."""
        from . import braille
        if block == braille.BLK_BASIC:
            command = {braille.CMD_LNUP: "previous_line", braille.CMD_LNDN: "next_line",
                       braille.CMD_TOP: "top", braille.CMD_BOT: "bottom"}.get(argument)
            if command and self.browse_mode:
                getattr(self, "browse_" + command)()
            elif command in ("previous_line", "next_line"):
                self.handle_key("upArrow" if command == "previous_line" else "downArrow")
        elif block == braille.BLK_PASSDOTS:
            self._braille_input().dots(argument & 0xFF, bool(argument & braille.DOT_SPACE))
        elif block == braille.BLK_PASSCHAR and self.type_text is not None:
            self.type_text(chr(argument))
        elif block == braille.BLK_ROUTE and self.browse_mode and self.braille is not None:
            # Routing key: the caret to that cell's character, and activate what is there.
            line_start = self.buffer.starts[self.buffer.index]
            self.buffer.caret = min(line_start + self.braille.source_index(argument), len(self.buffer.text) - 1)
            if self.conf["braille"].get("speakOnRouting"):
                self.speech.speak_character(self.buffer.char())
            self.browse_activate()

    type_text: Optional[Callable[[str], None]] = None      # set by macos.run
    send_key: Optional[Callable[[str], None]] = None

    def _braille_input(self):
        from . import i18n, louis
        from .brailleinput import BrailleInput
        table = louis.resolve(self.conf["braille"]["inputTable"], i18n.resolve(self.conf["general"]["language"]), input=True)
        current = getattr(self, "_braille_input_state", None)
        if current is None or current.table != table:
            current = self._braille_input_state = BrailleInput(
                table, lambda text: self.type_text and self.type_text(text),
                lambda key: self.send_key and self.send_key(key),
                lambda text: self.speech.speak(text, raw=True))
        return current

    def _open_document_formatting(self):
        """NVDA's Document Formatting settings, spoken: Up/Down, Left/Right to change, Escape."""
        settings = self.conf["documentFormatting"]
        on_off = lambda v: _("on") if v else _("off")  # noqa: E731

        def flag(key):
            def apply(value):
                settings[key] = value
            return apply
        items = self._formatting_settings()
        items.append(Setting(_("Toggles on and off the reporting of CLDR characters, such as emojis"), [True, False],
                             self.conf["speech"].get("includeCLDR", True), self._set_cldr, on_off))
        self.modal = Menu(self.say, items)

    def _set_cldr(self, value):
        from . import symbols
        self.conf["speech"]["includeCLDR"] = value
        symbols.INCLUDE_CLDR = value
        symbols.processor.cache_clear()

    def cmd_toggle_cldr(self):
        value = not self.conf["speech"].get("includeCLDR", True)
        self._set_cldr(value)
        self.say(_("report CLDR characters on") if value else _("report CLDR characters off"))

    def _group_settings(self, group: str) -> list:
        """NVDA's settings panels beyond the main menu, as spoken lists."""
        c = self.conf
        on_off = lambda v: _("on") if v else _("off")  # noqa: E731

        def flag(section, key, default):
            def apply(value):
                c.setdefault(section, {})[key] = value
                self._sync_formatting()
            return Setting(_label(LABELS[(section, key)]), [True, False], c.setdefault(section, {}).get(key, default), apply, on_off)

        def number(section, key, default, values, label):
            def apply(value):
                c.setdefault(section, {})[key] = value
                self._sync_formatting()
            return Setting(_label(label), values, c.setdefault(section, {}).get(key, default), apply, str)

        if group == "speech":
            return [flag("speech", "sayCapForCapitals", False), flag("speech", "beepForCapitals", False),
                    number("speech", "capPitchChange", 30, list(range(0, 101, 10)), "Capital pitch change percentage"),
                    flag("speech", "autoLanguageSwitching", True), flag("speech", "delayedCharacterDescriptions", False),
                    flag("speech", "unicodeNormalization", False)]
        if group == "keyboard":
            return [flag("keyboard", "speechInterruptForCharacters", True), flag("keyboard", "speechInterruptForEnter", True),
                    flag("keyboard", "beepForLowercaseWithCapslock", True), flag("keyboard", "useCapsLockAsNVDAModifierKey", True),
                    flag("keyboard", "speakCommandKeys", False)]
        if group == "mouse":
            return [Setting(_label("Text &unit resolution:"), list(self.MOUSE_UNITS), c["mouse"].get("mouseTextUnit", "paragraph"),
                            lambda v: c["mouse"].__setitem__("mouseTextUnit", v), lambda v: _(v)),
                    flag("mouse", "reportObjectRoleOnMouseEnter", False), flag("mouse", "audioCoordinatesOnMouseMove", False)]
        if group == "browse":
            return [number("virtualBuffers", "maxLineLength", 100, [40, 60, 80, 100, 120, 150, 200, 250, 500, 1000],
                           "&Maximum number of characters on one line"),
                    number("virtualBuffers", "linesPerPage", 25, [5, 10, 15, 20, 25, 30, 40, 50, 100], "Number of lines per page"),
                    flag("virtualBuffers", "passThroughAudioIndication", True), flag("virtualBuffers", "autoSayAllOnPageLoad", True),
                    flag("virtualBuffers", "autoFocusFocusableElements", True), flag("virtualBuffers", "includeLayoutTables", False),
                    flag("virtualBuffers", "useScreenLayout", True)]
        if group == "objects":
            return [flag("presentation", "reportTooltips", False), flag("presentation", "reportNotifications", True),
                    flag("presentation", "reportKeyboardShortcuts", True), flag("presentation", "reportObjectPositionInformation", True),
                    flag("presentation", "reportObjectDescriptions", True), flag("presentation", "reportBackgroundProgressBars", False),
                    flag("presentation", "reportDynamicContentChanges", True)]
        if group == "general":
            return [flag("general", "playStartAndExitSounds", True), flag("general", "showWelcomeDialogAtStartup", True),
                    flag("general", "saveConfigurationOnExit", True)]
        if group == "braille":
            return [flag("braille", "showCursor", True), flag("braille", "speakOnRouting", False),
                    flag("braille", "autoScroll", False)]
        if group == "magnifier":
            m = c.setdefault("magnifier", {})
            return [Setting(_("Zoom"), [1.5, 2.0, 3.0, 4.0, 6.0, 8.0, 10.0], m.get("zoom", 2.0),
                            lambda v: m.__setitem__("zoom", v), lambda v: f"{v:g}x"),
                    Setting(_("Color filter"), ["normal", "grayscale", "inverted"], m.get("filter", "normal"),
                            lambda v: m.__setitem__("filter", v), lambda v: v)]
        if group == "review":
            return [flag("reviewCursor", "followFocus", True), flag("reviewCursor", "followCaret", True),
                    flag("reviewCursor", "simpleReviewMode", True)]
        return []

    def _open_group(self, group: str):
        self.modal = Menu(self.say, self._group_settings(group))

    def _open_dictionary(self, name: str = "default", title: str = "&Default dictionary..."):
        from .modes import DictionaryEditor
        self.modal = DictionaryEditor(self.say, self.speech.speak_character, name, title)

    def _open_symbols(self):
        from . import i18n
        from .modes import SymbolEditor
        self.modal = SymbolEditor(self.say, self.speech.speak_character, i18n.language)

    def _open_input_gestures(self):
        from .modes import InputGestures
        self.modal = InputGestures(self.say, self)

    def _open_store(self):
        from . import addonstore, i18n
        self.modal = addonstore.Store(self.say, self, i18n.language, self.run_async)

    def _open_installed(self):
        from . import addonstore
        from . import i18n
        self.modal = addonstore.Installed(self.say, self, i18n.language, self.run_async)

    # Mouse and app notifications --------------------------------------------------------------------
    caps_lock_on: Optional[Callable[[], bool]] = None        # set by macos.run
    poll_focus: Optional[Callable[..., None]] = None
    native_gui = False                  # NVDA's dialogs as real windows (set on macOS)
    save_config: Optional[Callable[[], None]] = None
    addons_disabled = False

    MOUSE_UNITS = ("character", "word", "line", "paragraph")

    def cmd_toggle_mouse_text_resolution(self):
        current = self.conf["mouse"].get("mouseTextUnit", "paragraph")
        new = self.MOUSE_UNITS[(self.MOUSE_UNITS.index(current) + 1) % 4] if current in self.MOUSE_UNITS else "paragraph"
        self.conf["mouse"]["mouseTextUnit"] = new
        self.say({"character": _("character"), "word": _("word"), "line": _("line"),
                  "paragraph": _("paragraph")}[new])

    def mouse_moved(self, element: Any, text_under: Optional[str] = None) -> None:
        """What is under the mouse: the text at the pointer (by the mouse text unit) as NVDA, with the
        object's role only when it is entered and "report role when mouse enters object" is on."""
        if element is None or not self.conf["mouse"]["enableMouseTracking"]:
            return
        if self.conf["reviewCursor"].get("followMouse", False):
            self.navigator, self.review = element, None
        if text_under and text_under.strip():
            text = text_under.strip()
            if self.conf["mouse"].get("reportObjectRoleOnMouseEnter") and element != getattr(self, "_mouse_element", None):
                from .presentation import role_text
                text = join((role_text(element), text))
            self._mouse_element = element
        else:
            text = object_speech(element, with_description=False)
        if text and text != self._last_mouse_text:
            self._last_mouse_text = text
            self.say(text)

    def announce(self, text: str) -> None:
        """An app asked for something to be read (AXAnnouncementRequested)."""
        if text and self.conf["presentation"].get("reportDynamicContentChanges", True):
            self.say(text, interrupt=False)

    def live_region_changed(self, element: Any) -> None:
        if not self.conf["presentation"].get("reportDynamicContentChanges", True):
            return
        text = descendant_text(element) or name_text(element)
        if text:
            self.say(text, interrupt=False)

    def _speak_navigator(self):
        self.say(object_speech(self.navigator) if self.navigator is not None else _("No focus"))

    def _move(self, target: Any, missing: str):
        if target is None:
            self.say(_(missing))
            return
        self.navigator = target
        self._speak_navigator()

    def _sibling(self, step: int) -> Any:
        if self.navigator is None:
            return None
        parent = self.navigator.get("AXParent")
        siblings = (parent.get("AXChildren") or []) if parent is not None else []
        for i, sibling in enumerate(siblings):
            if sibling == self.navigator:
                j = i + step
                return siblings[j] if 0 <= j < len(siblings) else None
        return None
