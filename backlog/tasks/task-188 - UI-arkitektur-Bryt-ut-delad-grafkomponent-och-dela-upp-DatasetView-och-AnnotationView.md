---
id: TASK-188
title: >-
  UI-arkitektur - Bryt ut delad grafkomponent och dela upp DatasetView och
  AnnotationView
status: Done
assignee: []
created_date: '2026-11-27T15:42:14Z'
updated_date: '2026-11-27T18:52:00Z'
labels: []
dependencies: []
references:
  - xray_detector/ui/evaluation_chart.py
  - xray_detector/ui/training_chart.py
  - xray_detector/ui/dataset_view.py
  - xray_detector/ui/capture_card.py
  - xray_detector/ui/annotation_view.py
priority: low
type: enhancement
ordinal: 646000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
`BarChart` (`evaluation_chart.py`) och `LineChart` (`training_chart.py`) duplicerar marginaler, titlar, teckenförklaring och axelberäkning i `QPainter`. Samtidigt har `DatasetView` (över 1 100 rader) och `AnnotationView` (över 1 000 rader) vuxit sig stora och blandar presentationslogik, flera bakgrundsjobb och direkt infrastrukturkoppling (`cv2`, `export_yolo`, `import_yolo`, `pending`, `torch`).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Gemensam grafplumbing från `BarChart` och `LineChart` ligger i en delad basklass/hjälpmodul utan visuella regressioner
- [x] #2 `AnnotationCanvas` och `ZoomOverlay` är utbrutna ur `annotation_view.py` till en egen modul
- [x] #3 Kortbygge i `DatasetView` är utbrutet och bakgrundsjobben använder en gemensam hjälpare som hindrar överlappande jobb
- [x] #4 Alla befintliga GUI- och komponenttester passerar utan ändrat beteende
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [x] #1 Task description completed
- [x] #2 Code reviewed for quality, simplicity, and maintainability
- [x] #3 All tests pass
- [x] #4 Documentation updated
- [x] #5 Code committed
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
chart_base.ChartBase äger marginaler, titel, rutnät, axelrubrik och legend; BarChart och LineChart ärver den och ritar bara staplar respektive polylinjer. annotation_canvas.py äger ZoomOverlay, RectItem och AnnotationCanvas, och annotation_view re-exporterar dem. dataset_cards.py äger kortbygget (rubrik, tumnagel, stilar) och dataset_jobs.JobRunner kör ett datasetjobb i taget för export, import och variationer.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Grafplumbingen, annoteringscanvasen och kortbygget ligger i egna moduler, och datasetjobben delar en runner som hindrar överlappande jobb. Beteendet är oförändrat: hela sviten (1154 passed, 1 skipped) inklusive alla GUI- och komponenttester passerar.
<!-- SECTION:FINAL_SUMMARY:END -->
