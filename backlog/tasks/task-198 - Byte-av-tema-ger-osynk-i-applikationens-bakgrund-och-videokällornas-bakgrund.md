---
id: TASK-198
title: Byte av tema ger osynk i applikationens bakgrund och videokällornas bakgrund
status: Done
assignee: []
created_date: '2026-11-30T07:41:00Z'
updated_date: '2026-11-30T08:06:00Z'
labels: []
dependencies: []
modified_files:
  - xray_detector/ui/stream_panel.py
  - tests/test_colors.py
  - docs/beteende.md
  - groma/systems/xray-detector/containers/gui-app/components/stream-panel.md
type: bug
ordinal: 487000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
När jag byter tema från mörkt till ljust ändras applikationen till ljus, men videokällans bakgrund stannar kvar som mörk. Efterföljande klick på knappen att byta tema växlar både applikationens bakgrund och videokällans bakgrund vilket gör att de fortsätter att vara i osynk med varandra.
<!-- SECTION:DESCRIPTION:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [x] #1 Task description completed
- [x] #2 Code reviewed for quality, simplicity, and maintainability
- [x] #3 All tests pass
- [x] #4 Documentation updated
- [x] #5 Code committed
<!-- DOD:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Reproducera osynken: stilmallen på videoytan låser widgetens palett, så bakgrunden släpar ett temabyte efter appen.
2. Ta bort stilmallen i _show_message och sätt i stället textfärgen i widgetens palett och storleken i typsnittet, så ytan fortsätter följa appens palett.
3. Test som växlar tema flera gånger och mäter både paletten och den renderade pixeln i videoytan.
4. Uppdatera docs/beteende.md.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Osynken kom från stilmallen: beskedets textfärg sattes med setStyleSheet på VideoDisplay, och en stilmall låser widgetens palett. Bakgrunden behöll därför föregående temafärg och låg ett temabyte efter appen. Mätt i en isolerad Qt-körning: med stilmall låg widgetens Window-färg alltid ett byte efter appens, utan stilmall följde både paletten och den renderade pixeln varje byte.

show_message i ui/stream_panel.py sätter nu bara textfärgen i widgetens egen palett och storleken i typsnittet. autoFillBackground är kvar, så ytan fyller med palettens Window-färg (TASK-144).

Verifiering: tests/test_colors.py::test_the_detection_display_follows_every_theme_switch växlar tema fyra gånger och jämför både display.palette() och pixeln ur display.grab() med appens Window-färg. Hela sviten: 1227 passed, 1 skipped. Fyra fel kvarstår (test_app_icon och tre badge-placeringar i test_detection_badge) men de finns identiskt på HEAD i en ren worktree, alltså i den här Windows-miljön och inte från ändringen.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Videoytans bakgrund följer nu temat i samma steg som resten av appen. Orsaken var att beskedets textfärg sattes med en stilmall, vilket låser widgetens palett; nu sätts bara textfärgen i widgetens palett och storleken i typsnittet, så bakgrunden hämtas ur appens palett. Verifierat med ett nytt test som växlar tema fyra gånger och mäter både palett och renderad pixel, plus hela sviten (1227 passed, 1 skipped). Fyra fel kvarstår i den här Windows-miljön (appikonen och tre badge-placeringar) men de finns identiskt på HEAD före ändringen. Committad i c1a45cf.
<!-- SECTION:FINAL_SUMMARY:END -->
