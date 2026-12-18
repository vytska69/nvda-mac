"""NVDA's dialogs as real macOS windows, laid out as NVDA's wx dialogs on Windows (gui/settingsDialogs.py):
the NVDA Settings dialog (a Categories list on the left, the category's controls on the right, OK,
Cancel and Apply at the bottom, the title "NVDA Settings: Speech (normal configuration)"), the Select
Synthesizer dialog (NVDA+Control+S) and the NVDA menu (NVDA+N) as a real menu.

They are ordinary windows: Tab and Shift+Tab move through the controls, the arrows change a combo box
or a slider, Space checks a check box, Control+Tab changes category, Enter is OK and Escape Cancel.
NVDA speaks them itself, from the controls it made, because asking macOS's Accessibility API about
its own windows from its own main thread would freeze it.
"""
from __future__ import annotations

import logging
from typing import Any, Callable, Optional

import AppKit
import objc
from Foundation import NSObject

from .i18n import _
from .settings import Button, CheckBox, Combo, Control, Edit, Panel, Slider, Text, plain

log = logging.getLogger(__name__)


def key(obj) -> int:
    """A stable key for an Objective-C object (Python's id() of a proxy is not)."""
    return objc.pyobjc_id(obj) if obj is not None else 0

KEY_TAB, KEY_RETURN, KEY_ESCAPE, KEY_SPACE = 48, 36, 53, 49
ARROW_STEPS = {125: 1, 124: 1, 126: -1, 123: -1, 121: 10, 116: -10, 115: -100000, 119: 100000}
SLIDER_STEPS = {126: 1, 124: 1, 125: -1, 123: -1, 116: 10, 121: -10, 115: -100000, 119: 100000}


# The open windows and NVDA's voice, set by open_* --------------------------------------------------
_state: dict = {"say": None, "windows": [], "monitor": None, "previous_app": None}


def _say(text: str, interrupt: bool = True) -> None:
    if _state["say"] and text:
        try:
            _state["say"](text, interrupt)
        except TypeError:
            _state["say"](text)


class NVDAPopUpButton(AppKit.NSPopUpButton):
    """A combo box as NVDA's on Windows: the arrows change the value without opening the list."""

    def canBecomeKeyView(self):
        return True                      # Tab stops here whatever macOS's keyboard navigation says

    def acceptsFirstResponder(self):
        return True

    def keyDown_(self, event):
        flags = event.modifierFlags()
        if not flags & (AppKit.NSEventModifierFlagCommand | AppKit.NSEventModifierFlagControl):
            step = ARROW_STEPS.get(event.keyCode())
            handler = getattr(self, "nvda_step", None)
            if step is not None and handler is not None:
                handler(step)
                return
            chars = event.characters() or ""
            if len(chars) == 1 and chars.isprintable() and chars != " " and handler is not None:
                self.nvda_letter(chars)
                return
        objc.super(NVDAPopUpButton, self).keyDown_(event)


class NVDASlider(AppKit.NSSlider):
    def canBecomeKeyView(self):
        return True

    def acceptsFirstResponder(self):
        return True

    def keyDown_(self, event):
        step = SLIDER_STEPS.get(event.keyCode())
        handler = getattr(self, "nvda_step", None)
        if step is not None and handler is not None and not event.modifierFlags() & AppKit.NSEventModifierFlagCommand:
            handler(step)
            return
        objc.super(NVDASlider, self).keyDown_(event)


class NVDAPanel(AppKit.NSPanel):
    def canBecomeKeyWindow(self):
        return True

    def canBecomeMainWindow(self):
        return True


class NVDAButton(AppKit.NSButton):
    """Buttons and check boxes Tab always stops at, as on Windows (macOS skips them unless keyboard
    navigation is on)."""

    def canBecomeKeyView(self):
        return True

    def acceptsFirstResponder(self):
        return True


class NVDAReadOnlyField(AppKit.NSTextField):
    """A read-only text field that Tab still stops at, as on Windows."""

    def acceptsFirstResponder(self):
        return True

    def canBecomeKeyView(self):
        return True


