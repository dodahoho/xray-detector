---
id: TASK-189
title: Huvudfönster - Återställ kioskläge (helskärm) vid omstart
status: To Do
assignee: []
created_date: '2026-11-27T15:45:53Z'
labels: []
dependencies: []
references:
  - xray_detector/ui/main_window.py
priority: medium
type: bug
ordinal: 481000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
När applikationen stängs i kioskläge (helskärm via F11) sparas bara `window/maximized` (som dessutom sätts till `False` när `isFullScreen()` är sant), men inget helskärmsläge sparas eller återställs i `MainWindow.show_window()`. Applikationen öppnas därför i vanligt fönsterläge vid nästa start i stället för att återgå till kioskläge.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 När applikationen stängs i kioskläge/helskärm sparas helskärmsläget i `QSettings`
- [ ] #2 Vid nästa start öppnar `MainWindow.show_window()` fönstret direkt i kioskläge/helskärm om det var aktivt vid stängning
- [ ] #3 När användaren lämnar helskärm med F11 och sedan stänger appen startar den i vanligt eller maximerat läge beroende på fönstrets läge
- [ ] #4 Enhetstester verifierar att kioskläge/helskärm sparas i `closeEvent` och återställs i `show_window()`
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 Task description completed
- [ ] #2 Code reviewed for quality, simplicity, and maintainability
- [ ] #3 All tests pass
- [ ] #4 Documentation updated
- [ ] #5 Code committed
<!-- DOD:END -->
