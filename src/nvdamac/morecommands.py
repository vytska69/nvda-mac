"""The rest of NVDA's global and browse mode commands (globalCommands.py, browseMode.py), as a mixin
of the screen reader: mouse buttons and scrolling, the synth settings ring's ends and large steps,
every document formatting toggle, automatic language switching, simple review mode, object
navigation in flow order, caret / review / focus locations, shortcut keys, the status line spelled
or copied, settings sections, profiles, plugins, braille settings and modifier keys, OCR language
and automatic refresh, Unicode normalization, the caret's language, sentences, tables' rows and
columns, details, long descriptions, expanding and collapsing, and Remote Access's extras.
"""
from __future__ import annotations

import logging
import time
from typing import Any, Callable, Optional

from .i18n import _, pgettext
from .presentation import descendant_text, join, name_text, object_speech

log = logging.getLogger(__name__)

MORE_GESTURES: dict = {}        # NVDA's keys for these are in core.GLOBAL_GESTURES

# NVDA's document formatting toggles: command -> (setting, message when on, message when off).
FORMATTING_TOGGLES = {
    "font_name": ("reportFontName", "report font name on", "report font name off"),
    "font_size": ("reportFontSize", "report font size on", "report font size off"),
    "font_attributes": ("reportFontAttributes", "report font attributes on", "report font attributes off"),
    "superscripts_and_subscripts": ("reportSuperscriptsAndSubscripts", "report superscripts and subscripts on",
                                    "report superscripts and subscripts off"),
    "emphasis": ("reportEmphasis", "report emphasis on", "report emphasis off"),
    "highlighted_text": ("reportHighlight", "report highlighted on", "report highlighted off"),
    "colors": ("reportColor", "report colors on", "report colors off"),
    "alignment": ("reportAlignment", "report alignment on", "report alignment off"),
    "style": ("reportStyle", "report style on", "report style off"),
    "spelling_errors": ("reportSpellingErrors", "report spelling errors on", "report spelling errors off"),
    "page": ("reportPage", "report pages on", "report pages off"),
    "line_number": ("reportLineNumber", "report line numbers on", "report line numbers off"),
    "line_indentation": ("reportLineIndentation", "report line indentation on", "report line indentation off"),
    "paragraph_indentation": ("reportParagraphIndentation", "report paragraph indentation on",
                              "report paragraph indentation off"),
    "line_spacing": ("reportLineSpacing", "report line spacing on", "report line spacing off"),
    "tables": ("reportTables", "report tables on", "report tables off"),
    "table_headers": ("reportTableHeaders", "report table row and column headers on",
                      "report table row and column headers off"),
    "table_cell_coords": ("reportTableCellCoords", "report table cell coordinates on",
                          "report table cell coordinates off"),
    "cell_borders": ("reportBorderStyle", "report cell borders on", "report cell borders off"),
    "links": ("reportLinks", "report links on", "report links off"),
    "link_type": ("reportLinkType", "report link type on", "report link type off"),
    "graphics": ("reportGraphics", "report graphics on", "report graphics off"),
    "comments": ("reportComments", "report comments on", "report comments off"),
    "lists": ("reportLists", "report lists on", "report lists off"),
    "headings": ("reportHeadings", "report headings on", "report headings off"),
    "groupings": ("reportGroupings", "report groupings on", "report groupings off"),
    "block_quotes": ("reportBlockQuotes", "report block quotes on", "report block quotes off"),
    "landmarks": ("reportLandmarks", "report landmarks and regions on", "report landmarks and regions off"),
    "articles": ("reportArticles", "report articles on", "report articles off"),
    "frames": ("reportFrames", "report frames on", "report frames off"),
    "clickable": ("reportClickable", "report if clickable on", "report if clickable off"),
    "figures": ("reportFigures", "report figures and captions on", "report figures and captions off"),
}

LAYOUT_ROLES = ("AXGroup", "AXSplitGroup", "AXScrollArea", "AXLayoutArea", "AXLayoutItem", "AXUnknown")


def _make_toggle(command: str):
    key, on, off = FORMATTING_TOGGLES[command]

    def toggle(self):
        settings = self.conf.setdefault("documentFormatting", {})
        settings[key] = not settings.get(key, key in _DEFAULT_ON)
        self.say(_(on) if settings[key] else _(off))
    toggle.__doc__ = f"NVDA's toggle for {key}."
    return toggle


_DEFAULT_ON = {"reportSpellingErrors", "reportHeadings", "reportLinks", "reportLists", "reportTables",
               "reportLandmarks", "reportGraphics", "reportTableHeaders", "reportTableCellCoords",
               "reportBlockQuotes", "reportArticles", "reportFrames", "reportClickable", "reportFigures",
               "reportComments", "reportGroupings", "reportLineIndentation"}