class NVDADialogController(NSObject):
    """Target of every control of one dialog, the categories list's data source and the window's
    delegate. The Python side is a Dialog."""

    def numberOfRowsInTableView_(self, table):
        return len(self.dialog.panels)

    def tableView_objectValueForTableColumn_row_(self, table, column, row):
        return _(self.dialog.panels[row].title)

    def tableViewSelectionDidChange_(self, note):
        self.dialog.category_selected(note.object().selectedRow())

    def controlChanged_(self, sender):
        self.dialog.control_changed(sender)

    def okPressed_(self, sender):
        self.dialog.ok()

    def cancelPressed_(self, sender):
        self.dialog.cancel()

    def applyPressed_(self, sender):
        self.dialog.apply()

    def controlTextDidChange_(self, note):
        self.dialog.text_changed(note.object())

    def windowWillClose_(self, note):
        self.dialog.closed()

    def cancelOperation_(self, sender):
        self.dialog.cancel()


class Dialog:
    """A dialog of NVDA's: one or more panels of controls; with more than one, a Categories list."""

    WIDTH, HEIGHT, LIST_W = 760, 560, 190

    def __init__(self, title: str, panels: list[Panel], start: int = 0, buttons=("OK", "Cancel", "Apply"),
                 on_ok: Callable[[], None] = lambda: None, on_cancel: Callable[[], None] = lambda: None,
                 title_format: Optional[str] = None):
        self.title, self.panels, self.on_ok, self.on_cancel = title, panels, on_ok, on_cancel
        self.title_format = title_format
        self.cat = max(0, min(start, len(panels) - 1))
        self.views: dict[int, Any] = {}       # id of a view -> Control (or a label of a button)
        self.view_objs: dict[int, Any] = {}
        self.last_focus = None
        self.done = False
        self.controller = NVDADialogController.alloc().init()
        self.controller.dialog = self
        # A panel that takes the keyboard without making NVDA the active app: macOS 14 and later refuse
        # to activate an app that the user did not click, but a non-activating panel still becomes the
        # key window and gets every key (as Spotlight's).
        style = (AppKit.NSWindowStyleMaskTitled | AppKit.NSWindowStyleMaskClosable |
                 AppKit.NSWindowStyleMaskNonactivatingPanel)
        listed = len(panels) > 1
        width = self.WIDTH if listed else 420
        height = self.HEIGHT if listed else 160
        self.window = NVDAPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            AppKit.NSMakeRect(0, 0, width, height), style, AppKit.NSBackingStoreBuffered, False)
        self.window.setBecomesKeyOnlyIfNeeded_(False)
        self.window.setHidesOnDeactivate_(False)
        self.window.setLevel_(AppKit.NSFloatingWindowLevel)
        self.window.setReleasedWhenClosed_(False)
        self.window.setDelegate_(self.controller)
        content = self.window.contentView()
        self.table = None
        left = 16
        if listed:
            label = AppKit.NSTextField.labelWithString_(plain(_("&Categories:")))
            label.setFrame_(AppKit.NSMakeRect(16, height - 34, self.LIST_W, 20))
            content.addSubview_(label)
            scroll = AppKit.NSScrollView.alloc().initWithFrame_(AppKit.NSMakeRect(16, 56, self.LIST_W, height - 96))
            table = AppKit.NSTableView.alloc().initWithFrame_(scroll.bounds())
            column = AppKit.NSTableColumn.alloc().initWithIdentifier_("category")
            column.setWidth_(self.LIST_W - 4)
            column.setEditable_(False)          # Tab leaves the list instead of editing a category name
            table.addTableColumn_(column)
            table.setHeaderView_(None)
            table.setDataSource_(self.controller)
            table.setDelegate_(self.controller)
            table.setAccessibilityLabel_(plain(_("&Categories:")))
            scroll.setDocumentView_(table)
            scroll.setHasVerticalScroller_(True)
            content.addSubview_(scroll)
            self.table = table
            left = 16 + self.LIST_W + 16
        self.panel_frame = AppKit.NSMakeRect(left, 56, width - left - 16, height - 72)
        self.panel_view = None
        self.buttons = []
        x = width - 16
        for name in reversed(buttons):
            action = {"OK": "okPressed:", "Cancel": "cancelPressed:", "Apply": "applyPressed:"}[name]
            button = NVDAButton.buttonWithTitle_target_action_(_(name) if name != "Apply" else plain(_("&Apply")),
                                                                    self.controller, action)
            button.setFrame_(AppKit.NSMakeRect(x - 96, 14, 96, 30))
            if name == "OK":
                button.setKeyEquivalent_("\r")
            if name == "Cancel":
                button.setKeyEquivalent_("\x1b")
            content.addSubview_(button)
            self.views[key(button)] = f"{_(name) if name != 'Apply' else plain(_('&Apply'))} {_('button')}"
            self.view_objs[key(button)] = button
            self.buttons.append(button)
            x -= 104
        self.show_panel(self.cat)
        if self.table is not None:
            self.table.selectRowIndexes_byExtendingSelection_(AppKit.NSIndexSet.indexSetWithIndex_(self.cat), False)

    # Panels ------------------------------------------------------------------------------------
    def window_title(self) -> str:
        if self.title_format:
            return self.title_format.format(category=_(self.panels[self.cat].title))
        return self.title

    def show_panel(self, index: int) -> None:
        self.cat = index
        if self.panel_view is not None:
            for sub in list(self.panel_view.subviews()):
                self.views.pop(key(sub), None)
            self.panel_view.removeFromSuperview()
            if getattr(self, "panel_scroll", None) is not None:
                self.panel_scroll.removeFromSuperview()
        panel = self.panels[index]
        rows = []
        for control in panel.controls:
            try:
                control.remember()
            except Exception:
                pass
            rows.append(control)
        frame = self.panel_frame
        row_h = 30
        doc_h = max(frame.size.height, row_h * len(rows) + 20)
        doc = AppKit.NSView.alloc().initWithFrame_(AppKit.NSMakeRect(0, 0, frame.size.width - 18, doc_h))
        y = doc_h - row_h - 6
        w = frame.size.width - 30
        for control in rows:
            label_text = plain(_(control.label)) if control.label else ""
            view = None
            if isinstance(control, CheckBox):
                view = NVDAButton.checkboxWithTitle_target_action_(label_text, self.controller, "controlChanged:")
                view.setState_(1 if control.get() else 0)
                view.setFrame_(AppKit.NSMakeRect(4, y, w, 24))
            elif isinstance(control, Button):
                view = NVDAButton.buttonWithTitle_target_action_(label_text, self.controller, "controlChanged:")
                view.sizeToFit()
                view.setFrameOrigin_((4, y))
            else:
                label = AppKit.NSTextField.labelWithString_(label_text)
                label.setFrame_(AppKit.NSMakeRect(4, y + 3, w * 0.45, 20))
                doc.addSubview_(label)
                rect = AppKit.NSMakeRect(4 + w * 0.47, y, w * 0.53, 26)
                if isinstance(control, Combo):
                    view = NVDAPopUpButton.alloc().initWithFrame_pullsDown_(rect, False)
                    self._fill_popup(view, control)
                    view.setTarget_(self.controller)
                    view.setAction_("controlChanged:")
                    view.nvda_step = lambda step, c=control, v=view: self.step(c, v, step)
                    view.nvda_letter = lambda ch, c=control, v=view: self.letter(c, v, ch)
                elif isinstance(control, Slider):
                    view = NVDASlider.sliderWithValue_minValue_maxValue_target_action_(
                        float(control.get() or 0), float(control.low), float(control.high), self.controller,
                        "controlChanged:")
                    view.setFrame_(rect)
                    view.nvda_step = lambda step, c=control, v=view: self.step(c, v, step)
                else:                                   # Edit, Text
                    view = (NVDAReadOnlyField if isinstance(control, Text) else AppKit.NSTextField).alloc() \
                        .initWithFrame_(rect)
                    view.setStringValue_(str(control.get() or ""))
                    # A read-only field stays editable to macOS (so Tab always stops there) and
                    # puts its text back when typed in.
                    view.setDelegate_(self.controller)
                view.setAccessibilityLabel_(label_text)
            doc.addSubview_(view)
            self.views[key(view)] = control
            self.view_objs[key(view)] = view
            y -= row_h
        scroll = AppKit.NSScrollView.alloc().initWithFrame_(frame)
        scroll.setHasVerticalScroller_(True)
        scroll.setDocumentView_(doc)
        doc.scrollPoint_((0, doc_h))
        self.window.contentView().addSubview_(scroll)
        self.panel_scroll = scroll
        self.panel_view = doc
        self.window.setTitle_(self.window_title())
        self._chain_key_views()

    def _chain_key_views(self) -> None:
        """Tab order as NVDA's dialogs: the Categories list, the category's controls from the top, then
        OK, Cancel, Apply, and round again (nothing else in between)."""
        order = [self.table] if self.table is not None else []
        if self.panel_view is not None:
            subs = [v for v in self.panel_view.subviews() if key(v) in self.views]
            subs.sort(key=lambda v: -v.frame().origin.y)
            order += subs
        order += list(reversed(self.buttons))           # made right to left: OK first
        self.window.setAutorecalculatesKeyViewLoop_(False)
        for current, following in zip(order, order[1:] + order[:1]):
            current.setNextKeyView_(following)
        self.window.setInitialFirstResponder_(order[0] if order else None)
        self.order = order

    def _fill_popup(self, popup, control: Combo) -> None:
        popup.removeAllItems()
        values = control.values
        for value in values:
            try:
                title = str(control.names(value)) or "—"
            except Exception:
                title = str(value)
            popup.menu().addItemWithTitle_action_keyEquivalent_(title, None, "")
        current = control.get()
        if current in values:
            popup.selectItemAtIndex_(values.index(current))

    def category_selected(self, row: int) -> None:
        if row < 0 or row == self.cat and self.panel_view is not None and self.window.isVisible() is False:
            return
        if row != self.cat:
            self.show_panel(row)
        if self.window.isVisible():
            _say(self.category_text())

    def category_text(self) -> str:
        return f"{_(self.panels[self.cat].title)} " + \
            _("{number} of {total}").format(number=self.cat + 1, total=len(self.panels))

    def change_category(self, delta: int) -> None:
        row = (self.cat + delta) % len(self.panels)
        if self.table is not None:
            self.table.selectRowIndexes_byExtendingSelection_(AppKit.NSIndexSet.indexSetWithIndex_(row), False)
            self.table.scrollRowToVisible_(row)
        else:
            self.show_panel(row)

    # Changes -----------------------------------------------------------------------------------
    def step(self, control, view, step: int) -> None:
        result = control.change(step)
        self._sync(control, view)
        if result is not None:
            _say(result)

    def letter(self, control: Combo, view, ch: str) -> None:
        values = control.values
        names = [str(control.names(v)) for v in values]
        current = values.index(control.get()) if control.get() in values else -1
        for k in list(range(current + 1, len(values))) + list(range(0, current + 1)):
            if names[k].lower().startswith(ch.lower()):
                control.remember()
                control.set(values[k])
                self._sync(control, view)
                _say(control.value_text())
                return

    def _sync(self, control, view) -> None:
        if isinstance(control, Combo):
            values = control.values
            if control.get() in values:
                view.selectItemAtIndex_(values.index(control.get()))
        elif isinstance(control, Slider):
            view.setDoubleValue_(float(control.get() or 0))

    def control_changed(self, sender) -> None:
        control = self.views.get(key(sender))
        if control is None:
            return
        try:
            if isinstance(control, CheckBox):
                if bool(sender.state()) != bool(control.get()):
                    control.toggle()
                _say(control.value_text())
            elif isinstance(control, Button):
                control.press()
            elif isinstance(control, Combo):
                values = control.values
                index = sender.indexOfSelectedItem()
                if 0 <= index < len(values) and values[index] != control.get():
                    control.remember()
                    control.set(values[index])
                    self._sync(control, sender)
                    _say(control.value_text())
            elif isinstance(control, Slider):
                value = int(round(sender.doubleValue()))
                if value != control.get():
                    control.remember()
                    control.set(value)
                    _say(control.value_text())
        except Exception:
            log.exception("setting %s", control.label)

    def text_changed(self, field) -> None:
        control = self.views.get(key(field))
        if isinstance(control, Text):
            field.setStringValue_(str(control.get() or ""))
        elif isinstance(control, Edit):
            control.remember()
            control.set(str(field.stringValue()))

    def _all_controls(self):
        for panel in self.panels:
            if panel._controls is not None:
                yield from panel._controls

    def ok(self) -> None:
        self.done = True
        try:
            self.on_ok()
        finally:
            self.window.close()

    def apply(self) -> None:
        for control in self._all_controls():
            control.original = None
            control.remember()
        self.on_ok()

    def cancel(self) -> None:
        if not self.done:
            self.done = True
            for control in reversed(list(self._all_controls())):
                try:
                    control.restore()
                except Exception:
                    log.exception("restoring %s", control.label)
            self.on_cancel()
        self.window.close()

    def closed(self) -> None:
        if not self.done:                    # the close button: as Cancel
            self.done = True
            for control in reversed(list(self._all_controls())):
                try:
                    control.restore()
                except Exception:
                    pass
        if self in _state["windows"]:
            _state["windows"].remove(self)
        if not _state["windows"]:
            previous = _state.get("previous_app")
            if previous is not None:
                previous.activateWithOptions_(0)       # back to the app that was in front

    # Speech ------------------------------------------------------------------------------------
    def _registered(self, view):
        """The control NVDA made that this responder belongs to: a text field's field editor, or a
        view inside one of NVDA's controls."""
        candidates = [view]
        if isinstance(view, AppKit.NSTextView):
            candidates.append(view.delegate())
        node = view
        for _depth in range(4):
            node = node.superview() if node is not None and hasattr(node, "superview") else None
            candidates.append(node)
        for candidate in candidates:
            if candidate is not None and (key(candidate) in self.views or
                                          (self.table is not None and candidate == self.table)):
                return candidate
        return view

    def describe(self, view) -> str:
        if view is None:
            return ""
        view = self._registered(view)
        if self.table is not None and view == self.table:
            return f"{plain(_('&Categories:'))} {_('list')} {self.category_text()}"
        thing = self.views.get(key(view))
        if isinstance(thing, Control):
            prefix = ""
            if thing.group and thing.group != getattr(self, "last_group", ""):
                prefix = f"{thing.group} {_('grouping')} "      # entering a group box, as NVDA says
            self.last_group = thing.group
            return prefix + thing.spoken()
        self.last_group = ""
        if isinstance(thing, str):
            return thing
        log.info("no description for %s", type(view).__name__)
        return ""

    def focus_moved(self, backwards: bool = False) -> None:
        view = self.window.firstResponder()
        registered = self._registered(view) if view is not None else None
        known = registered is not None and (key(registered) in self.views or registered == self.table)
        if not known and self.last_focus and getattr(self, "order", None):
            # Tab left the focus nowhere (on the window itself): go on to the next control, as
            # Windows does.
            keys = [key(v) for v in self.order]
            if self.last_focus in keys:
                i = keys.index(self.last_focus)
                target = self.order[(i + (-1 if backwards else 1)) % len(self.order)]
                self.window.makeFirstResponder_(target)
                view = registered = target
        focus_key = key(registered) if registered is not None else 0
        if focus_key == self.last_focus:
            return
        self.last_focus = focus_key
        text = self.describe(view)
        if text:
            _say(text)

    def show(self) -> None:
        if not _state["windows"]:
            _state["previous_app"] = AppKit.NSWorkspace.sharedWorkspace().frontmostApplication()
        _state["windows"].append(self)
        _install_monitor()
        self.window.center()
        bring_to_front(self.window)
        from PyObjCTools import AppHelper
        app = AppKit.NSApplication.sharedApplication()
        AppHelper.callLater(0.5, lambda: log.info("dialog %s: key window %s, active %s, first responder %s",
                                                  self.title, app.keyWindow() == self.window, app.isActive(),
                                                  type(self.window.firstResponder()).__name__))
        first = self.table if self.table is not None else self._first_control()
        if first is not None:
            self.window.makeFirstResponder_(first)
        self.last_focus = key(first) if first is not None else None
        intro = f"{self.window_title()} {_('dialog')}"
        _say(f"{intro} {self.describe(first)}" if first is not None else intro)

    def _first_control(self):
        for sub in self.panel_view.subviews() if self.panel_view is not None else []:
            if key(sub) in self.views and sub.canBecomeKeyView():
                return sub
        return None


