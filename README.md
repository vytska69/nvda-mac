# NVDA for Mac

A port of [NVDA](https://github.com/nvaccess/nvda) to macOS: a screen reader that works like NVDA on
Windows. Web pages are read in browse mode with the arrow keys and NVDA's quick navigation keys,
edit fields read by character, word and line as the caret moves, and everything is spoken with
NVDA's own words in every language NVDA is translated into. It runs on the public macOS
Accessibility API (`AXUIElement`, `AXObserver`) and speaks with the system voices.

Status: **early (0.12)**. Besides the unit tests, every build runs the real NVDA for Mac on a Mac in
CI and presses real keys: System Settings' pages and sidebar, NVDA's own Settings dialog, Select
Synthesizer dialog and menu, Finder, switching synthesizers. Expect bugs, and please report them.

## Install and run

**Installer:** download the newest `.dmg` (or `.pkg`) from
[Releases](https://github.com/vytska69/nvda-mac/releases) — `arm64` for Apple silicon (M1 and
later), `x86_64` for Intel Macs. Open the .dmg and drag NVDA for Mac to Applications (or run the
.pkg). Everything is inside: Python, eSpeak NG with its voices, NV Speech Player, liblouis with
NVDA's braille tables; nothing else to install. The app is not notarised by Apple: the first time,
Control-click it in Applications and choose Open.

macOS lets only you give a screen reader its permissions (no app, helper or administrator tool can
give them to itself). Before it starts NVDA for Mac asks for the two it cannot work without:
**Accessibility** (reading apps) and **Input Monitoring** (its keyboard commands). For each it opens
System Settings at the right page. Until both are allowed NVDA does not speak and takes nothing
over: not the keyboard, not Caps Lock. If VoiceOver is on, VoiceOver reads System Settings and says
what to turn on (with "Allow VoiceOver to be controlled with AppleScript" on in VoiceOver Utility);
if it is off, NVDA waits quietly. Then VoiceOver rests while NVDA runs, and comes back when NVDA quits if it was on
before. **Screen Recording** (OCR, the magnifier, unlabeled buttons) is asked for the first time you
use one of those.

Every new version is a new app to macOS, but System Settings shows one "NVDA for Mac": the switch you
turn on may belong to an older version. NVDA for Mac removes its older versions' entries itself, and
when macOS tells only a new process about a permission, it restarts itself instead of asking again.
If it still keeps asking, select NVDA for Mac in the list, press the minus button, then the plus
button and add it from Applications again. If it ever hangs while asking, this quits it from
Terminal: `killall "NVDA for Mac"`.

NVDA for Mac does not use Photos, contacts or other personal data: refuse any such request. Its log
is `~/Library/Logs/nvda-mac.log`.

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

NVDA for Mac has **NVDA's own keys**, as on Windows (NVDA's laptop layout, since Macs have no
numpad; Windows' Alt is Option). F6 / Shift+F6 move between the parts of a window as in Windows
apps: System Settings' sidebar and page, Finder's sidebar and files, Mail's mailboxes, list and
message (macOS has no such key, and Tab often stays inside one part). The NVDA key is **Caps Lock**, held (pressed twice quickly it
turns caps lock on or off, as in NVDA). So NVDA+Control+S is the synthesizer dialog, NVDA+Control+V
the voice settings, NVDA+N the menu, NVDA+T the title, NVDA+F12 the time, Control+Option+arrows move
in tables (NVDA's Control+Alt+arrows). If Caps Lock cannot be used, Control+Option is the NVDA key.

Caps Lock works as the NVDA key because macOS is asked (with its own `hidutil`, no administrator
rights) to call Caps Lock "F18" inside while NVDA for Mac runs; F18 is not a key you need on your
keyboard, and Caps Lock is Caps Lock again when NVDA stops.

Browse mode needs no NVDA key: it is the arrows, as on Windows.

### Browse mode (web pages in Safari, Chrome, Edge, Firefox, Electron apps)

| Key | Command |
|---|---|
| Down, Control+Down | next line |
| Up, Control+Up | previous line |
| Right | next char |
| Left | previous char |
| Control+Right, Option+Right | next word |
| Control+Left, Option+Left | previous word |
| Option+Down | next sentence |
| Option+Up | previous sentence |
| Control+Home, Command+Up | top |
| Control+End, Command+Down | bottom |
| Home, Command+Left | line start |
| End, Command+Right | line end |
| Page Down | page down |
| Page Up | page up |
| Comma | past container |
| Shift+Comma | container start |
| Shift+Right | select next char |
| Shift+Left | select previous char |
| Shift+Down | select next line |
| Shift+Up | select previous line |
| Control+Shift+Right, Option+Shift+Right | select next word |
| Control+Shift+Left, Option+Shift+Left | select previous word |
| Shift+End | select line end |
| Shift+Home | select line start |
| Control+A, Command+A | select all |
| Control+C, Command+C | copy |
| Control+Option+Down | table next row |
| Control+Option+Up | table previous row |
| Control+Option+Right | table next column |
| Control+Option+Left | table previous column |
| Control+Option+Page Up | first row |
| Control+Option+Page Down | last row |
| Control+Option+Home | first column |
| Control+Option+End | last column |
| NVDA+Control+Option+Right | say all row |
| NVDA+Control+Option+Down | say all column |
| NVDA+Control+Option+Left | speak row |
| NVDA+Control+Option+Up | speak column |
| Enter, Space | activate |
| Escape | stop |

Quick navigation, as NVDA: H (headings, 1-6 by level), K / U / V (links), F / B / E (form fields,
buttons, edit fields), C / X / R (combo boxes, check boxes, radio buttons), T / L / I (tables, lists,
list items), G / D / Q / S / M / O (graphics, landmarks, block quotes, separators, frames, embedded
objects), N / P (text after links, text paragraphs); Shift goes back. Tab moves the focus; landing
on an edit field switches to focus mode, Escape goes back. A page that finishes loading is read
from the top (say all), as NVDA does.

Math (MathML in Safari, Chrome and other browsers) is read as words, as NVDA reads it with
MathCAT: "x squared plus 1 over 2", "fraction, a plus b over c, end fraction"; Enter on a formula
opens it part by part to read with the arrows.

### Everywhere

| Key | Command |
|---|---|
| NVDA+1 | toggle input help |
| NVDA+Shift+Z | toggle sleep mode |
| NVDA+L | report current line |
| NVDA+[ | left mouse click |
| NVDA+] | right mouse click |
| NVDA+Control+[ | toggle left mouse button |
| NVDA+Control+] | toggle right mouse button |
| NVDA+Shift+S | report current selection |
| NVDA+F12 | report time |
| NVDA+Control+Shift+Up | increase synth setting |
| NVDA+Control+Shift+Down | decrease synth setting |
| NVDA+Control+Shift+Page Up | increase large synth setting |
| NVDA+Control+Shift+Page Down | decrease large synth setting |
| NVDA+Control+Shift+Right | next synth setting |
| NVDA+Control+Shift+Left | previous synth setting |
| NVDA+2 | toggle typed characters |
| NVDA+3 | toggle typed words |
| NVDA+4 | toggle command keys |
| NVDA+Option+K | toggle braille auto scroll |
| NVDA+Option+L | increase braille auto scroll rate |
| NVDA+Option+J | decrease braille auto scroll rate |
| NVDA+P | cycle symbol level |
| NVDA+Shift+M | move mouse to navigator |
| NVDA+Shift+N | move navigator to mouse |
| NVDA+Page Up | review mode next |
| NVDA+Page Down | review mode previous |
| NVDA+Shift+O | report navigator |
| NVDA+Shift+Delete | report location |
| NVDA+Delete | report caret location |
| NVDA+Backspace | navigator to focus |
| NVDA+Shift+Backspace | navigator move focus |
| NVDA+Shift+Up | navigator parent |
| NVDA+Shift+Right | navigator next |
| NVDA+Shift+Left | navigator previous |
| NVDA+Shift+Down | navigator first child |
| NVDA+Enter | activate navigator |
| NVDA+Control+Home | review top |
| NVDA+Control+End | review bottom |
| NVDA+Up | review previous line |
| NVDA+Shift+Period | review current line |
| NVDA+Down | review next line |
| NVDA+Shift+Page Up | review previous page |
| NVDA+Shift+Page Down | review next page |
| NVDA+Control+Left | review previous word |
| NVDA+Control+Period | review current word |
| NVDA+Control+Right | review next word |
| NVDA+Home | review start of line |
| NVDA+End | review end of line |
| NVDA+Left | review previous character |
| NVDA+Period | review current character |
| NVDA+Right | review next character |
| NVDA+Option+Home | review start of selection |
| NVDA+Option+End | review end of selection |
| NVDA+S | toggle speech |
| NVDA+Control+Space | move to document |
| NVDA+Space | toggle browse mode |
| NVDA+Q | quit |
| NVDA+N | menu |
| NVDA+Shift+A | review say all |
| NVDA+A | say all |
| NVDA+Shift+F | report formatting |
| NVDA+F | report formatting pressed |
| NVDA+Option+D | report details summary |
| NVDA+Tab | report focus |
| NVDA+Shift+End | report status line pressed |
| NVDA+Control+Shift+Period | report focus accelerator |
| NVDA+M | toggle mouse tracking |
| NVDA+T | report title |
| NVDA+B | speak foreground |
| NVDA+F1 | navigator dev info |
| NVDA+Control+Shift+F1 | log mark then copy |
| NVDA+U | cycle progress bar output |
| NVDA+5 | toggle dynamic content |
| NVDA+6 | toggle caret moves review |
| NVDA+7 | toggle focus moves navigator |
| NVDA+Shift+B | report battery |
| NVDA+F2 | pass next key |
| NVDA+Control+F1 | report app module info |
| NVDA+Control+G | dialog general |
| NVDA+Control+S | dialog synthesizer |
| NVDA+Control+V | dialog voice |
| NVDA+Control+A | dialog braille |
| NVDA+Control+U | dialog audio |
| NVDA+Control+K | dialog keyboard |
| NVDA+Control+M | dialog mouse |
| NVDA+Control+O | dialog object presentation |
| NVDA+Control+B | dialog browse mode |
| NVDA+Control+D | dialog document formatting |
| NVDA+Control+W | dialog magnifier |
| NVDA+Control+C | save configuration |
| NVDA+Control+R | revert configuration |
| NVDA+Control+Z | python console |
| NVDA+Control+T | toggle braille tether |
| NVDA+Option+T | toggle braille mode |
| NVDA+C | report clipboard |
| NVDA+F9 | review mark start |
| NVDA+Shift+F9 | review move to start marked |
| NVDA+F10 | review copy |
| NVDA+Control+F3 | reload plugins |
| NVDA+K | report link destination pressed |
| NVDA+Shift+] | navigator next in flow |
| NVDA+Shift+[ | navigator previous in flow |
| NVDA+Control+P | open profiles |
| NVDA+Option+M | interact with math |
| NVDA+R | ocr |
| NVDA+Control+Escape | toggle screen curtain |
| NVDA+Shift+W | toggle magnifier |
| NVDA+Shift+= | magnifier zoom in |
| NVDA+Shift+- | magnifier zoom out |
| NVDA+Option+Left | magnifier pan left |
| NVDA+Option+Right | magnifier pan right |
| NVDA+Option+Up | magnifier pan up |
| NVDA+Option+Down | magnifier pan down |
| NVDA+Option+Shift+Left | magnifier pan to left edge |
| NVDA+Option+Shift+Right | magnifier pan to right edge |
| NVDA+Option+Shift+Up | magnifier pan to top edge |
| NVDA+Option+Shift+Down | magnifier pan to bottom edge |
| NVDA+Shift+I | magnifier cycle filters |
| NVDA+Shift+L | magnifier overview |
| NVDA+Option+S | cycle sound split |
| NVDA+Option+R | remote toggle connection |
| NVDA+Option+Tab, NVDA+F11 | remote toggle control |
| NVDA+X | repeat last spoken |
| NVDA+Control+X | copy last spoken |
| NVDA+F7 | elements list |
| NVDA+Shift+Space | toggle single letter nav |
| NVDA+Control+F | find |
| NVDA+F3 | find next |
| NVDA+Shift+F3 | find previous |
| NVDA+D | dock |
| NVDA+Shift+D | desktop |
| NVDA+Command+M | menu bar |
| NVDA+Command+E | status menus |
| NVDA+Command+C | control center |
| NVDA+Command+N | notification center |
| NVDA+Command+Space | actions menu |
| NVDA+Shift+Command+C | remote send clipboard |
| NVDA+Shift+Y | magnifier cycle tracking |

Commands NVDA itself leaves without a key are bound in NVDA+N › Input gestures.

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
browse mode.

So that Tab reaches every control (buttons, switches, pop-up menus) as on Windows, NVDA for Mac turns
macOS's "Keyboard navigation" on while it runs and puts it back as it was when it quits; an app that
was already open picks it up when you switch to it. In System Settings, Tab goes through a page's
controls, F6 goes to the sidebar, the arrows choose a page there (read as "Accessibility tree view
item 12 of 39") and F6 goes back to the page. SwiftUI pages that report the whole page as focused
have the control that really has the keyboard read.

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

### The NVDA menu and Settings, as on Windows

NVDA+N opens NVDA's menu, a real menu (as on Windows, the first item is highlighted and each item is
read with "submenu" and its position), with Windows NVDA's structure: Preferences (Settings..., Speech
dictionaries with the default, voice and temporary dictionaries, Punctuation/symbol pronunciation,
Input gestures), Tools (View log, Speech viewer, Braille viewer, Add-on store, Python console,
Reload plugins, Remote Access), Help (User Guide, Commands Quick Reference, What's new, NV Access web
site, License, Welcome dialog, Check for update, About), Configuration profiles, Revert to saved
configuration, Reset configuration to factory defaults, Save configuration, Exit. Exit, like NVDA+Q,
opens NVDA's Exit NVDA dialog: Exit, Restart, Restart with add-ons disabled and debug logging
enabled, Restart with debug logging enabled (straight out when "Show exit options when exiting NVDA"
is off). Up/Down, Right or
Enter opens a submenu, Left or Escape closes it, the underlined letter runs an item.

Settings... is NVDA's Settings dialog, a real window laid out as on Windows: the title "NVDA
Settings: Speech (normal configuration)", the Categories list on the left, the category's options on
the right, OK, Cancel and Apply at the bottom. The categories are (General, Speech, Braille, Audio, Vision,
Magnifier, Keyboard, Mouse, Review Cursor, Object Presentation, Browse Mode, Document Formatting,
Document Navigation, Remote Access, OCR, Privacy and Security) with NVDA's options, labels and
translations. Tab / Shift+Tab move between options, Up/Down change a combo box or slider, Space
checks a check box, Control+Tab changes category, Enter is OK, Escape is Cancel and undoes the
changes. As on Windows, the Speech category shows the synthesizer's name (read only) and Change...,
and NVDA+Control+S opens the Select Synthesizer dialog (the choice applies on OK). NVDA+Control+G,
V, A, U, K, M, O, B, D and W open Settings at General, Speech, Braille, Audio, Keyboard, Mouse, Object Presentation, Browse Mode, Document Formatting and
Magnifier, as on Windows. Options that only exist on Windows (sign-in screen, UI Automation, touch
screens, COM registration) are not there.

A synthesizer or voice that makes no sound is undone after four seconds, so NVDA never stays mute.
NVDA's own sounds play as in NVDA (start and exit, focus and browse mode, screen curtain, Remote
Access). On the first start a short welcome explains the NVDA key.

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

NVDA+Control+S, Select Synthesizer (or `--synth`): the macOS voices, **eSpeak NG** (`brew install espeak-ng`,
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

### Sound split

Sound split mode (Settings › Audio, NVDA+Option+S) puts NV Speech Player's and eSpeak NG's speech on
the left or the right, as NVDA's sound split.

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

## Signed, notarised builds

With the maintainer's Apple Developer ID in the repository's secrets, the installers are signed with
it and notarised by Apple: they open without warnings, and macOS keeps NVDA for Mac's permissions
from one version to the next. One command on the maintainer's Mac puts the certificate and the
notarisation login straight from the keychain into the secrets (`brew install gh` and `gh auth login`
first; nothing is shown or left on disk):

```sh
bash tools/upload_signing_secrets.sh
```

Without the secrets the installers are signed ad hoc, as before.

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
