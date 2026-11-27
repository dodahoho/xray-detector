---
id: TASK-180
title: Detektion - Trådsäkerhet i StreamWorker, modelladdning, pauslopp och utjämning
status: Done
assignee:
  - '@vibe'
created_date: '2026-11-27T15:41:21Z'
updated_date: '2026-11-27T18:52:00Z'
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
- [x] #1 `StreamWorker` synkroniserar detektorbyte och utjämningstillstånd trådsäkert och `CameraService.set_source` applicerar aktiv detektor på nya workers
- [x] #2 `DetectionView` laddar vald standardmodell vid uppstart och laddar ny reservmodell när aktiv modell tas bort
- [x] #3 Under paus för träning/utvärdering kasseras sena modelladdningar och inkommande bildrutor ignoreras
- [x] #4 `StreamPanel` använder en avbrytbar `QTimer` för återanslutning, öppnar bara UVC-kameran en gång vid val och behåller `latest` när fildialogen avbryts
- [x] #5 `DetectionSmoother` undviker hastighetsspik efter tappade bildrutor och garanterar `x1 <= x2` samt `y1 <= y2` vid extrapolering
- [x] #6 Enhetstester täcker trådsäkerhet, modelladdning, paus, återanslutningstimer och `DetectionSmoother`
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
1. StreamWorker: lås (_lock) kring detektor, _detections, _smoother och _last_frame_time; generationsräknare så en sen detektion från föregående detektor kastas. CameraService minns aktiv detektor och sätter den på nya workers.
2. DetectionView: ladda vald standardmodell vid uppstart (efter att signalen kopplats), och välj/ladda första tillgängliga modell när den aktiva tagits bort.
3. DetectionView: _on_model_loaded kastar detektorn när vyn är pausad, _on_frame ignorerar ramar under paus.
4. StreamPanel: avbrytbar QTimer för återanslutning, stäng av den vid källbyte/paus/retry; sätt kombopositioner med blockerade signaler så UVC-kameran bara öppnas en gång; avbruten fildialog behåller latest.
5. DetectionSmoother: minsta steg för hastighetsuppdateringen (ingen spik efter tappade rutor) och normaliserad extrapolering så x1<=x2 och y1<=y2.
6. Enhetstester för trådsäkerhet, modelladdning, paus, återanslutningstimer och smoother.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
StreamWorker skyddar detektor, detektioner, utjämnare och ramtid med threading.Lock och en generationsräknare som kastar sena resultat. CameraService minns aktiv detektor och sätter den på nya workers. DetectionView laddar standardmodellen i showEvent, väljer reservmodell när den valda tagits bort, kastar sena laddningar under paus och ignorerar ramar då. StreamPanel har en avbrytbar QTimer för återanslutning, sätter kombopositioner med blockerade signaler (en UVC-öppning per val) och behåller latest vid avbruten fildialog. DetectionSmoother har MIN_DT mot hastighetsspikar och normaliserar extrapoleringen.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Detektions- och videopipelinen är nu trådsäker, modellen laddas vid uppstart och byts till en reservmodell när den valda tas bort, pausen kastar sena laddningar och ramar, återanslutningen går att avbryta och utjämningen ger inga spikar eller inverterade rutor. Verifierat med tests/test_smoothing.py, test_stream_worker.py, test_reconnect.py och test_detection_model_load.py samt hela sviten.
<!-- SECTION:FINAL_SUMMARY:END -->