def bring_to_front(window=None) -> None:
    """NVDA (no Dock icon) comes to the front with its window, taking the keyboard. macOS 14 and later
    want NSApp.activate; older ones activateIgnoringOtherApps."""
    app = AppKit.NSApplication.sharedApplication()
    if window is not None:
        window.makeKeyAndOrderFront_(None)
        window.orderFrontRegardless()
    try:
        app.activate()
    except AttributeError:
        pass
    app.activateIgnoringOtherApps_(True)
    AppKit.NSRunningApplication.currentApplication().activateWithOptions_(
        AppKit.NSApplicationActivateIgnoringOtherApps | AppKit.NSApplicationActivateAllWindows)
    if window is not None:
        window.makeKeyWindow()


def _key_window_dialog() -> Optional[Dialog]:
    key = AppKit.NSApplication.sharedApplication().keyWindow()
    for dialog in _state["windows"]:
        if dialog.window == key:
            return dialog
    return None


def _install_monitor() -> None:
    """Control+Tab changes category; after each key the control with the focus is spoken."""
    if _state["monitor"] is not None:
        return

    def handler(event):
        dialog = _key_window_dialog()
        log.info("key %s in NVDA's window (dialog %s)", event.keyCode(), dialog.title if dialog else None)
        if dialog is None:
            return event
        if event.keyCode() == KEY_TAB and event.modifierFlags() & AppKit.NSEventModifierFlagControl:
            dialog.change_category(-1 if event.modifierFlags() & AppKit.NSEventModifierFlagShift else 1)
            return None
        from PyObjCTools import AppHelper
        backwards = bool(event.modifierFlags() & AppKit.NSEventModifierFlagShift)
        AppHelper.callLater(0.02, lambda: dialog.focus_moved(backwards))
        return event
    _state["monitor"] = AppKit.NSEvent.addLocalMonitorForEventsMatchingMask_handler_(AppKit.NSEventMaskKeyDown, handler)


