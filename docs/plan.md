# Planas

1. **Prototipas (0.1, padaryta).** Fokuso sekimas per `AXObserver`, objekto aprašas (vardas, rolė,
   reikšmė, būsenos, pozicija), sistemos balsai, NVDA klavišas per `CGEventTap`, objektų
   navigacija, Chromium ir Electron medžio įjungimas.
2. **Tekstas.** Žymeklio judėjimas laukuose (`AXSelectedTextChanged`, `AXTextMarker`): raidės,
   žodžiai, eilutės, kaip NVDA rodyklėmis; rašomi simboliai ir žodžiai; skyrybos lygiai.
3. **Nustatymai ir NVDA šerdis.** NVDA konfigūracijos formatas, gestų žemėlapiai, kalbėjimo eilė
   (prioritetai, „say all“), nustatymų dialogas (wxPython). Tikslas: kuo daugiau NVDA kodo be
   pakeitimų, keičiant tik platformos sluoksnį.
4. **Naršyklės režimas.** Virtualus buferis iš Safari ir Chrome AX medžio: H, K, F, T ir kt.
   greitoji navigacija, elementų sąrašas (NVDA+F7). Sunkiausia dalis: NVDA tai daro C++
   (`nvdaHelper`), čia reikės greito medžio nuskaitymo.
5. **eSpeak NG** kaip antras balsų variklis (tas pats, kurį naudoja NVDA).
6. **Brailis.** liblouis ir brailio ekranų tvarkyklės per IOKit ar HID.
7. **Add-on'ai.** NVDA add-on'ų API ten, kur jis nepriklauso nuo Windows.
8. **Programėlė.** `.app` paketas su savo leidimais, paleidimas prisijungus, meniu juostos
   piktograma.

Žinomos kliūtys: dalis VoiceOver'io naudojamų dalykų nedokumentuota; kai kurios programos savo
elementus rodo tik VoiceOver'iui; `AXEnhancedUserInterface` kai kuriose programose keičia langų
animacijas.
