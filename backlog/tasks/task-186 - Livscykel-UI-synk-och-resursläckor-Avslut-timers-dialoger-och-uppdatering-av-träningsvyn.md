---
id: TASK-186
title: >-
  Livscykel, UI-synk och resursläckor - Avslut, timers, dialoger och uppdatering
  av träningsvyn
status: Done
assignee:
  - '@vibe'
created_date: '2026-11-27T15:42:11Z'
updated_date: '2026-11-27T18:52:00Z'
labels: []
dependencies: []
references:
  - xray_detector/ui/main_window.py
  - xray_detector/ui/training_view.py
  - xray_detector/ui/dataset_view.py
  - xray_detector/ui/detection_view.py
  - xray_detector/ui/settings_dialog.py
priority: medium
type: bug
ordinal: 648000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Vid applikationsavslut i `MainWindow.closeEvent` väntas inte `training_view.wait_for_export()` in, schemaläggarens timer och event-filter tas inte bort, och en avbruten träningsprocess väntas inte in. `DetectionView.stop()` stoppar inte `resource_timer`, och `SettingsDialog` skapas utan `WA_DeleteOnClose`/`deleteLater()` så stängda dialoger läcker minne. Dessutom uppdateras inte `TrainingView` (datasetinfo efter ändringar i `DatasetView` och modellista efter avslutad träning), `abort_button` förblir inaktiverad för köade träningsjobb, `Alt+S` krockar mellan Dataset-fliken och Schemalägg träning, och helskärmsavslut maximerar alltid fönstret.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 `MainWindow.closeEvent` väntar in `training_view.wait_for_export()`, stoppar schemaläggare och event-filter, och `DetectionView.stop()` stoppar `resource_timer`
- [x] #2 `SettingsDialog` frigörs ur minnet vid stängning med `WA_DeleteOnClose` eller `deleteLater()`
- [x] #3 `TrainingView` uppdaterar datasetöversikten efter ändringar i `DatasetView`, uppdaterar modellistan efter avslutad träning och aktiverar avbrytknappen när träning köas
- [x] #4 Snabbkommandokrocken `Alt+S` är löst och helskärmsavslut återställer fönstrets tidigare läge (normalt eller maximerat)
- [x] #5 Enhetstester verifierar synkronisering, avbrytknapp och stängningsflöde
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
1. TrainingScheduler.stop() stoppar pollningstimern; TrainingView.shutdown() stoppar schemaläggaren, tar bort aktivitetsfiltret och väntar in exporten.
2. MainWindow.closeEvent anropar training_view.shutdown(), väntar in en avbruten träningsprocess och stoppar DetectionView (som även stoppar resource_timer).
3. SettingsDialog får WA_DeleteOnClose; DetectionView._on_manage_models släpper referensen efter exec.
4. DatasetView får signalen dataset_changed som sänds efter radering, återställning, klassrensning, import och variationer; MainWindow kopplar den till training_view.refresh_dataset_info.
5. TrainingView._on_finished uppdaterar modellistan; avbrytknappen aktiveras när ett jobb köas.
6. Alt+S-krocken löses genom att Schemalägg-knappen får mnemoniken M; helskärmsavslut återställer föregående fönsterläge.
7. Enhetstester för synkronisering, avbrytknapp och stängningsflöde.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
TrainingScheduler.stop() stoppar pollningstimern och TrainingView.shutdown() stoppar schemaläggaren, tar bort aktivitetsfiltret och väntar in exporten. MainWindow.closeEvent anropar shutdown(), väntar in en avbruten process med worker.wait_for_finish() och DetectionView.stop() stoppar resurstimern. SettingsDialog får WA_DeleteOnClose och _on_manage_models släpper referensen. DatasetView.dataset_changed kopplas till training_view.refresh_dataset_info. _on_finished uppdaterar modellistan, avbrytknappen aktiveras för köade jobb, Schemalägg-knappen har mnemoniken M och helskärmsavslut återställer föregående läge.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Avslutet väntar in arbetet och lämnar inga timers, filter eller dialoger kvar, träningsvyn hålls i takt med datasetet och modellistan, och genvägs- och helskärmsläget beter sig som dokumenterat. Verifierat med tests/test_lifecycle.py, test_shortcuts.py, test_training_scheduler.py och test_training_worker.py samt hela sviten.
<!-- SECTION:FINAL_SUMMARY:END -->