def own_window_active() -> bool:
    """True while one of NVDA's own windows has the keyboard (NVDA must not ask the Accessibility API
    about itself then)."""
    return any(d.window.isKeyWindow() for d in _state["windows"])


# The dialogs --------------------------------------------------------------------------------------
def open_settings(reader: Any, category: int = 0) -> Dialog:
    from .settings import panels
    _state["say"] = reader.say
    for dialog in _state["windows"]:
        if getattr(dialog, "kind", "") == "settings":
            dialog.change_category(category - dialog.cat)
            bring_to_front(dialog.window)
            return dialog
    # NVDA's title: "NVDA Settings: Speech (normal configuration)" (MultiCategorySettingsDialog).
    dialog = Dialog(_("NVDA Settings"), panels(reader), category,
                    title_format=_("NVDA Settings").replace("{", "{{").replace("}", "}}") + ": {category} (" +
                    _("normal configuration").replace("{", "{{").replace("}", "}}") + ")")
    dialog.kind = "settings"
    dialog.show()
    return dialog


def open_synthesizer(reader: Any) -> Dialog:
    """NVDA+Control+S: Select Synthesizer; the choice applies on OK, as NVDA's."""
    from . import synth as synths
    _state["say"] = reader.say
    chosen = {"value": reader.conf["speech"]["synth"]}
    combo = Combo("&Synthesizer:", lambda: chosen["value"], lambda v: chosen.__setitem__("value", v),
                  list(synths.SYNTHS), lambda v: synths.NAMES[v])

    def ok():
        if chosen["value"] != reader.conf["speech"]["synth"]:
            reader.set_speech_setting("synth", chosen["value"])
    dialog = Dialog(_("Select Synthesizer"), [Panel("Select Synthesizer", lambda: [combo])], buttons=("OK", "Cancel"),
                    on_ok=ok)
    dialog.kind = "synthesizer"
    dialog.show()
    return dialog


