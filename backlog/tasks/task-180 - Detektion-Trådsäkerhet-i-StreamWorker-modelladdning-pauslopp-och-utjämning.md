---
id: TASK-180
title: Detektion - Trådsäkerhet i StreamWorker, modelladdning, pauslopp och utjämning
status: To Do
assignee: []
created_date: '2026-11-27T15:41:21Z'
labels: []
dependencies: []
references:
  - xray_detector/infrastructure/video/camera_service.py
  - xray_detector/infrastructure/detectors/smoothing.py
  - xray_detector/ui/detection_view.py
  - xray_detector/ui/stream_panel.py
priority: high
type: bug
ordinal: 472000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Flera fel finns i detektions- och videopipelinen: `StreamWorker.set_detector` muterar `_smoother`, `_detections` och `_last_frame_time` från GUI-tråden utan lås mot `run()`, och `CameraService.set_source` för inte vidare befintlig detektor till nya workers. I `DetectionView` laddas inte standardmodellen vid första start (eller reservmodellen efter radering), en bakgrundsladdad modell appliceras även efter `pause_detection()`, och `_on_frame` skriver över pausmeddelandet. I `StreamPanel` kan `QTimer.singleShot` vid tappad källa inte avbrytas vid källbyte eller träningspaus, UVC-kameran öppnas upp till tre gånger i rad i `_populate_modes`/`_populate_formats`, och avbruten videofildialog nollställer `latest`. I `DetectionSmoother` ger tappade bildrutor en hastighetsspik och `_extrapolate` kan invertera rutor.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 `StreamWorker` synkroniserar detektorbyte och utjämningstillstånd trådsäkert och `CameraService.set_source` applicerar aktiv detektor på nya workers
- [ ] #2 `DetectionView` laddar vald standardmodell vid uppstart och laddar ny reservmodell när aktiv modell tas bort
- [ ] #3 Under paus för träning/utvärdering kasseras sena modelladdningar och inkommande bildrutor ignoreras
- [ ] #4 `StreamPanel` använder en avbrytbar `QTimer` för återanslutning, öppnar bara UVC-kameran en gång vid val och behåller `latest` när fildialogen avbryts
- [ ] #5 `DetectionSmoother` undviker hastighetsspik efter tappade bildrutor och garanterar `x1 <= x2` samt `y1 <= y2` vid extrapolering
- [ ] #6 Enhetstester täcker trådsäkerhet, modelladdning, paus, återanslutningstimer och `DetectionSmoother`
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 Task description completed
- [ ] #2 Code reviewed for quality, simplicity, and maintainability
- [ ] #3 All tests pass
- [ ] #4 Documentation updated
- [ ] #5 Code committed
<!-- DOD:END -->
