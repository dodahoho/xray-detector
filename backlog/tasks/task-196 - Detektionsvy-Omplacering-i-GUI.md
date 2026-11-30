---
id: TASK-196
title: Detektionsvy - Omplacering i GUI
status: Done
assignee: []
created_date: '2026-11-30T07:24:00Z'
updated_date: '2026-11-30T08:06:00Z'
labels: []
dependencies: []
modified_files:
  - xray_detector/ui/detection_view.py
  - xray_detector/ui/settings_dialog.py
  - tests/test_detection_toolbar.py
  - tests/test_class_filter.py
  - tests/test_shortcuts.py
  - docs/beteende.md
  - groma/systems/xray-detector/containers/gui-app/components/detection-view.md
  - groma/systems/xray-detector/containers/gui-app/components/settings-dialog.md
type: enhancement
ordinal: 485000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Flytta val av modell, knapp hantera modeller samt inställning av tröskelvärde från den plats de nu finns direkt i detektionsvyn in till inställningarna för detektionsvyn.

Flytta knappen Fånga bilder längst till vänster i knappraden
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
1. Lyft ut modellväljaren, Hantera modeller-knappen och tröskelfältet ur detektionsvyns övre rad.
2. Lägg dem i ett nytt kort, DetectionModelSection, som visas först i vyns inställningar; kortet lånar vyns fält medan dialogen är öppen och lämnar tillbaka dem när den stängs.
3. Flytta Fånga bilder först i raden.
4. Tester för placeringen, för att fälten finns i inställningarna och för att de kommer tillbaka till vyn.
5. Uppdatera docs/beteende.md.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Modellväljaren, Hantera modeller och tröskeln låg i vyens översta rad. De ligger nu i DetectionModelSection (ui/settings_dialog.py), som visas först i vyns inställningar. Kortet äger inga egna fält: vyn skapar väljaren, knappen och tröskelfältet och lånar ut dem medan dialogen är öppen. settings_button fick en after_close-krok som kopplas till dialogens finished, så vyn tar tillbaka fälten innan Qt river dialogens barn (samma mönster som _detach_model_section för modelldialogen); utan den hade valet och tröskeln försvunnit mellan två öppningar.

Fånga bilder står först i raden. Alt+H följer knappen in i inställningarna: testet mäter mnemoniken och placeringen i stället för att trycka tangenten i vyn, och Space-testet prövar källväljaren som fält eftersom tröskelfältet inte längre finns i raden.

Verifiering: tests/test_detection_toolbar.py (fem tester: fångsten först i raden, fälten utanför raden, kortet först i dialogen, fälten tillbaka efter stängning, två öppningar med samma fält) samt uppdaterade tests/test_class_filter.py och tests/test_shortcuts.py. Hela sviten: 1227 passed, 1 skipped; samma fyra miljöfel som på HEAD.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Modellvalet, Hantera modeller och tröskeln flyttades från detektionsvyns översta rad till ett eget kort först i vyns inställningar, och Fånga bilder flyttades först i raden. Kortet lånar vyns fält och lämnar tillbaka dem när dialogen stängs, så valet och tröskeln är samma instanser mellan gångerna; Alt+H följer med knappen in i inställningarna. Verifierat med fem nya tester i tests/test_detection_toolbar.py, uppdaterade klassfilter- och genvägstester samt hela sviten (1227 passed, 1 skipped, samma fyra miljöfel som på HEAD). docs/beteende.md och groma-komponenterna detection-view, settings-dialog och stream-panel är uppdaterade. Committad i fffa692.
<!-- SECTION:FINAL_SUMMARY:END -->
