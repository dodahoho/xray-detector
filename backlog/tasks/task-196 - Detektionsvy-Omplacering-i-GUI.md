---
id: TASK-196
title: Detektionsvy - Omplacering i GUI
status: In Progress
assignee: []
created_date: '2026-11-30T07:24:00Z'
updated_date: '2026-11-30T08:04:00Z'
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
- [ ] #1 Task description completed
- [ ] #2 Code reviewed for quality, simplicity, and maintainability
- [ ] #3 All tests pass
- [ ] #4 Documentation updated
- [ ] #5 Code committed
<!-- DOD:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Lyft ut modellväljaren, Hantera modeller-knappen och tröskelfältet ur detektionsvyns övre rad.
2. Lägg dem i ett nytt kort, DetectionModelSection, som visas först i vyns inställningar; kortet lånar vyns fält medan dialogen är öppen och lämnar tillbaka dem när den stängs.
3. Flytta Fånga bilder först i raden.
4. Tester för placeringen, för att fälten finns i inställningarna och för att de kommer tillbaka till vyn.
5. Uppdatera docs/beteende.md.
<!-- SECTION:PLAN:END -->