def open_dialog(reader: Any, title: str, controls: list, on_ok: Callable[[], None]) -> Dialog:
    """A small NVDA dialog: its controls, OK and Cancel (the Exit NVDA dialog)."""
    _state["say"] = reader.say
    dialog = Dialog(title, [Panel(title, lambda: list(controls))], buttons=("OK", "Cancel"), on_ok=on_ok)
    dialog.kind = title
    dialog.show()
    return dialog


class NVDAMenuTarget(NSObject):
    def itemChosen_(self, item):
        run = self.actions.get(item.tag())
        if run is not None:
            from PyObjCTools import AppHelper
            AppHelper.callAfter(run)

    def menu_willHighlightItem_(self, menu, item):
        if item is None:
            return
        items = [i for i in menu.itemArray() if not i.isSeparatorItem()]
        text = str(item.title())
        if item.hasSubmenu():
            text += " " + _("submenu")
        try:
            pos = [i for i in items].index(item)
            text += " " + _("{number} of {total}").format(number=pos + 1, total=len(items))
        except ValueError:
            pass
        _say(text)

    def highlightFirst_(self, _sender):
        """As a Windows menu, the first item is highlighted when the menu opens."""
        from .keyboard import post_key
        post_key("downArrow")

    def menuDidClose_(self, menu):
        if menu == self.root:
            previous = self.previous
            if previous is not None and not _state["windows"]:
                previous.activateWithOptions_(0)


