# NVDA for Mac

A port of [NVDA](https://github.com/nvaccess/nvda) to macOS: a screen reader that works like NVDA on
Windows. Web pages are read in browse mode with the arrow keys and NVDA's quick navigation keys,
edit fields read by character, word and line as the caret moves, and everything is spoken with
NVDA's own words in every language NVDA is translated into. It runs on the public macOS
Accessibility API (`AXUIElement`, `AXObserver`) and speaks with the system voices.

Status: **early (0.4)**. It runs and is tested off a Mac with fake elements and on macOS CI, but has
not yet been used with real apps; expect bugs, and please report them.

## Install and run

**Installer:** download the newest `.dmg` (or `.pkg`) from
[Releases](https://github.com/vytska69/nvda-mac/releases) — `arm64` for Apple silicon (M1 and
later), `x86_64` for Intel Macs. Open the .dmg and drag NVDA for Mac to Applications (or run the
.pkg). Everything is inside: Python, eSpeak NG with its voices, NV Speech Player, liblouis with
NVDA's braille tables; nothing else to install. The app is not notarised by Apple: the first time,
Control-click it in Applications and choose Open.

macOS lets only you give a screen reader its permissions (no app can give them to itself). On the
first start NVDA for Mac turns VoiceOver on, opens System Settings at Accessibility and says what to
do: turn on NVDA for Mac there, and NVDA starts and turns VoiceOver off again. Then it asks for
Input Monitoring (the keyboard) the same way; by then NVDA itself reads System Settings. Screen
Recording is asked for only when you first use OCR (NVDA+R) or the magnifier. NVDA for Mac does not
use Photos, contacts or other personal data: refuse any such request. Its log is
`~/Library/Logs/nvda-mac.log`.

From source:

macOS 13 or later and Python 3.10 or later.

```sh
git clone https://github.com/vytska69/nvda-mac && cd nvda-mac
python3 -m pip install -e .
nvdamac                       # or: python3 -m nvdamac
```

Better, build the app and start that, so the permissions belong to it rather than to Terminal (and
it can go in Login Items):

```sh
tools/make_app.sh          # dist/NVDA for Mac.app; log in ~/Library/Logs/nvda-mac.log
open "dist/NVDA for Mac.app"
```

The first time, macOS asks for permissions. In System Settings > Privacy & Security, allow the app
you start it from (Terminal, iTerm, ...) under **Accessibility** and **Input Monitoring**, then start
it again. Turn VoiceOver off first (Command+F5): the NVDA key is the same as VoiceOver's.

Options (saved in `~/Library/Application Support/nvda-mac/nvda.json`):

| Option | |
|---|---|
| `--language lt` | NVDA's language: any of `nvdamac --list-languages`; `auto` follows macOS |
| `--synth espeak` | eSpeak NG, NVDA's default synthesiser (`brew install espeak-ng`); `system` for the macOS voices |
| `--voice lt-LT` | a voice, by language or by identifier from `nvdamac --list-voices` |
| `--rate 0.5` | speech rate, 0.0 to 1.0 |
| `--symbol-level some` | punctuation: none, some, most, all |
| `--no-speech` | print what would be spoken instead of speaking |
| `-v` | log to the terminal |

## Keys

NVDA is **Caps Lock** (held, as in VoiceOver and NVDA's laptop layout; twice quickly toggles caps
lock) or **Control+Option**. Caps Lock is remapped to F18 with macOS's `hidutil` only while NVDA for
Mac runs, and put back when it stops. F18 is not a key you need on your keyboard: it is only the
name macOS gives Caps Lock inside, so NVDA can tell when Caps Lock is held. So Caps Lock+D is the Dock and Caps Lock+Shift+D the desktop.

The NVDA key is **Control+Option**. Browse mode needs no NVDA key: it is the arrows, as on Windows.

### Browse mode (web pages in Safari, Chrome, Edge, Firefox, Electron apps)

| Key | |
|---|---|
| Down / Up arrow | next / previous line |
| Right / Left arrow | next / previous character |
| Option+Right / Left (or Control+) | next / previous word |
| Command+Up / Down | top / bottom of the page |
| Home / End, Command+Left / Right | start / end of the line |
| Page Down / Up | 10 lines down / up |
| Enter, Space | activate (links, buttons); on an edit field, focus mode |
| H, Shift+H | next / previous heading; **1**-**6** headings at that level |
| K, U, V | link, unvisited link, visited link |
| F, B, E | form field, button, edit field |
| C, X, R | combo box, check box, radio button |
| T, L, I | table, list, list item |
| G, D, Q, S, M, O | graphic, landmark, block quote, separator, frame, embedded object |
| Tab | moves focus as usual; landing on an edit field switches to focus mode |
| Escape | back to browse mode from focus mode |
| NVDA+Space | browse / focus mode |
| NVDA+F5 | re-read the page |
| NVDA+F7 | elements list: Up/Down, Tab for the type (links, headings, form fields, buttons, landmarks), a letter jumps, Enter goes there, Shift+Enter activates, Escape |
| NVDA+Command+F | find; NVDA+F3 / NVDA+Shift+F3 find next / previous |
| NVDA+Command+arrows | table: next / previous cell in a row or column |

Shift with any quick navigation key goes backwards. A page that finishes loading is read from the
top (say all), as NVDA does.

Math (MathML in Safari, Chrome and other browsers) is read as words, as NVDA reads it with
MathCAT: "x squared plus 1 over 2", "fraction, a plus b over c, end fraction"; Enter on a formula
opens it part by part to read with the arrows.

Also in browse mode, as NVDA: N / P (text after a block of links, text paragraph), Option+Up/Down
(paragraphs), comma / Shift+comma (past the end / to the start of a list, table or landmark),
Shift+arrows, Shift+Option+arrows, Shift+Home/End and Command+A select, Command+C copies;
NVDA+Shift+Space turns single letter navigation off and on.

### Everywhere

| Key | |
|---|---|
| Control | stop speech |
| NVDA+Down arrow, NVDA+A | say all |
| NVDA+Up arrow | current line |
| NVDA+Tab | current focus |
| NVDA+T | window title |
| NVDA+F12 | time; twice: date |
| NVDA+F | formatting at the caret; twice: shown as a document |
| NVDA+C | clipboard text |
| NVDA+Shift+B | battery |
| NVDA+1 | input help: keys are named, not run |
| NVDA+4 | speak command keys on / off |
| NVDA+Shift+Z / NVDA+Shift+S | sleep mode: NVDA ignores the app (on / off) |
| NVDA+S | speech on / off |
| NVDA+P | punctuation level |
| NVDA+2 | speak typed characters on / off |
| NVDA+3 | speak typed words on / off |
| NVDA+U / I / O | review cursor: previous / current / next line of the navigator object |
| NVDA+J / K / L | review cursor: previous / current / next word |
| NVDA+Comma / Period / Slash | review cursor: previous / current / next character; Period twice: its description ("Alfa") |
| NVDA+PageUp / PageDown | review mode: object, document, screen (flat review of the whole window) |
| NVDA+R | recognise text (OCR) in the navigator object or its window; read the result with the arrows, Escape closes |
| NVDA+M | mouse tracking on / off |
| NVDA+N | NVDA menu: settings (synthesizer, language, voice, rate, punctuation, typing echo, mouse tracking, say all on load, braille output table), View log, Speech viewer, Braille viewer, configuration profiles, installed add-ons, the Add-on Store, save, exit. Up/Down, Left/Right to change, Enter, Escape |
| NVDA+Shift+Up / Down | navigator object: parent / first child |
| NVDA+Shift+Left / Right | navigator object: previous / next |
| NVDA+Shift+O | report the navigator object |
| NVDA+Backspace | navigator to focus |
| NVDA+Enter | activate the navigator object |
| NVDA+Shift+M | open the Apple menu; Left/Right go through the app's menus, Escape closes. Twice: status menus |
| NVDA+Shift+E | status menus (Wi-Fi, battery, sound, clock, apps' menu extras) as a list; Enter opens one |
| NVDA+Shift+C | Control Center |
| NVDA+Shift+N | notifications: read as a document (opens Notification Center if none are showing) |
| NVDA+D | the Dock as a list (with badges and running apps); Enter opens one |
| NVDA+Shift+D | the desktop: Finder's desktop icons, arrows go through them |
| NVDA+S | speech mode: talk, beeps, off |
| NVDA+X | repeat the last thing spoken; twice: copy it |
| NVDA+F2 | pass the next key through to the app |
| NVDA+Shift+S | the selected text |
| NVDA+Shift+End | status line; twice spelled, three times copied |
| NVDA+Shift+K | link destination; twice: shown as a document |
| NVDA+B | read the whole window |
| NVDA+[ / NVDA+] | left / right click at the mouse |
| NVDA+Command+M / N | mouse to the navigator object / navigator object to the mouse |
| NVDA+Home / End, NVDA+Command+Home / End | review cursor: start / end of line, top / bottom |
| NVDA+Shift+A | say all from the review cursor |
| NVDA+F9 / F10 | review cursor: mark start / copy to the clipboard |
| NVDA+Command+Shift+Left / Right, Up / Down | synth settings ring: setting, then change it (rate, voice) |
| NVDA+5 / 6 / 7 | dynamic content changes, caret moves review cursor, focus moves navigator object: on / off |
| NVDA+Escape | screen curtain: the screen black, for privacy |
| NVDA+Command+Space | actions of the object, apps' own custom actions included (VoiceOver's VO+Command+Space) |
| NVDA+Command+Z | Python console (spoken): type, Enter runs; focus, nav, reader are there |
| NVDA+Shift+F1 | the app's name for app modules, and the add-on app modules loaded |
| NVDA+Shift+Delete | location and size of the navigator object |
| NVDA+Shift+R | revert to the saved configuration |
| NVDA+Shift+U | progress bars: off, speak, beep, speak and beep |
| NVDA+Shift+F | CLDR characters (emoji names) on / off |
| NVDA+Shift+J | delayed character descriptions on / off |
| NVDA+Shift+G | mouse audio coordinates on / off |
| NVDA+Shift+W | magnifier on / off (full screen, follows focus, mouse and navigator object) |
| NVDA+Shift+= / NVDA+Shift+- | zoom in / out |
| NVDA+Shift+I | magnifier colour filter: normal, greyscale, inverted |
| NVDA+Shift+L | whole-screen overview (and back) |
| NVDA+Shift+Y | what the magnifier follows: all, focus, mouse, navigator object |
| NVDA+F11 | Remote Access: send the keyboard to the other computer / back |
| NVDA+Command+[ / ] | lock / unlock the left / right mouse button (drag and drop) |
| NVDA+Shift+Backspace | move the focus to the navigator object |
| NVDA+Shift+T | braille tethered to focus, review, or automatically |
| NVDA+Command+S | sound split: off, left, right |
| NVDA+Command+C | save the configuration |
| NVDA+Command+F3 | reload add-ons |
| NVDA+F1 | developer info for the navigator object (in the log and as a document) |
| NVDA+Q | quit |

In edit fields the arrows read as the caret moves: characters, words with Option, lines with
Up/Down; selections are spoken, and typed characters and words are echoed. Capitals are spoken at a
higher pitch. With the mouse, what is under the pointer is read. Announcements apps make
(`AXAnnouncementRequested`) and live regions on web pages are read as they come.

### macOS's own places

The menu bar, status menus, Control Center, Notification Center, the Dock and Spotlight are separate
system processes, never the app in front. NVDA for Mac follows them all the time, so macOS's own
keys speak too: Control+F2 (menu bar), Control+F3 (Dock), Control+F8 (status menus), Command+Space
(Spotlight), Fn+N (Notification Center), Command+Tab. New notifications are read as they appear, as
NVDA reads Windows notifications. While a menu is open the arrows go to the menu, even over a page in
browse mode. (macOS needs "Keyboard navigation" on in System Settings › Keyboard for Tab to reach
every control.)

### Apps that show nothing to screen readers

Apps in any language (Swift, SwiftUI, Objective-C, Catalyst, Qt, Java, Electron, Flutter) reach
screen readers through the same macOS accessibility API VoiceOver reads, and NVDA for Mac reads that
API too, custom actions included; Chromium and Electron apps are told to expose everything, as
VoiceOver does. A window that exposes
nothing (games, apps that draw everything themselves) is announced and read with OCR: arrows read
it, Enter clicks the word under the cursor, as NVDA's OCR result. Unlabeled buttons are read from the
text in their picture. Terminals read new output as it arrives. A frozen app cannot freeze speech:
accessibility calls give up after 1.5 seconds.

Browse mode follows pages that change while you read (new messages, loaded results): it is
updated in the background and the cursor stays on the same text. NVDA+F5 refreshes it by hand.

Emoji and other Unicode symbols are read by name in every language, from the Unicode Consortium's
CLDR data as NVDA does (nvaccess/nvda-cldr).

### NVDA's other settings and sounds

NVDA+N › Speech, Keyboard, Mouse, Browse Mode, Object Presentation and Review Cursor hold the rest of
NVDA's settings: say "cap" before capitals, beep for capitals, capital pitch, automatic language
switching, typing interrupts, beep for lowercase with caps lock, the mouse text unit and role on
entering, browse mode's line length (100) and lines per page (25), automatic focus mode, layout
tables, tooltips, notifications, shortcut keys, position information, descriptions, background
progress bars, simple review mode and what the review cursor follows. NVDA's own sounds play as in
NVDA: start and exit, focus and browse mode (instead of the words, NVDA's default), screen curtain,
and Remote Access. Visual Highlight draws NVDA's frames around the focus, the navigator object and
the browse cursor. Check for update looks at the newest release. On the first start a short welcome
explains the NVDA key.

### Every other NVDA command

Every command of NVDA's that means something on a Mac is there, also those NVDA leaves without a key:
each document formatting toggle (font, size, attributes, colours, alignment, spelling errors, line
numbers and indentation, pages, tables, headers, cell coordinates, links, link type, graphics,
comments, lists, headings, groupings, block quotes, landmarks, articles, frames, clickable, figures),
automatic language switching (text marked as another language is read with its voice), Unicode
normalization, simple review mode, object navigation in reading order, caret / focus / review
locations, the shortcut key of the focus, mouse scrolling, the synth ring's first / last value and
large steps, sentences, a table's first / last row and column and reading a row or column, layout
tables, screen layout, long descriptions and details, expanding and collapsing, the review cursor's
page, selection ends, symbol and start mark, the log mark, profile triggers on / off, the active
profile, OCR language and automatic refresh, braille cursor, auto scroll and its rate, speak on
routing and braille modifier keys (the next braille cell typed with Shift, Control, Option, Command
or NVDA), the magnifier's edges, follow toggles and moving the mouse to the view, Remote Access mute,
copy link and Control+Alt+Delete. NVDA+N › Input gestures binds any of them to a key.

### Synthesisers

NVDA+N › Synthesizer (or `--synth`): the macOS voices, **eSpeak NG** (`brew install espeak-ng`,
NVDA's default) or **NV Speech Player**, NV Access's Klatt formant synthesiser
(nvaccess/NVSpeechPlayer, voices Adam, Benjamin, Caleb, David). NV Speech Player uses eSpeak NG for
the phonemes, so it needs eSpeak NG too; its C++ engine is built when the app is made, or on first use
(needs the Xcode command line tools).

### Speech dictionaries and symbols

NVDA+N › Speech dictionaries and Punctuation/symbol pronunciation edit them from inside NVDA
(spoken: Up/Down, Enter to add or change, Delete, Left/Right for a symbol's level); NVDA+N ›
Document formatting chooses what is reported (headings, links, lists, tables, landmarks, graphics,
font, colours, spelling errors).


NVDA's format and file: `~/Library/Application Support/nvda-mac/speechDicts/default.dic`, one entry
per line, `pattern<TAB>replacement<TAB>case sensitive (0/1)<TAB>type` (0 anywhere, 1 regular
expression, 2 whole word, 3 part of word, 4 start of word, 5 end of word). An NVDA user's
`default.dic` can be copied over as it is.

### OCR

NVDA+R recognises text with Apple's Vision framework (NVDA's Windows OCR and the nvda-ocr add-on).
macOS asks for **Screen Recording** permission the first time.

### Braille

Braille goes through [BRLTTY](https://brltty.app), which drives the displays on macOS: with BRLTTY
running (`libbrlapi`), NVDA for Mac shows what it says on the display. The display's panning keys
scroll long messages, the line keys move the review cursor by line, top / bottom go to the start and
end, and routing keys move the caret (or click) at that cell.

With liblouis (`brew install liblouis`) the text is translated as NVDA does, with any of NVDA's 222
braille tables, contracted or not (NVDA+N › Output table; "Automatic" picks the table NVDA uses for
the language, e.g. Lithuanian 6 dot, Unified English Braille grade 1). Routing keys follow the
contractions back to the right character.

Braille input: type on the display's braille keys and the text goes to the focused app, translated
back with the input table (NVDA+N › Input table). Uncontracted tables type each cell at once;
contracted ones type the word on Space. Dot 7 erases, dot 8 is Enter.

### Remote Access

NVDA's Remote Access, compatible with NVDA on Windows and the nvdaremote.com relay: NVDA+N › Remote
Access, choose the mode (control another computer, be controlled, or host a relay on this Mac),
the host and the key, Enter connects. While controlling, NVDA+F11 sends the keyboard to the other
computer (Caps Lock / Control+Option become its NVDA key) and back; its speech, tones, braille and
clipboard come here. NVDA+Shift+Command+C sends the clipboard.

### Settings window and sound split

NVDA+N › Preferences opens the settings as a real window (pop-up menus, Save), for a sighted helper
or a VoiceOver user; NVDA for Mac users have the same settings in NVDA+N. Sound split mode puts NV
Speech Player's speech on the left or the right, as NVDA's sound split.

### Configuration profiles and gestures

Settings live in `~/Library/Application Support/nvda-mac/nvda.json`. NVDA+N › Configuration
profiles creates a profile for the current app; it switches on when that app becomes active and
only stores what differs from the normal configuration (`profiles/<name>.json`).

Keys can be remapped with NVDA+N › Input gestures (Up/Down to a command, Enter, then press the new
key; Delete removes its keys) or by hand in `gestures.ini` (NVDA's format) next to it:

```ini
[commands]
say_all = kb:NVDA+shift+a
report_battery = kb:NVDA+b, kb:NVDA+shift+b
```

### Add-ons

NVDA global plugins go in `~/Library/Application Support/nvda-mac/addons/<name>/globalPlugins/`. The
parts of NVDA's add-on API that do not depend on Windows are there (`globalPluginHandler`, `ui`,
`api`, `speech`, `scriptHandler.script`, `addonHandler`), so a plugin like this runs unchanged:

```python
import globalPluginHandler, ui

class GlobalPlugin(globalPluginHandler.GlobalPlugin):
    __gestures = {"kb:NVDA+shift+h": "hello"}

    def script_hello(self, gesture):
        ui.message("Hello")
```

App modules go in `.../addons/<name>/appModules/<app>.py`, named after the app's executable in
lower case (`safari.py`, `mail.py`); their gestures work only in that app.

Also there: `controlTypes` (NVDA's Role and State, with their translated names), `NVDAObjects`
(name, role, value, description, states, location, parent, children, next, previous, setFocus,
doAction), `event_gainFocus` / `event_valueChange` / `event_appModule_gainFocus` with `nextHandler`,
`chooseNVDAObjectOverlayClasses` with overlay scripts, `api.getFocusObject` / `getForegroundObject` /
`copyToClip`, `ui.browseableMessage`, `tones.beep`, `scriptHandler.getLastScriptRepeatCount`,
`keyboardHandler`, `logHandler`, `config.conf`. Add-ons that use `wx` (NVDA's GUI) or Windows APIs
do not run.

### Add-on Store

The NVDA menu opens NVDA's Add-on Store (addonStore.nvaccess.org): Up/Down through the add-ons,
Space reads the description, Enter downloads, checks and installs one; each add-on says whether it is
available, installed or has an update. In the installed add-ons, D disables or enables one, U updates
every add-on the store has a newer version of, Delete removes one. Most add-ons are written for
Windows; those that use only NVDA's portable API work.

## How it maps onto NVDA

NVDA is Python, but its bottom layer is Windows (IAccessible2, UIA, MSAA, Win32 hooks,
`nvdaHelper`). Here that layer is written for macOS; NVDA's messages, translations and symbol
dictionaries are used unchanged.

| NVDA | NVDA for Mac |
|---|---|
| `IAccessibleHandler`, UIA | `ax.py` (`AXUIElement`) |
| `winEventHooks`, `eventHandler` | `macos.py` (`AXObserver`, NSWorkspace) |
| `speech.getObjectSpeech`, `controlTypes` | `presentation.py` |
| `browseMode`, `virtualBuffers` | `browsemode.py` (the page's AX tree as lines) |
| `editableText` | `textreview.py` |
| `characterProcessing`, `symbols.dic` | `symbols.py` |
| `languageHandler`, `locale/*/nvda.po` | `i18n.py`, `locale/*/messages.json` |
| `api`, `globalCommands` | `core.py` |
| `keyboardHandler` | `keyboard.py` (`CGEventTap`) |
| `synthDrivers` | `speech.py` (AVSpeechSynthesizer), `espeak.py` (eSpeak NG) |
| `braille` | `braille.py` (BRLTTY's BrlAPI) |
| `addonHandler`, `globalPluginHandler` | `addons.py` |
| elements list, find, NVDA menu, settings | `modes.py` (spoken, no dialogs) |
| `review` (review cursor) | `review.py` |
| `speechDictHandler` | `speechdict.py` |
| `contentRecog` (OCR), nvda-ocr | `ocr.py` (Vision) |
| `addonStore`, nvaccess/addon-datastore | `addonstore.py` |
| nvaccess/nvda-cldr | `locale/*/cldr.dic`, `tools/import_cldr.py` |
| `config` | `config.py` |

Apps that hide their accessibility tree from assistive apps other than VoiceOver are asked for it
the documented ways: `AXEnhancedUserInterface` for Chromium-based apps and `AXManualAccessibility`
for Electron apps.

### Translations

`tools/import_nvda_locale.py` scans the source for the messages it speaks and copies their
translations, plus `symbols.dic` and `characterDescriptions.dic`, from an NVDA checkout:

```sh
git clone --depth 1 https://github.com/nvaccess/nvda ../nvda
python3 tools/import_nvda_locale.py ../nvda
# emoji and symbol names: nvda-cldr's locale map and CLDR's annotations
git clone --depth 1 https://github.com/nvaccess/nvda-cldr ../nvda-cldr
git clone --depth 1 --filter=blob:none --sparse https://github.com/unicode-org/cldr ../cldr
git -C ../cldr sparse-checkout set common/annotations common/annotationsDerived
python3 tools/import_cldr.py ../nvda-cldr ../cldr
```

Any new spoken message should be NVDA's own English message, so NVDA's translations apply to it.

## Development

```sh
python3 -m pip install -e '.[test]'
python3 -m pytest
```

The tests run on any OS (fake elements stand in for the Accessibility API). Plans and known gaps:
[docs/plan.md](docs/plan.md).

## Licence

GPL-2.0-or-later, as NVDA. The translations and dictionaries in `src/nvdamac/locale` come from NVDA
(copyright NV Access Limited and the NVDA translators).