class MoreCommands:
    """Mixed into ScreenReader; uses its say, speech, conf, focus, navigator, buffer, braille..."""

    # Mouse ----------------------------------------------------------------------------------------
    mouse_button: Optional[Callable[..., None]] = None      # (x, y, right, down); set by macos.run
    mouse_scroll: Optional[Callable[[int, int], None]] = None
    _locked_buttons: set = set()

    def _toggle_button(self, right: bool):
        if self.mouse_button is None or self.mouse_position is None:
            return
        x, y = self.mouse_position()
        locked = right in self._locked_buttons
        self.mouse_button(x, y, right, not locked)
        self._locked_buttons = self._locked_buttons ^ {right}
        if right:
            self.say(_("Right mouse button unlock") if locked else _("Right mouse button lock"))
        else:
            self.say(_("Left mouse button unlock") if locked else _("Left mouse button lock"))

    def cmd_toggle_left_mouse_button(self):
        self._toggle_button(False)

    def cmd_toggle_right_mouse_button(self):
        self._toggle_button(True)

    def _scroll(self, dx: int, dy: int):
        if self.mouse_scroll:
            self.mouse_scroll(dx, dy)

    def cmd_mouse_scroll_up(self): self._scroll(0, 3)
    def cmd_mouse_scroll_down(self): self._scroll(0, -3)
    def cmd_mouse_scroll_left(self): self._scroll(3, 0)
    def cmd_mouse_scroll_right(self): self._scroll(-3, 0)

    # Synth settings ring: ends and large steps ------------------------------------------------------
    def _ring_set(self, chooser):
        settings, voices = self._synth_settings()
        name, get, put = settings[self._synth_setting % len(settings)]
        if name == "Rate":
            put(chooser([round(r / 20, 2) for r in range(0, 21)], get()))
        elif voices:
            put(chooser(voices, get()))
        self._speak_synth_setting()

    def cmd_first_value_synth_ring(self):
        self._ring_set(lambda values, _current: values[0])

    def cmd_last_value_synth_ring(self):
        self._ring_set(lambda values, _current: values[-1])

    def cmd_increase_large_synth_setting(self):
        self._change_synth_setting(4)

    def cmd_decrease_large_synth_setting(self):
        self._change_synth_setting(-4)

    # Speech ------------------------------------------------------------------------------------------
    def cmd_cycle_language_switching(self):
        """NVDA's automatic language switching: text marked as another language is read with a voice
        for it (web pages' lang attributes, AXLanguage)."""
        value = not self.conf["speech"].get("autoLanguageSwitching", True)
        self.conf["speech"]["autoLanguageSwitching"] = value
        self.say(_("Automatic language switching on") if value else _("Automatic language switching off"))

    def line_language(self) -> Optional[str]:
        if not self.conf["speech"].get("autoLanguageSwitching", True) or self.buffer is None:
            return None
        seg = self.buffer.segment
        element = seg.element if seg is not None else None
        while element is not None:
            lang = element.get("AXLanguage")
            if lang:
                return str(lang)
            element = element.get("AXParent") if element.role != "AXWebArea" else None
        return None

    def cmd_cycle_unicode_normalization(self):
        value = not self.conf["speech"].get("unicodeNormalization", False)
        self.conf["speech"]["unicodeNormalization"] = value
        self.say(_("Unicode normalization on") if value else _("Unicode normalization off"))

    def cmd_report_caret_language(self):
        element = self.focus
        lang = None
        while element is not None and not lang:
            lang = element.get("AXLanguage")
            element = element.get("AXParent")
        from . import i18n
        self.say(str(lang) if lang else i18n.language)

    # Review cursor and objects ---------------------------------------------------------------------
    def cmd_toggle_simple_review_mode(self):
        value = not self.conf["reviewCursor"].get("simpleReviewMode", True)
        self.conf["reviewCursor"]["simpleReviewMode"] = value
        self.say(_("simple review mode on") if value else _("simple review mode off"))

    def _is_layout(self, element) -> bool:
        return self.conf["reviewCursor"].get("simpleReviewMode", True) and element.role in LAYOUT_ROLES \
            and not (element.get("AXTitle") or element.get("AXDescription")) and len(element.get("AXChildren") or []) > 0

    def _flow(self, element, forward: bool):
        """The next (previous) object in reading order: depth first, as NVDA's flow navigation."""
        if forward:
            kids = element.get("AXChildren") or []
            if kids:
                return kids[0]
            while element is not None:
                parent = element.get("AXParent")
                siblings = list(parent.get("AXChildren") or []) if parent is not None else []
                index = next((i for i, s in enumerate(siblings) if s == element), -1)
                if 0 <= index < len(siblings) - 1:
                    return siblings[index + 1]
                element = parent
            return None
        parent = element.get("AXParent")
        if parent is None:
            return None
        siblings = list(parent.get("AXChildren") or [])
        index = next((i for i, s in enumerate(siblings) if s == element), -1)
        if index <= 0:
            return parent
        node = siblings[index - 1]
        while node.get("AXChildren"):
            node = list(node.get("AXChildren"))[-1]
        return node

    def _flow_move(self, forward: bool):
        node = self.navigator
        for _step in range(200):
            node = self._flow(node, forward) if node is not None else None
            if node is None or not self._is_layout(node):
                break
        self._move(node, "No next" if forward else "No previous")

    def cmd_navigator_next_in_flow(self):
        self._flow_move(True)

    def cmd_navigator_previous_in_flow(self):
        self._flow_move(False)

    def cmd_navigator_move_focus(self):
        """NVDA+Shift+Backspace: the focus to the navigator object (or the caret to the review cursor)."""
        if self.navigator is None:
            return
        if not (hasattr(self.navigator, "focus") and self.navigator.focus()):
            self.say(_("No focus"))

    _last_review_char = 0.0

    def cmd_review_current_character(self):
        """NVDA+Period: the character at the review cursor (the caret in browse mode); twice quickly,
        its description ("Alfa")."""
        if self.review is None and self.browse_mode:
            return self.cmd_report_current_character()
        review = self._review()
        now = time.monotonic()
        if now - self._last_review_char < 0.5:
            from . import symbols
            self._last_review_char = 0.0
            description = symbols.description(review.char())
            if description:
                self.speech.speak(description, raw=True)
                return
        self._last_review_char = now
        self._review_say(review.char(), "blank", char=True)

    def cmd_review_current_symbol(self):
        from . import symbols
        char = self._review().char()
        self.say(join((char, symbols.character(char))) if char.strip() else _("blank"))

    def cmd_review_previous_page(self):
        review = self._review()
        for _i in range(20):
            if review.previous_line() is None:
                break
        self._review_say(review.line(), "Top")

    def cmd_review_next_page(self):
        review = self._review()
        for _i in range(20):
            if review.next_line() is None:
                break
        self._review_say(review.line(), "Bottom")

    def cmd_review_start_of_selection(self):
        rng = self.focus.get_range("AXSelectedTextRange") if self.focus is not None and hasattr(self.focus, "get_range") else None
        if rng is None:
            self.say(_("No selection"))
            return
        self.review = None
        review = self._review()
        review.pos = rng[0]
        self._review_say(review.char(), "blank", char=True)

    def cmd_review_end_of_selection(self):
        rng = self.focus.get_range("AXSelectedTextRange") if self.focus is not None and hasattr(self.focus, "get_range") else None
        if rng is None:
            self.say(_("No selection"))
            return
        self.review = None
        review = self._review()
        review.pos = max(rng[0] + rng[1] - 1, 0)
        self._review_say(review.char(), "blank", char=True)

    def cmd_review_activate(self):
        self.cmd_activate_navigator()

    def cmd_review_move_to_start_marked(self):
        if self._review_mark is None:
            self.say(_("No start marker set"))
            return
        self._review().pos = self._review_mark
        self.cmd_review_current_character()

    def _location_of(self, element) -> str:
        frame = self.element_frame(element) if (self.element_frame and element is not None) else None
        if not frame:
            return _("No location information")
        x, y, w, h = (int(v) for v in frame)
        return f"{w} × {h}, {x}, {y}"

    def cmd_report_focus_location(self):
        self.say(self._location_of(self.focus))

    def cmd_report_caret_location(self):
        """Where the caret is on screen: the bounds of the character at the caret."""
        focus = self.focus
        rng = focus.get_range("AXSelectedTextRange") if focus is not None and hasattr(focus, "get_range") else None
        bounds = None
        if rng is not None and hasattr(focus, "bounds_for_range"):
            bounds = focus.bounds_for_range(rng[0], 1)
        if not bounds:
            self.say(_("No caret"))
            return
        x, y, w, h = (int(v) for v in bounds)
        self.say(f"{w} × {h}, {x}, {y}")

    def cmd_report_review_location(self):
        review = self._review()
        line = review.text.count("\n", 0, review.pos) + 1
        column = review.pos - review.text.rfind("\n", 0, review.pos)
        self.say(f"{_('line %s') % line} {_('column %s') % column}")

    # Shortcut keys, status line, details, long description -----------------------------------------
    def cmd_report_focus_accelerator(self):
        """The shortcut key of the focus (menu items' Command+letter, aria-keyshortcuts)."""
        element = self.focus
        if element is None:
            return
        char = element.get("AXMenuItemCmdChar")
        if char:
            mods = element.get("AXMenuItemCmdModifiers") or 0
            names = []
            if mods & 4:
                names.append("control")
            if mods & 2:
                names.append("option")
            if mods & 1:
                names.append("shift")
            if not mods & 8:
                names.append("command")
            self.say(" ".join(names + [str(char)]))
            return
        keys = element.get("AXKeyShortcutsValue") or element.get("AXKeyShortcuts")
        self.say(str(keys) if keys else _("No shortcut key"))

    _status_presses = (0.0, 0)

    def cmd_report_status_line_pressed(self):
        """NVDA+Shift+End: the status line; twice quickly spelled, three times copied."""
        last, count = self._status_presses
        now = time.monotonic()
        count = count + 1 if now - last < 0.5 else 1
        self._status_presses = (now, count)
        if count == 1:
            return self.cmd_report_status_line()
        text = self._status_text()
        if count == 2:
            for i, char in enumerate(text):
                self.speech.speak_character(char, interrupt=(i == 0))
        elif self.set_clipboard and text:
            self.set_clipboard(text)
            self.say(_("Copied to clipboard"))

    def _status_text(self) -> str:
        spoken = []
        original, self.say = self.say, lambda text, interrupt=True: spoken.append(text)
        try:
            self.cmd_report_status_line()
        finally:
            self.say = original
        text = spoken[-1] if spoken else ""
        return "" if text == _("No status line found") else text

    def cmd_review_to_status_line(self):
        text = self._status_text()
        from .review import Review
        self.review = Review(text)
        self.say(text or _("No status line found"))

    def cmd_report_details_summary(self):
        element = self.buffer.element if self.browse_mode else self.focus
        details = (element.get("AXDetailsElements") or []) if element is not None else []
        if not details:
            self.say(_("No additional details"))
            return
        self.say(" ".join(descendant_text(d) or name_text(d) for d in details))

    def cmd_activate_long_description(self):
        element = self.buffer.element if self.browse_mode else self.focus
        long = element.get("AXHelp") or element.get("AXDescription") if element is not None else None
        if long:
            self.show_document([str(long)])
        else:
            self.say(_("No long description"))

    def cmd_collapse_or_expand(self):
        element = self.buffer.element if self.browse_mode else self.focus
        if element is None:
            return
        expanded = element.get("AXExpanded")
        if expanded is None:
            return
        element.set("AXExpanded", not expanded) or element.perform("AXPress")
        self.say(_("collapsed") if expanded else _("expanded"))

    # Formatting, shown in a document --------------------------------------------------------------
    _last_format_report = 0.0

    def cmd_report_formatting_pressed(self):
        """NVDA+F: the formatting; twice quickly, shown as a document."""
        now = time.monotonic()
        if now - self._last_format_report < 0.5:
            self._last_format_report = 0.0
            spoken = []
            original, self.say = self.say, lambda text, interrupt=True: spoken.append(text)
            try:
                self.cmd_report_formatting()
            finally:
                self.say = original
            self.show_document([_("Formatting")] + [t for t in spoken if t])
            return
        self._last_format_report = now
        self.cmd_report_formatting()

    def cmd_report_link_destination_pressed(self):
        """NVDA+Shift+K: the link's address; twice quickly, in a document to read and copy."""
        now = time.monotonic()
        if now - getattr(self, "_last_link_report", 0.0) < 0.5:
            self._last_link_report = 0.0
            element = self.buffer.element if self.browse_mode else self.navigator
            while element is not None and element.role != "AXLink":
                element = element.get("AXParent")
            url = element.get("AXURL") if element is not None else None
            if url:
                self.show_document([str(url)])
            return
        self._last_link_report = now
        self.cmd_report_link_destination()

    # Configuration, profiles, plugins, log -------------------------------------------------------
    def cmd_save_configuration(self):
        self.save_settings()
        self.say(_("Configuration saved"))

    def cmd_report_active_profile(self):
        self.say(self.profile or _("normal configuration"))

    _triggers_off = False

    def cmd_toggle_profile_triggers(self):
        self._triggers_off = not self._triggers_off
        if self._triggers_off:
            self._activate_profile(None)
        self.say(_("Configuration profile triggers disabled") if self._triggers_off
                 else _("Configuration profile triggers enabled"))

    def cmd_open_profiles(self):
        self._open_profiles()

    def cmd_open_addons(self):
        self._open_installed()

    def cmd_open_settings_section(self, label: str = ""):
        self.cmd_menu()
        menu = self.modal
        for i, item in enumerate(getattr(menu, "items", [])):
            if label and label.lower() in getattr(item, "label", "").lower():
                menu.pos = i
                self.say(item.spoken())
                break

    def cmd_reload_plugins(self):
        from . import addons
        for _app, plugin in self.plugins:
            try:
                plugin.terminate()
            except Exception:
                pass
        self.plugins, self.addon_gestures, self.app_gestures = [], {}, {}
        self._loaded_addon_paths = []
        addons.load(self)
        self.say(_("Plugins reloaded"))

    _log_mark: Optional[int] = None

    def cmd_log_mark_then_copy(self):
        """NVDA+Command+Shift+F1... (unbound by default): first press marks the log, the next copies
        everything logged since."""
        from .viewer import log_ring
        lines = list(log_ring.lines)
        if self._log_mark is None:
            self._log_mark = len(lines)
            self.say(_("Log start marked"))
            return
        text = "\n".join(lines[self._log_mark:])
        self._log_mark = None
        if self.set_clipboard:
            self.set_clipboard(text)
        self.say(_("Copied to clipboard"))

    def cmd_report_screen_curtain(self):
        self.say(_("Screen curtain enabled") if self.curtain is not None else _("Screen curtain disabled"))

    def cmd_cycle_sound_split(self):
        modes = ["off", "left", "right"]
        current = self.conf["speech"].get("soundSplit", "off")
        new = modes[(modes.index(current) + 1) % 3] if current in modes else "off"
        self.conf["speech"]["soundSplit"] = new
        if hasattr(self.speech, "set_balance"):
            self.speech.set_balance(new)
        self.say({"off": _("Sound split disabled"), "left": _("Left"), "right": _("Right")}[new])

    def cmd_cycle_paragraph_style(self):
        styles = ["handler", "singleLineBreak", "multiLineBreak"]
        current = self.conf["virtualBuffers"].get("paragraphStyle", "handler")
        new = styles[(styles.index(current) + 1) % 3] if current in styles else "handler"
        self.conf["virtualBuffers"]["paragraphStyle"] = new
        self.say({"handler": _("Handled by application"), "singleLineBreak": _("Single line break"),
                  "multiLineBreak": _("Multi line break")}[new])

    # Braille --------------------------------------------------------------------------------------
    def cmd_toggle_braille_tether(self):
        """Braille follows the focus, the review cursor, or automatically whichever moved."""
        modes = ["auto", "focus", "review"]
        current = self.conf["braille"].get("tetherTo", "auto")
        new = modes[(modes.index(current) + 1) % 3] if current in modes else "auto"
        self.conf["braille"]["tetherTo"] = new
        names = {"auto": _("automatically"), "focus": _("to focus"), "review": _("to review")}
        self.say(_("Braille tethered %s") % names[new])

    def cmd_toggle_braille_cursor(self):
        value = not self.conf["braille"].get("showCursor", True)
        self.conf["braille"]["showCursor"] = value
        self.say(_("Braille cursor on") if value else _("Braille cursor off"))

    def cmd_toggle_speak_on_routing(self):
        value = not self.conf["braille"].get("speakOnRouting", False)
        self.conf["braille"]["speakOnRouting"] = value
        self.say(_("Speak when routing on") if value else _("Speak when routing off"))

    def cmd_toggle_braille_auto_scroll(self):
        """The display scrolls on by itself, at the auto scroll rate."""
        value = not self.conf["braille"].get("autoScroll", False)
        self.conf["braille"]["autoScroll"] = value
        self.say(_("Braille auto scroll on") if value else _("Braille auto scroll off"))
        if value:
            self._auto_scroll_tick()

    def _auto_scroll_tick(self):
        if not self.conf["braille"].get("autoScroll") or self.braille is None or self.call_later is None:
            return
        if not self.braille.scroll(1):
            self.conf["braille"]["autoScroll"] = False
            return
        self.call_later(self.conf["braille"].get("autoScrollSeconds", 3.0), self._auto_scroll_tick)

    def cmd_increase_braille_auto_scroll_rate(self):
        rate = max(0.5, self.conf["braille"].get("autoScrollSeconds", 3.0) - 0.5)
        self.conf["braille"]["autoScrollSeconds"] = rate
        self.say(f"{rate:g}")

    def cmd_decrease_braille_auto_scroll_rate(self):
        rate = min(20.0, self.conf["braille"].get("autoScrollSeconds", 3.0) + 0.5)
        self.conf["braille"]["autoScrollSeconds"] = rate
        self.say(f"{rate:g}")

    def cmd_braille_to_focus(self):
        if self.braille is not None and self.focus is not None:
            self.braille.show(object_speech(self.focus))

    def cmd_braille_report_formatting(self):
        self.cmd_report_formatting()

    def cmd_braille_translate(self):
        self._braille_input().flush()

    def cmd_braille_erase_last_cell(self):
        self._braille_input().dots(0x40)

    def cmd_braille_enter(self):
        self._braille_input().dots(0x80)

    def _braille_modifier(self, *mods: str):
        braille_input = self._braille_input()
        braille_input.modifiers = set(getattr(braille_input, "modifiers", set())) ^ set(mods)
        self.say(" ".join(sorted(braille_input.modifiers)) or _("off"))

    def cmd_braille_toggle_shift(self): self._braille_modifier("shift")
    def cmd_braille_toggle_control(self): self._braille_modifier("control")
    def cmd_braille_toggle_option(self): self._braille_modifier("option")
    def cmd_braille_toggle_command(self): self._braille_modifier("command")
    def cmd_braille_toggle_nvda(self): self._braille_modifier("nvda")
    def cmd_braille_toggle_control_shift(self): self._braille_modifier("control", "shift")
    def cmd_braille_toggle_option_shift(self): self._braille_modifier("option", "shift")
    def cmd_braille_toggle_command_shift(self): self._braille_modifier("command", "shift")
    def cmd_braille_toggle_nvda_shift(self): self._braille_modifier("nvda", "shift")
    def cmd_braille_toggle_control_option(self): self._braille_modifier("control", "option")
    def cmd_braille_toggle_control_option_shift(self): self._braille_modifier("control", "option", "shift")

    # OCR ------------------------------------------------------------------------------------------
    def cmd_cycle_ocr_language(self):
        """The language Vision recognises (automatic, then the language of each NVDA translation)."""
        from . import i18n
        choices = ["auto"] + [lang.replace("_", "-") for lang in i18n.available_languages()]
        current = self.conf.setdefault("ocr", {}).get("language", "auto")
        new = choices[(choices.index(current) + 1) % len(choices)] if current in choices else "auto"
        self.conf["ocr"]["language"] = new
        self.say(_("automatically") if new == "auto" else new)

    def cmd_toggle_ocr_auto_refresh(self):
        value = not self.conf.setdefault("ocr", {}).get("autoRefresh", False)
        self.conf["ocr"]["autoRefresh"] = value
        self.say(_("Automatic refresh on") if value else _("Automatic refresh off"))
        if value:
            self._ocr_refresh_tick()

    def _ocr_refresh_tick(self):
        if not self.conf["ocr"].get("autoRefresh") or not self.virtual_document or self.call_later is None:
            return
        target = self.navigator or self.focus
        if target is not None and self.ocr_recognize is not None:
            def done(lines):
                if isinstance(lines, list) and self.virtual_document:
                    caret = self.buffer.caret
                    from .browsemode import Buffer, Line, Segment
                    self.document_lines = list(lines)
                    self.buffer = Buffer(None, [Line(t, [Segment(0, len(t), None)]) for t in lines if t.strip()] or
                                         [Line("", [Segment(0, 0, None)])])
                    self.buffer.caret = min(caret, max(len(self.buffer.text) - 1, 0))
            (self.run_async or (lambda w, t: t(w())))(lambda: self.ocr_recognize(target), done)
        self.call_later(1.5, self._ocr_refresh_tick)

    # Math -----------------------------------------------------------------------------------------
    def cmd_interact_with_math(self):
        from .mathspeech import is_math, parts
        element = self.buffer.element if self.browse_mode else self.navigator
        while element is not None and not is_math(element):
            element = element.get("AXParent")
        if element is None:
            self.say(_("Not math"))
            return
        self.show_document(parts(element))

    # Browse mode: sentences, table rows and columns, layout tables, screen layout ------------------
    def browse_next_sentence(self):
        self._sentence(True)

    def browse_previous_sentence(self):
        self._sentence(False)

    def _sentence(self, forward: bool):
        import re
        buffer = self.buffer
        text, caret = buffer.text, buffer.caret
        ends = [m.end() for m in re.finditer(r"[.!?…](\s+|$)|\n", text)]
        if forward:
            target = next((e for e in ends if e > caret and e < len(text)), None)
        else:
            starts = [0] + [e for e in ends if e < caret]
            target = starts[-2] if len(starts) >= 2 and starts[-1] >= caret - 1 else (starts[-1] if starts else None)
        if target is None:
            self.say(_("No next") if forward else _("No previous"))
            return
        buffer.caret = target
        end = next((e for e in ends if e > target), len(text))
        self.say(text[target:end].strip())

    def _table_cells(self, row: Optional[int] = None, column: Optional[int] = None) -> list:
        from .browsemode import cell_coordinates
        seg = self.buffer.segment
        if seg is None or seg.table is None:
            return []
        found, seen = [], set()
        for i, line in enumerate(self.buffer.lines):
            for s in line.segments:
                if s.table == seg.table and s.cell is not None and id(s.cell) not in seen:
                    r, c = cell_coordinates(s.cell, s.table)
                    if (row is None or r == row) and (column is None or c == column):
                        seen.add(id(s.cell))
                        found.append((r, c, i, s))
        return sorted(found, key=lambda f: (f[0], f[1]))

    def _here(self):
        from .browsemode import cell_coordinates
        seg = self.buffer.segment
        if seg is None or seg.cell is None:
            return None
        return cell_coordinates(seg.cell, seg.table)

    def _table_jump(self, pick):
        here = self._here()
        if here is None:
            self.say(_("Not in a table cell"))
            return
        cells = pick(here)
        if not cells:
            self.say(_("Edge of table"))
            return
        r, c, i, s = cells
        self.buffer.caret = self.buffer.starts[i] + s.start
        self.say(join((_("row %s") % (r + 1), _("column %s") % (c + 1), self.buffer._cell_text(s.cell))))

    def browse_first_column(self):
        self._table_jump(lambda h: (self._table_cells(row=h[0]) or [None])[0])

    def browse_last_column(self):
        self._table_jump(lambda h: (self._table_cells(row=h[0]) or [None])[-1])

    def browse_first_row(self):
        self._table_jump(lambda h: (self._table_cells(column=h[1]) or [None])[0])

    def browse_last_row(self):
        self._table_jump(lambda h: (self._table_cells(column=h[1]) or [None])[-1])

    def _speak_cells(self, cells):
        self.speech.cancel()
        for r, c, i, s in cells:
            self.speech.speak(self.buffer._cell_text(s.cell) or _("blank"), interrupt=False)

    def browse_speak_row(self):
        here = self._here()
        self._speak_cells(self._table_cells(row=here[0])) if here else self.say(_("Not in a table cell"))

    def browse_speak_column(self):
        here = self._here()
        self._speak_cells(self._table_cells(column=here[1])) if here else self.say(_("Not in a table cell"))

    def browse_say_all_row(self):
        """The rest of the column, row by row, from here down."""
        here = self._here()
        if here:
            self._speak_cells([c for c in self._table_cells(column=here[1]) if c[0] >= here[0]])

    def browse_say_all_column(self):
        here = self._here()
        if here:
            self._speak_cells([c for c in self._table_cells(row=here[0]) if c[1] >= here[1]])

    def cmd_toggle_include_layout_tables(self):
        value = not self.conf["virtualBuffers"].get("includeLayoutTables", False)
        self.conf["virtualBuffers"]["includeLayoutTables"] = value
        self.say(_("layout tables on") if value else _("layout tables off"))

    def cmd_toggle_screen_layout(self):
        value = not self.conf["virtualBuffers"].get("useScreenLayout", True)
        self.conf["virtualBuffers"]["useScreenLayout"] = value
        self.say(_("Use screen layout on") if value else _("Use screen layout off"))
        if self.buffer is not None and not self.virtual_document:
            self._rebuild_buffer()

    def cmd_move_to_document(self):
        """NVDA+Command+Space in NVDA terms moveToParentTreeInterceptor: from a control in focus mode
        back to the page, in browse mode."""
        if self.buffer is not None and self.focus_mode:
            self.focus_mode = False
            self.say(_("Browse mode"))

    # Magnifier extras -----------------------------------------------------------------------------
    def _magnifier_edge(self, x=None, y=None):
        m = self.magnifier
        if m is None:
            return
        cx, cy = m.center
        m.center = (x if x is not None else cx, y if y is not None else cy)
        m.pan = (0.0, 0.0)
        for name in m.follow:
            m.last[name] = None

    def cmd_magnifier_pan_to_left_edge(self): self._magnifier_edge(x=0)
    def cmd_magnifier_pan_to_right_edge(self): self._magnifier_edge(x=self.magnifier.screen[0] if self.magnifier else 0)
    def cmd_magnifier_pan_to_top_edge(self): self._magnifier_edge(y=0)
    def cmd_magnifier_pan_to_bottom_edge(self): self._magnifier_edge(y=self.magnifier.screen[1] if self.magnifier else 0)

    def cmd_magnifier_move_mouse_to_view(self):
        if self.magnifier is not None and self.mouse_move:
            self.mouse_move(*self.magnifier.center)

    def _follow(self, name: str):
        m = self.magnifier
        if m is None:
            return
        m.follow[name] = not m.follow[name]
        names = {"focus": pgettext("magnifier", "System focus"), "mouse": pgettext("magnifier", "Mouse"),
                 "navigator": pgettext("magnifier", "Navigator object")}
        state = pgettext("magnifier", "enabled") if m.follow[name] else pgettext("magnifier", "disabled")
        self.say(pgettext("magnifier", "{setting} {state}").format(setting=names[name], state=state))

    def cmd_magnifier_toggle_follow_mouse(self): self._follow("mouse")
    def cmd_magnifier_toggle_follow_focus(self): self._follow("focus")
    def cmd_magnifier_toggle_follow_navigator(self): self._follow("navigator")

    def cmd_magnifier_toggle_all_follow(self):
        m = self.magnifier
        if m is None:
            return
        on = not all(m.follow.values())
        for k in m.follow:
            m.follow[k] = on
        self.say(pgettext("magnifier", "enabled") if on else pgettext("magnifier", "disabled"))

    # Remote Access extras -------------------------------------------------------------------------
    def cmd_remote_toggle_mute(self):
        if self.remote is None:
            self.say(pgettext("remote", "Not connected"))
            return
        self.remote.muted = not getattr(self.remote, "muted", False)
        self.say(_("Muted remote") if self.remote.muted else _("Unmuted remote"))

    def cmd_remote_copy_link(self):
        """nvdaremote://host:port/?key=...&mode=... for the other computer, as NVDA's Copy link."""
        if self.remote is None:
            self.say(pgettext("remote", "Not connected"))
            return
        settings = self.conf["remote"]
        other = "slave" if self.remote.mode == "master" else "master"
        link = f"nvdaremote://{settings['host']}:{settings.get('port', 6837)}/?key={self.remote.key}&mode={other}"
        if self.set_clipboard:
            self.set_clipboard(link)
        self.say(_("Copied link"))

    def cmd_remote_send_sas(self):
        """Control+Alt+Delete on the controlled Windows computer."""
        if self.remote is None or self.remote.mode != "master":
            self.say(pgettext("remote", "Not the controlling computer"))
            return
        self.remote.connection.send("send_SAS")

    def cmd_remote_connect(self):
        self._open_remote()

    def cmd_remote_toggle_connection(self):
        """NVDA+Option+R (NVDA+Alt+R): connect, or disconnect when connected."""
        if self.remote is not None:
            self.cmd_remote_disconnect()
        else:
            self._open_remote()

    def cmd_copy_last_spoken(self):
        """NVDA+Control+X: the last thing spoken to the clipboard."""
        if self.last_spoken and self.set_clipboard:
            self.set_clipboard(self.last_spoken)
            self.say(_("Copied to clipboard"))

    def cmd_toggle_braille_mode(self):
        """NVDA+Option+T (NVDA+Alt+T): braille follows the cursors, or shows what NVDA says."""
        mode = "speechOutput" if self.conf["braille"].get("mode", "followCursors") == "followCursors" else "followCursors"
        self.conf["braille"]["mode"] = mode
        self.say(_("Braille mode %s") % (_("speech output") if mode == "speechOutput" else _("follow cursors")))

    # NVDA's settings dialogs (NVDA+Control+G, S, V, A, U, K, M, O, B, D, W), spoken -----------------
    def _dialog(self, title: str, items: list):
        from .modes import Menu
        self.speech.cancel()
        self.modal = Menu(self.say, items, title=title)

    def _menu_setting(self, *labels: str) -> list:
        from .modes import Setting
        wanted = [l.replace("&", "").rstrip(":").lower() for l in labels]
        found = []
        for item in self.menu_items():
            if isinstance(item, Setting) and item.label.replace("&", "").rstrip(":").lower() in wanted:
                found.append(item)
        return found

    def cmd_dialog_general(self):
        from .i18n import _ as t
        self._dialog(t("General"), self._menu_setting("Language") + self._group_settings("general"))

    def cmd_dialog_synthesizer(self):
        self._dialog(_("Synthesizer"), self._menu_setting("Synthesizer"))

    def cmd_dialog_voice(self):
        self._dialog(_("Voice"), self._menu_setting("Voice", "Rate", "Punctuation/symbol level") +
                     self._group_settings("speech"))

    def cmd_dialog_braille(self):
        self._dialog(_("Braille"), self._menu_setting("Output table", "Input table") + self._group_settings("braille"))

    def cmd_dialog_audio(self):
        self._dialog(_("Audio"), self._menu_setting("Sound split mode"))

    def cmd_dialog_keyboard(self):
        self._dialog(_("Keyboard"), self._menu_setting("Speak typed characters", "Speak typed words") +
                     self._group_settings("keyboard"))

    def cmd_dialog_mouse(self):
        self._dialog(_("Mouse"), self._menu_setting("Enable mouse tracking") + self._group_settings("mouse"))

    def cmd_dialog_object_presentation(self):
        self._dialog(_("Object Presentation"), self._group_settings("objects"))

    def cmd_dialog_browse_mode(self):
        self._dialog(_("Browse Mode"), self._group_settings("browse"))

    def cmd_dialog_document_formatting(self):
        self._open_document_formatting()
        self.modal.title = _("Document formatting")

    def cmd_dialog_magnifier(self):
        self._dialog(_("Magnifier"), self._group_settings("magnifier"))


for _name in FORMATTING_TOGGLES:
    setattr(MoreCommands, f"cmd_toggle_report_{_name}", _make_toggle(_name))


def _browse_command(name: str):
    def run(self):
        if self.buffer is None:
            self.say(_("Not in a document"))
            return
        getattr(self, "browse_" + name)()
    run.__doc__ = f"Browse mode: {name.replace('_', ' ')} (bind it in NVDA+N > Input gestures)."
    return run


for _name in ("next_sentence", "previous_sentence", "first_column", "last_column", "first_row", "last_row",
              "speak_row", "speak_column", "say_all_row", "say_all_column"):
    setattr(MoreCommands, f"cmd_table_{_name}" if "row" in _name or "column" in _name else f"cmd_{_name}",
            _browse_command(_name))