_menu_target = None


def open_menu(reader: Any, tree: list) -> None:
    """NVDA+N: the NVDA menu as a real menu at the mouse pointer; NVDA speaks each item as it is
    highlighted."""
    from .settings import Sub
    global _menu_target
    _state["say"] = reader.say
    target = NVDAMenuTarget.alloc().init()
    target.actions = {}
    _menu_target = target

    def build(items, title="NVDA"):
        menu = AppKit.NSMenu.alloc().initWithTitle_(title)
        menu.setAutoenablesItems_(False)
        menu.setDelegate_(target)
        for entry in items:
            label = plain(_(entry.label))
            item = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(label, None, "")
            if isinstance(entry, Sub):
                item.setSubmenu_(build(entry.items, label))
            else:
                tag = len(target.actions) + 1
                target.actions[tag] = entry.run
                item.setTag_(tag)
                item.setTarget_(target)
                item.setAction_("itemChosen:")
            menu.addItem_(item)
        return menu
    root = build(tree)
    target.root = root
    target.previous = AppKit.NSWorkspace.sharedWorkspace().frontmostApplication()
    bring_to_front()
    _say(f"NVDA {_('menu')}")
    target.performSelector_withObject_afterDelay_inModes_("highlightFirst:", None, 0.2, [AppKit.NSRunLoopCommonModes])
    # Near the top left of the screen, away from the mouse pointer: an item under the pointer would be
    # highlighted as the pointer moves.
    point = AppKit.NSEvent.mouseLocation()
    size = root.size()
    screen = AppKit.NSScreen.mainScreen().frame()
    x, y = 40, screen.size.height - 60
    if x <= point.x <= x + size.width and y - size.height <= point.y <= y:
        x = screen.size.width - size.width - 40
    root.popUpMenuPositioningItem_atLocation_inView_(None, (x, y), None)


