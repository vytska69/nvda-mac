# Plan

Done: focus tracking, object speech in NVDA's words, NVDA's translations (65 languages) and symbol
and character dictionaries, browse mode (arrows, quick navigation, inline links on one line, tables,
elements list, find, say all), focus mode, caret reading in edit fields, typed characters and
words, capital pitch, character descriptions, object navigation, mouse tracking, announcements and
live regions, the NVDA menu with settings, eSpeak NG, braille through BRLTTY, NVDA global plugins,
an app bundle, the review cursor, OCR (Vision), speech dictionaries, emoji names (CLDR), the
Add-on Store, app modules, configuration profiles, gestures.ini, review modes (object, document,
screen), formatting, clipboard and battery reports, input help, sleep mode, braille keys and routing,
bulk attribute reads, NV Speech Player, liblouis braille tables, the add-on API's NVDAObjects, controlTypes, events and overlays, braille input, speech and braille viewers, add-on updates, browse mode following page changes, table headers, the input gestures dialog.

Next, roughly in order:

1. **Test with real apps and fix.** Safari, Chrome, Finder, System Settings, Mail, TextEdit,
   Terminal. Expect role and attribute differences between WebKit and Chromium.
2. **Browse mode.** Row and column headers when moving in tables; rebuilding only the changed part
   of the page (now the whole page is rebuilt, keeping the caret); NVDA's
   "screen layout" option; landmarks and regions in the elements list with nesting.
3. **Speech.** Synthesiser choice in the menu, rate boost, say all by sentence.
4. **Braille.** NVDA's own
   display drivers for displays BRLTTY lacks.
5. **Settings dialogs** as real windows (the spoken menu and input gestures work now).
6. **Add-ons**: textInfos, add-on updates, a wx stand-in for simple dialogs.

Not ported yet, largest first: NVDA Remote Access (control of another computer through
nvdaremote servers); the magnifier (macOS Zoom does this: Option+Command+8); math (MathCAT);
document formatting toggles and their settings (font, colour, alignment, spelling errors, ...);
settings dialogs as windows and the Python console; editing speech dictionaries and symbols from
inside NVDA (the files work); audio ducking and sound split. Windows-only parts (UIA, IA2, MSAA,
Office object models, touch screens, Windows OCR settings) have macOS equivalents or no meaning here.

Known limits of macOS: some of what VoiceOver uses is undocumented; a few apps expose their elements
only to VoiceOver; `AXEnhancedUserInterface` changes window animations in some apps.
