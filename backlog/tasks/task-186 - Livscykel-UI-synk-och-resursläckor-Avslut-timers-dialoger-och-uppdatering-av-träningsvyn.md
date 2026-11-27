---
id: TASK-186
title: >-
  Livscykel, UI-synk och resursläckor - Avslut, timers, dialoger och uppdatering
  av träningsvyn
status: To Do
assignee: []
created_date: '2026-11-27T15:42:11Z'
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
ordinal: 478000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Vid applikationsavslut i `MainWindow.closeEvent` väntas inte `training_view.wait_for_export()` in, schemaläggarens timer och event-filter tas inte bort, och en avbruten träningsprocess väntas inte in. `DetectionView.stop()` stoppar inte `resource_timer`, och `SettingsDialog` skapas utan `WA_DeleteOnClose`/`deleteLater()` så stängda dialoger läcker minne. Dessutom uppdateras inte `TrainingView` (datasetinfo efter ändringar i `DatasetView` och modellista efter avslutad träning), `abort_button` förblir inaktiverad för köade träningsjobb, `Alt+S` krockar mellan Dataset-fliken och Schemalägg träning, och helskärmsavslut maximerar alltid fönstret.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 `MainWindow.closeEvent` väntar in `training_view.wait_for_export()`, stoppar schemaläggare och event-filter, och `DetectionView.stop()` stoppar `resource_timer`
- [ ] #2 `SettingsDialog` frigörs ur minnet vid stängning med `WA_DeleteOnClose` eller `deleteLater()`
- [ ] #3 `TrainingView` uppdaterar datasetöversikten efter ändringar i `DatasetView`, uppdaterar modellistan efter avslutad träning och aktiverar avbrytknappen när träning köas
- [ ] #4 Snabbkommandokrocken `Alt+S` är löst och helskärmsavslut återställer fönstrets tidigare läge (normalt eller maximerat)
- [ ] #5 Enhetstester verifierar synkronisering, avbrytknapp och stängningsflöde
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 Task description completed
- [ ] #2 Code reviewed for quality, simplicity, and maintainability
- [ ] #3 All tests pass
- [ ] #4 Documentation updated
- [ ] #5 Code committed
<!-- DOD:END -->
