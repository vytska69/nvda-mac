# NVDA for Mac

A port of [NVDA](https://github.com/nvaccess/nvda) to macOS: a screen reader that works like NVDA on
Windows. Web pages are read in browse mode with the arrow keys and NVDA's quick navigation keys,
edit fields read by character, word and line as the caret moves, and everything is spoken with
NVDA's own words in every language NVDA is translated into. It runs on the public macOS
Accessibility API (`AXUIElement`, `AXObserver`) and speaks with the system voices.

Status: **early (0.3)**. It runs and is tested off a Mac with fake elements and on macOS CI, but has
not yet been used with real apps; expect bugs, and please report them.

## Install and run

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

### Everywhere

| Key | |
|---|---|
| Control | stop speech |
| NVDA+Down arrow, NVDA+A | say all |
| NVDA+Up arrow, NVDA+L | current line |
| NVDA+Tab | current focus |
| NVDA+T | window title |
| NVDA+F12 | time |
| NVDA+S | speech on / off |
| NVDA+P | punctuation level |
| NVDA+2 | speak typed characters on / off |
| NVDA+3 | speak typed words on / off |
| NVDA+Period | current character; twice: its description ("Alfa") |
| NVDA+M | mouse tracking on / off |
| NVDA+N | NVDA menu: settings (language, voice, rate, punctuation, typing echo, mouse tracking, say all on load), save, exit. Up/Down, Left/Right to change, Enter, Escape |
| NVDA+Shift+Up / Down | navigator object: parent / first child |
| NVDA+Shift+Left / Right | navigator object: previous / next |
| NVDA+Shift+O | report the navigator object |
| NVDA+Backspace | navigator to focus |
| NVDA+Enter | activate the navigator object |
| NVDA+Q | quit |

In edit fields the arrows read as the caret moves: characters, words with Option, lines with
Up/Down; selections are spoken, and typed characters and words are echoed. Capitals are spoken at a
higher pitch. With the mouse, what is under the pointer is read. Announcements apps make
(`AXAnnouncementRequested`) and live regions on web pages are read as they come.

### Braille

Braille goes through [BRLTTY](https://brltty.app), which drives the displays on macOS: with BRLTTY
running (`libbrlapi`), NVDA for Mac shows what it says on the display.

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
