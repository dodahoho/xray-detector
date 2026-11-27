---
id: TASK-188
title: >-
  UI-arkitektur - Bryt ut delad grafkomponent och dela upp DatasetView och
  AnnotationView
status: To Do
assignee: []
created_date: '2026-11-27T15:42:14Z'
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
ordinal: 480000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
`BarChart` (`evaluation_chart.py`) och `LineChart` (`training_chart.py`) duplicerar marginaler, titlar, teckenförklaring och axelberäkning i `QPainter`. Samtidigt har `DatasetView` (över 1 100 rader) och `AnnotationView` (över 1 000 rader) vuxit sig stora och blandar presentationslogik, flera bakgrundsjobb och direkt infrastrukturkoppling (`cv2`, `export_yolo`, `import_yolo`, `pending`, `torch`).
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Gemensam grafplumbing från `BarChart` och `LineChart` ligger i en delad basklass/hjälpmodul utan visuella regressioner
- [ ] #2 `AnnotationCanvas` och `ZoomOverlay` är utbrutna ur `annotation_view.py` till en egen modul
- [ ] #3 Kortbygge i `DatasetView` är utbrutet och bakgrundsjobben använder en gemensam hjälpare som hindrar överlappande jobb
- [ ] #4 Alla befintliga GUI- och komponenttester passerar utan ändrat beteende
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 Task description completed
- [ ] #2 Code reviewed for quality, simplicity, and maintainability
- [ ] #3 All tests pass
- [ ] #4 Documentation updated
- [ ] #5 Code committed
<!-- DOD:END -->
