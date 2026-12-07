# Plan

Done in 0.2: focus tracking, object speech in NVDA's words, NVDA's translations (65 languages) and
symbol dictionaries, browse mode with arrows and quick navigation, focus mode, caret reading in edit
fields, typed character echo, say all, object navigation, settings file.

Next, roughly in order:

1. **Test with real apps and fix.** Safari, Chrome, Finder, System Settings, Mail, TextEdit,
   Terminal. Expect role and attribute differences between WebKit and Chromium.
2. **Browse mode, closer to NVDA.** Inline text and links on one line (NVDA joins them); tables
   (Control+Option+arrows through cells, row and column headers); the elements list (NVDA+F7);
   find (NVDA+Control+F); updating the buffer when the page changes instead of rebuilding it;
   speed on big pages (one bulk read of the tree instead of an attribute call per node).
3. **Speech.** eSpeak NG (NVDA's default synthesiser), capital pitch, character descriptions
   (`characterDescriptions.dic`, NVDA's phonetic letters), a speech dictionary, speak typed words.
4. **Settings dialog** (NVDA's, in wxPython or AppKit), and a menu bar item.
5. **Braille.** liblouis tables and display drivers over USB and Bluetooth (IOKit / HID).
6. **Review cursor**, **mouse tracking**, **notifications** (`AXAnnouncementRequested`, live regions).
7. **Add-ons**: NVDA's add-on API where it does not depend on Windows.
8. **An app bundle** with its own permissions, started at login.

Known limits of macOS: some of what VoiceOver uses is undocumented; a few apps expose their elements
only to VoiceOver; `AXEnhancedUserInterface` changes window animations in some apps.
