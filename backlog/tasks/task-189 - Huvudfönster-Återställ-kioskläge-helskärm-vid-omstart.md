---
id: TASK-189
title: Huvudfönster - Återställ kioskläge (helskärm) vid omstart
status: Done
assignee:
  - '@vibe'
created_date: '2026-11-27T15:45:53Z'
updated_date: '2026-11-27T18:52:00Z'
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
- [x] #1 När applikationen stängs i kioskläge/helskärm sparas helskärmsläget i `QSettings`
- [x] #2 Vid nästa start öppnar `MainWindow.show_window()` fönstret direkt i kioskläge/helskärm om det var aktivt vid stängning
- [x] #3 När användaren lämnar helskärm med F11 och sedan stänger appen startar den i vanligt eller maximerat läge beroende på fönstrets läge
- [x] #4 Enhetstester verifierar att kioskläge/helskärm sparas i `closeEvent` och återställs i `show_window()`
<!-- AC:END -->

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
1. closeEvent sparar window/fullscreen i QSettings.
2. show_window() öppnar i helskärm när window/fullscreen är satt, annars maximerat eller normalt.
3. F11 som lämnar helskärm gör att closeEvent sparar fullscreen=False, så nästa start blir normal/maximerad.
4. Enhetstester för sparning och återställning.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
closeEvent sparar window/fullscreen i QSettings och show_window() öppnar i helskärm när värdet är satt, annars maximerat eller normalt. F11 som lämnar helskärm gör att closeEvent sparar fullscreen=False, så nästa start blir normal eller maximerad.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Kioskläget sparas vid stängning och återställs vid nästa start, och efter F11 startar appen i vanligt eller maximerat läge. Verifierat med tests/test_lifecycle.py samt hela sviten.
<!-- SECTION:FINAL_SUMMARY:END -->
