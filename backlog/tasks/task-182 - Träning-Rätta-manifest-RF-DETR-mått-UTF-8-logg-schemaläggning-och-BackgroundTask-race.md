---
id: TASK-182
title: >-
  Träning - Rätta manifest, RF-DETR-mått, UTF-8-logg, schemaläggning och
  BackgroundTask-race
status: To Do
assignee: []
created_date: '2026-11-27T15:41:24Z'
labels: []
dependencies: []
references:
  - xray_detector/infrastructure/training/train_task.py
  - xray_detector/infrastructure/training/trainer.py
  - xray_detector/application/training_service.py
  - xray_detector/application/background_task.py
  - xray_detector/ui/training_view.py
priority: high
type: bug
ordinal: 474000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Flera brister finns i tränings- och bakgrundsexekveringen: `train_task.py` hårdkodar YOLO:s `results.csv` som reserv för RF-DETR, skriver begärd i stället för upplöst `device` i manifestet och muterar `_RunState` före `reporter.stop()` vid fel. `TrainingWorker` avkodar varje pipe-chunk separat (korrumperar `å`/`ä`/`ö`), dränerar inte kvarvarande stdout vid avslut och ignorerar `CrashExit`. `TrainingScheduler`/`TrainingService` kan inte avbrytas under pågående export, saknar skydd mot att skriva över en aktiv `TrainingWorker`, saknar `parent=self` och duplicerar export-sen-träna-flödet från `TrainingView`. `BackgroundTask` sätter `_done = True` före `finished.emit()` och kan destruera `QObject` på pooltråden.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 `train_task.py` använder `_metrics_path` som reserv för RF-DETR, sparar upplöst `device` i manifestet och synkroniserar `_RunState` med `EpochReporter`
- [ ] #2 `TrainingWorker` använder inkrementell UTF-8-avkodning, dränerar kvarvarande stdout vid avslut och behandlar `CrashExit` som misslyckad träning
- [ ] #3 Export-sen-träna-flödet är samlat i `TrainingService`, kan avbrytas under export och kan aldrig starta en ny worker medan en annan kör
- [ ] #4 `BackgroundTask.wait()` returnerar först efter att `finished` har emitterats och instansen destrueras säkert på GUI-tråden
- [ ] #5 Enhetstester täcker samtliga korrigeringar
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 Task description completed
- [ ] #2 Code reviewed for quality, simplicity, and maintainability
- [ ] #3 All tests pass
- [ ] #4 Documentation updated
- [ ] #5 Code committed
<!-- DOD:END -->
