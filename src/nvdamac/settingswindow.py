"""NVDA's settings as a real window (NVDA's Settings dialog): each setting of the NVDA menu, and the
document formatting settings, as a labelled pop-up menu; a change applies at once, Save keeps it.
For sighted helpers and VoiceOver users; NVDA for Mac users have the same settings in NVDA+N."""
from __future__ import annotations

import logging
from typing import Callable

import objc
from Foundation import NSObject

log = logging.getLogger(__name__)


class NVDAMacSettingsTarget(NSObject):
    """Receives the pop-up menus' changes (an Objective-C class can be made only once)."""

    def initWithSettings_save_(self, settings, save):
        self = objc.super(NVDAMacSettingsTarget, self).init()
        if self is None:
            return None
        self.settings, self.save = settings, save
        return self

    def changed_(self, popup):
        setting = self.settings[popup.tag()]
        try:
            step = popup.indexOfSelectedItem() - setting.index
            setting.change(step)
        except Exception:
            log.exception("setting %s", setting.label)

    def saveClicked_(self, _sender):
        self.save()


class SettingsWindow:
    def __init__(self, items: list, formatting: list, save: Callable[[], None]):
        import AppKit
        from .i18n import _
        from .modes import Setting, _label
        AppKit.NSApplication.sharedApplication()
        self.settings = [i for i in items if isinstance(i, Setting)] + list(formatting)
        self.target = NVDAMacSettingsTarget.alloc().initWithSettings_save_(self.settings, save)
        row_h, width = 30, 620
        height = row_h * len(self.settings) + 70
        rect = AppKit.NSMakeRect(120, 120, width, min(height, 760))
        style = (AppKit.NSWindowStyleMaskTitled | AppKit.NSWindowStyleMaskClosable |
                 AppKit.NSWindowStyleMaskResizable)
        self.window = AppKit.NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            rect, style, AppKit.NSBackingStoreBuffered, False)
        self.window.setTitle_(_label("&Preferences") + " – NVDA")
        self.window.setReleasedWhenClosed_(False)
        doc = AppKit.NSView.alloc().initWithFrame_(AppKit.NSMakeRect(0, 0, width, height))
        y = height - row_h - 10
        for tag, setting in enumerate(self.settings):
            label = AppKit.NSTextField.labelWithString_(setting.label)
            label.setFrame_(AppKit.NSMakeRect(16, y + 4, 270, 22))
            popup = AppKit.NSPopUpButton.alloc().initWithFrame_pullsDown_(AppKit.NSMakeRect(290, y, 310, 26), False)
            for value in setting.values:
                try:
                    title = str(setting.names(value)) or "—"
                except Exception:
                    title = str(value)
                # Through the menu, so equal titles stay separate items and indexes match the values.
                popup.menu().addItemWithTitle_action_keyEquivalent_(title, None, "")
            popup.selectItemAtIndex_(setting.index)
            popup.setTag_(tag)
            popup.setTarget_(self.target)
            popup.setAction_("changed:")
            popup.setAccessibilityLabel_(setting.label)
            doc.addSubview_(label)
            doc.addSubview_(popup)
            y -= row_h
        save_button = AppKit.NSButton.buttonWithTitle_target_action_(_label("&Save configuration"),
                                                                     self.target, "saveClicked:")
        save_button.setFrame_(AppKit.NSMakeRect(16, 12, 220, 30))
        doc.addSubview_(save_button)
        scroll = AppKit.NSScrollView.alloc().initWithFrame_(self.window.contentView().bounds())
        scroll.setHasVerticalScroller_(True)
        scroll.setAutoresizingMask_(AppKit.NSViewWidthSizable | AppKit.NSViewHeightSizable)
        scroll.setDocumentView_(doc)
        self.window.contentView().addSubview_(scroll)
        self.window.makeKeyAndOrderFront_(None)
        AppKit.NSApp.activateIgnoringOtherApps_(True)

    def close(self) -> None:
        self.window.close()