# Windows that NVDA drives itself ----------------------------------------------------------------
# macOS does not always let a background app's window take the keyboard (newer versions refuse to
# activate an app the user did not click). So NVDA's dialogs and menu are driven by NVDA's own key
# handling, like the rest of NVDA, and the window on screen follows: it shows the same controls, the
# focused one highlighted, and still works with the mouse.
class Mirror:
    """A dialog window that follows a settings.SettingsDialog driven by NVDA's keys."""

    def __init__(self, modal, title: str, title_format: Optional[str] = None, buttons=("OK", "Cancel", "Apply"),
                 on_ok: Callable[[], None] = lambda: None, on_cancel: Callable[[], None] = lambda: None):
        self.dialog = Dialog(title, modal.panels, max(0, modal.cat), buttons=buttons, on_ok=on_ok,
                             on_cancel=on_cancel, title_format=title_format)
        self.dialog.kind = "mirror"
        window = self.dialog.window
        window.center()
        window.orderFrontRegardless()
        self.sync(modal)

    def _view_of(self, control):
        for k, thing in self.dialog.views.items():
            if thing is control:
                return self.dialog.view_objs.get(k)
        return None

    def sync(self, modal) -> None:
        d = self.dialog
        try:
            if modal.cat != d.cat:
                d.show_panel(modal.cat)
            if d.table is not None:
                d.table.selectRowIndexes_byExtendingSelection_(AppKit.NSIndexSet.indexSetWithIndex_(modal.cat), False)
                d.table.scrollRowToVisible_(modal.cat)
            for control in d.panels[d.cat].controls:      # values changed by NVDA's keys
                view = self._view_of(control)
                if view is None:
                    continue
                if isinstance(control, CheckBox):
                    view.setState_(1 if control.get() else 0)
                elif isinstance(control, Combo):
                    d._sync(control, view)
                elif isinstance(control, Slider):
                    view.setDoubleValue_(float(control.get() or 0))
                elif isinstance(control, (Edit, Text)):
                    view.setStringValue_(str(control.get() or ""))
            target = d.table if modal.pos < 0 else self._view_of(modal.controls[modal.pos])
            if target is not None:
                d.window.makeFirstResponder_(target)      # the focus ring shows where NVDA is
                target.scrollRectToVisible_(target.bounds())
        except Exception:
            log.debug("mirror sync", exc_info=True)

    def close(self) -> None:
        self.dialog.done = True
        self.dialog.window.orderOut_(None)


