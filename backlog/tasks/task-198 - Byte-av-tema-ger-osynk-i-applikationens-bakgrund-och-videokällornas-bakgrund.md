---
id: TASK-198
title: Byte av tema ger osynk i applikationens bakgrund och videokällornas bakgrund
status: In Progress
assignee: []
created_date: '2026-11-30T07:41:00Z'
updated_date: '2026-11-30T08:04:00Z'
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
- [ ] #1 Task description completed
- [ ] #2 Code reviewed for quality, simplicity, and maintainability
- [ ] #3 All tests pass
- [ ] #4 Documentation updated
- [ ] #5 Code committed
<!-- DOD:END -->

## Implementation Plan

<!-- SECTION:PLAN:BEGIN -->
1. Reproducera osynken: stilmallen på videoytan låser widgetens palett, så bakgrunden släpar ett temabyte efter appen.
2. Ta bort stilmallen i _show_message och sätt i stället textfärgen i widgetens palett och storleken i typsnittet, så ytan fortsätter följa appens palett.
3. Test som växlar tema flera gånger och mäter både paletten och den renderade pixeln i videoytan.
4. Uppdatera docs/beteende.md.
<!-- SECTION:PLAN:END -->
