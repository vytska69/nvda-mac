# NVDA for Mac

Ekrano skaitytuvas macOS'ui, NVDA principu: fokusas, navigatoriaus objektas, NVDA klavišo komandos,
o vėliau naršyklės režimas, brailis ir add-on'ai. Veikia per viešą macOS Accessibility API
(`AXUIElement`, `AXObserver`), kalba sistemos balsais.

Būsena: **ankstyvas prototipas (0.1)**. Seka fokusą visose programose, pasako objekto vardą, rolę,
reikšmę ir būsenas (lietuviškai arba angliškai), leidžia naršyti objektais.

## Paleidimas

Reikia macOS 13+ ir Python 3.10+.

```sh
git clone https://github.com/vytska69/nvda-mac && cd nvda-mac
python3 -m pip install -e .
nvdamac --voice lt-LT        # arba: python3 -m nvdamac
```

Pirmą kartą macOS paprašys leidimų. System Settings > Privacy & Security:

- **Accessibility**: programai, iš kurios paleidi (Terminal, iTerm ir pan.);
- **Input Monitoring**: tai pačiai programai (klaviatūros komandoms).

Prieš paleidžiant išjunk VoiceOver (Cmd+F5), nes NVDA klavišas toks pat.

Parinktys: `--language lt|en` (rolių ir būsenų kalba), `--voice lt-LT` (sistemos balsas),
`--rate 0.5`, `--no-speech` (rašo į terminalą vietoj kalbos), `-v` (žurnalas).

## Komandos

NVDA klavišas: **Control+Option**.

| Komanda | Ką daro |
|---|---|
| NVDA+Tab | Pasako fokusą |
| NVDA+T | Pasako lango pavadinimą |
| NVDA+S | Įjungia ar išjungia kalbą |
| NVDA+F12 | Pasako laiką |
| NVDA+Shift+O | Pasako navigatoriaus objektą |
| NVDA+Shift+rodyklė aukštyn / žemyn | Navigatorius į tėvinį objektą / pirmą vaiką |
| NVDA+Shift+rodyklė kairėn / dešinėn | Navigatorius į ankstesnį / kitą objektą |
| NVDA+Backspace | Navigatorius į fokusą |
| NVDA+Enter | Aktyvuoja navigatoriaus objektą |
| Control | Nutildo kalbą |
| NVDA+Q | Išeina |

## Kaip tai susiję su NVDA

NVDA yra Python'as, bet jo apačia remiasi Windows (IAccessible2, UIA, MSAA, Win32 hook'ai,
`nvdaHelper`). Čia ta apačia rašoma iš naujo macOS'ui, o NVDA dalys, kurios nuo Windows
nepriklauso, bus perkeliamos dalimis.

| NVDA | Čia |
|---|---|
| `IAccessibleHandler`, UIA | `ax.py` (`AXUIElement`) |
| `winEventHooks`, `eventHandler` | `macos.py` (`AXObserver`, NSWorkspace) |
| `speech.getObjectSpeech` | `presentation.py` |
| `api` (fokusas, navigatorius), `globalCommands` | `core.py` |
| `keyboardHandler` | `keyboard.py` (`CGEventTap`) |
| `synthDrivers` | `speech.py` (AVSpeechSynthesizer; eSpeak NG vėliau) |

Programos, kurios savo elementų nerodo ne-VoiceOver klientams, įjungiamos atributais:
Chromium pagrindu sukurtoms `AXEnhancedUserInterface`, Electron programoms `AXManualAccessibility`.

Planas: [docs/plan.md](docs/plan.md).

## Licencija

GPL-2.0-or-later, kaip ir NVDA.