class MenuMirror:
    """The NVDA menu on screen, following settings.NVDAMenu driven by NVDA's keys."""

    def __init__(self, menu):
        self.window = NVDAPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            AppKit.NSMakeRect(0, 0, 320, 300), AppKit.NSWindowStyleMaskTitled | AppKit.NSWindowStyleMaskNonactivatingPanel,
            AppKit.NSBackingStoreBuffered, False)
        self.window.setTitle_("NVDA")
        self.window.setLevel_(AppKit.NSPopUpMenuWindowLevel)
        self.window.setReleasedWhenClosed_(False)
        scroll = AppKit.NSScrollView.alloc().initWithFrame_(self.window.contentView().bounds())
        self.table = AppKit.NSTableView.alloc().initWithFrame_(scroll.bounds())
        column = AppKit.NSTableColumn.alloc().initWithIdentifier_("item")
        column.setWidth_(300)
        column.setEditable_(False)
        self.table.addTableColumn_(column)
        self.table.setHeaderView_(None)
        self.source = NVDAMenuSource.alloc().init()
        self.source.titles = []
        self.table.setDataSource_(self.source)
        scroll.setDocumentView_(self.table)
        self.window.contentView().addSubview_(scroll)
        screen = AppKit.NSScreen.mainScreen().frame()
        self.window.setFrameTopLeftPoint_((40, screen.size.height - 40))
        self.window.orderFrontRegardless()
        self.sync(menu)

    def sync(self, menu) -> None:
        from .settings import Sub
        try:
            titles = []
            for item in menu.items:
                title = plain(_(item.label))
                titles.append(f"{title}  ▸" if isinstance(item, Sub) else title)
            self.source.titles = titles
            self.table.reloadData()
            self.table.selectRowIndexes_byExtendingSelection_(AppKit.NSIndexSet.indexSetWithIndex_(menu.pos), False)
            self.table.scrollRowToVisible_(menu.pos)
            self.window.setTitle_(" › ".join(["NVDA"] + [plain(_(s.label)) for s in getattr(menu, "path", [])]))
        except Exception:
            log.debug("menu mirror sync", exc_info=True)

    def close(self) -> None:
        self.window.orderOut_(None)


class NVDAMenuSource(NSObject):
    def numberOfRowsInTableView_(self, table):
        return len(self.titles)

    def tableView_objectValueForTableColumn_row_(self, table, column, row):
        return self.titles[row]
