---
id: TASK-193
title: Detektera i del av videokällas bildyta
status: In Progress
assignee:
  - '@vibe'
created_date: '2026-11-29T11:05:00Z'
updated_date: '2026-11-29T11:27:00Z'
labels: []
dependencies: []
modified_files:
  - xray_detector/domain/capture.py
  - xray_detector/infrastructure/video/camera_service.py
  - xray_detector/ui/video_settings.py
  - xray_detector/ui/stream_panel.py
  - xray_detector/ui/detection_view.py
  - tests/test_detection_region.py
  - docs/beteende.md
type: feature
ordinal: 482000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Lägg till möjligheten att markera en rektangulär del av respektive videokällas bildyta att detektera i. Det är endast den ytan som ska fångas om man väljer att fånga bildpar.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Varje strömpanel kan markera en rektangulär yta av bilden som detektionen körs i
- [x] #2 Detektionen körs bara på den markerade ytan och rutorna ritas på rätt plats i hela bilden
- [x] #3 Fånga bildpar sparar bara den markerade ytan, med detektionerna i ytans koordinater
- [x] #4 Ytan sparas per panel mellan starterna och går att rensa
- [x] #5 Enhetstester verifierar ytan, beskärningen och att detektionen bara körs i ytan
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
1. Region i domain/capture.py: rektangel i bildens pixlar med clamp, crop och shift.
2. StreamWorker.set_region: beskär ramen före detektionen och flyttar detektionerna tillbaka till bildens koordinater.
3. StreamPanel: markerbar bildyta (VideoDisplay), knapparna Yta och Rensa, sparad yta per panel i video_settings.py samt capture_frame() som beskär fångsten.
4. DetectionView: kopplar panelens yta till workern och fångar beskurna ramar.
5. Tester för region, worker, panel och fångst; dokumentation i docs/beteende.md.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Ytan hålls i bildens pixlar i domain/capture.py (Region med clamp, crop, to_frame och to_region). StreamWorker beskär ramen före detektionen och flyttar rutorna tillbaka till bildens koordinater, så overlayn ritar dem på rätt plats i hela bilden. StreamPanel har knapparna Yta och Rensa och en VideoDisplay som markerar ytan med musen; ytan sparas per panel i detection/region_<id>_* och klipps mot bildens storlek när upplösningen ändras. Fånga bildpar beskär ramen och flyttar detektionerna till ytans koordinater innan fångsten sparas som pending. Verifierat med tests/test_detection_region.py (18 tester) och hela sviten.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Varje strömpanel kan markera en rektangulär yta av videokällans bild med knappen Yta och ett drag i bilden; ytan ritas med bilden utanför dämpad och tas bort med Rensa. Detektionen körs bara på ytan och rutorna flyttas tillbaka till bildens koordinater, så overlayn ritar dem på rätt plats i hela bilden. Fånga bildpar beskär ramen till ytan och flyttar detektionerna till ytans koordinater, så annotering, pending och dataset bara får den valda delen. Ytan sparas per panel i detection/region_<id>_* och klipps mot bildens storlek när upplösningen ändras. Verifierat med 18 nya tester i tests/test_detection_region.py och hela sviten (1181 passed, 1 skipped); ruff check går igenom. Kvarvarande risk: en sparad yta är i pixlar och klipps, inte skalas, om panelens upplösning ändras.
<!-- SECTION:FINAL_SUMMARY:END -->
