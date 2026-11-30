---
id: TASK-204
title: Genväg på skrivbordet som startar appen oavsett var repot är klonat
status: In Progress
assignee:
  - '@vibe'
created_date: '2026-11-30T13:25:00Z'
updated_date: '2026-11-30T13:32:00Z'
labels: []
dependencies: []
modified_files:
  - scripts/xray-detector.cmd
  - scripts/xray-detector.vbs
  - scripts/skapa-genvag.ps1
  - README.md
  - docs/arkitektur.md
  - .gitignore
priority: medium
type: feature
ordinal: 833000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Appen startas i dag med 'uv run python -m xray_detector.app' i en terminal. En genväg på skrivbordet ska räcka för den dagliga driften, och samma genväg ska gå att använda på flera datorer där repot är klonat på olika sökvägar. En .lnk lagrar absoluta sökvägar, så startlogiken måste ligga i repot och hitta projektroten själv; genvägen skapas därför per dator av ett skript i repot.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Ett skript i repot skapar en genväg som startar appen och lägger den på skrivbordet
- [x] #2 Genvägen startar appen utan konsolfönster men med giltig stdout och stderr, så Qt-meddelanden och kraschdialogen fungerar
- [x] #3 Startlogiken ligger i repot, hittar projektroten själv och sätter arbetskatalogen till den, så den fungerar oavsett klonens sökväg
- [x] #4 En ny klon utan .venv installeras med uv sync vid första starten
- [x] #5 Genvägen använder appens ikon och README beskriver hur den skapas
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [x] #1 Task description completed
- [x] #2 Code reviewed for quality, simplicity, and maintainability
- [x] #3 All tests pass
- [x] #4 Documentation updated
- [ ] #5 Code committed
<!-- DOD:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. scripts/xray-detector.cmd: hittar projektroten via %~dp0, sätter arbetskatalogen dit, kräver uv och kör uv sync --extra cu128 när .venv saknas, startar sedan uv run python -m xray_detector.app.
2. scripts/xray-detector.vbs: startar .cmd i en dold konsol (WScript.Shell.Run med fönsterstil 0) så appen får giltig stdout/stderr utan konsolfönster, och visar felkoden om starten misslyckas.
3. scripts/skapa-genvag.ps1: skapar X-ray detector.lnk med wscript + .vbs som mål, projektroten som arbetskatalog och app.ico som ikon; standardmapp är skrivbordet.
4. README: avsnitt om genvägen; .gitignore: hoppa över lokala *.lnk.
5. Verifiera: skapa genvägen, starta den, kontrollera att loggen får startraden och stäng processen.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Åtgärd: tre filer i scripts/. xray-detector.cmd räknar ut projektroten ur %~dp0, sätter arbetskatalogen dit med pushd, kräver uv, kör uv sync --extra cu128 när .venv saknas och startar sedan uv run python -m xray_detector.app. xray-detector.vbs kör cmd-filen i en dold konsol (WScript.Shell.Run med fönsterstil 0) och väntar in slutkoden; vid fel visas en MessageBox med loggkatalogen. skapa-genvag.ps1 skapar X-ray detector.lnk med wscript.exe som mål, projektroten som arbetskatalog och app.ico som ikon, och synkar beroenden om .venv saknas. Den är sparad som UTF-8 med BOM, eftersom PowerShell 5.1 annars läser svenska tecken som ANSI.

Varför dold konsol i stället för pythonw: appen skriver Qt-meddelanden och kraschdialogen till sys.stderr (_install_message_filter i app.py, ui/crash_dialog.py). Under pythonw är sys.stderr None och de utskrifterna kastar AttributeError. En dold konsol har giltiga handles men syns inte, och uv run behåller torch 2.11.0+cu128 (kontrollerat med torch.cuda.is_available()).

Verifiering: provkörning i samma omslag gav sys.stderr None = False. Genvägen på skrivbordet (C:\Users\Ai1\Desktop\X-ray detector.lnk) startade appen: loggen fick "Startar X-ray detector (konfig: default)" och fönstret heter X-ray detector. Stängning med WM_CLOSE gav "Avslutar: stänger processen", och ingen python-, cmd- eller wscript-process låg kvar. Startad med C:\Windows som arbetskatalog och en config.yaml i den katalogen: loggen visar konfig: default, alltså användes projektroten. Startad via en junction på annan sökväg: samma resultat. Första start utan .venv provades i ett litet provprojekt: uv sync --extra cu128 installerade både basberoendet och extra:t, och felkoden 1 gick vidare ut ur cmd-filen. ruff check: All checks passed.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Genvägen på skrivbordet startar appen utan konsolfönster och fungerar oavsett var repot är klonat, eftersom startlogiken ligger i scripts/ i stället för i .lnk-filen.

scripts/skapa-genvag.ps1 skapar genvägen på skrivbordet (eller i mappen som -Plats pekar ut) med appens ikon. Den startar wscript.exe med scripts/xray-detector.vbs, som kör scripts/xray-detector.cmd i en dold konsol. cmd-filen räknar ut projektroten ur sin egen plats, sätter arbetskatalogen dit, kräver uv och kör uv sync --extra cu128 när .venv saknas, så en ny klon kan startas med ett klick efter att genvägen skapats med ett kommando.

Dold konsol valdes i stället för pythonw, eftersom appen skriver Qt-meddelanden och kraschdialogen till sys.stderr och den blir None under pythonw. .lnk-filen innehåller absoluta sökvägar och skapas därför per dator; README beskriver kommandot och docs/arkitektur.md beskriver startskripten.

Verifierat: genvägen startar appen (loggen visar startraden och fönstret heter X-ray detector), stängning städar utan kvarlämnade processer, arbetskatalogen blir projektroten även när appen startas från en annan katalog, första starten utan .venv kör uv sync --extra cu128, och både ruff check och hela sviten (1267 passed, 1 skipped) går igenom.

Risk: genvägen måste skapas om per dator och efter att repot flyttats, eftersom .lnk lagrar sökvägar.
<!-- SECTION:FINAL_SUMMARY:END -->
