---
id: TASK-182
title: >-
  Träning - Rätta manifest, RF-DETR-mått, UTF-8-logg, schemaläggning och
  BackgroundTask-race
status: Done
assignee:
  - '@vibe'
created_date: '2026-11-27T15:41:24Z'
updated_date: '2026-11-27T18:52:00Z'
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
- [x] #1 `train_task.py` använder `_metrics_path` som reserv för RF-DETR, sparar upplöst `device` i manifestet och synkroniserar `_RunState` med `EpochReporter`
- [x] #2 `TrainingWorker` använder inkrementell UTF-8-avkodning, dränerar kvarvarande stdout vid avslut och behandlar `CrashExit` som misslyckad träning
- [x] #3 Export-sen-träna-flödet är samlat i `TrainingService`, kan avbrytas under export och kan aldrig starta en ny worker medan en annan kör
- [x] #4 `BackgroundTask.wait()` returnerar först efter att `finished` har emitterats och instansen destrueras säkert på GUI-tråden
- [x] #5 Enhetstester täcker samtliga korrigeringar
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
1. train_task.py: _write_manifest använder _metrics_path som reserv; main() sparar upplöst device i args.device; fel-tillståndet sätts efter reporter.stop()/join så _RunState synkroniseras med EpochReporter.
2. trainer.py: inkrementell UTF-8-avkodare, läs kvarvarande stdout och flusha avkodaren i _on_finished, och behandla CrashExit som misslyckad träning.
3. training_service.py: start() äger export-sen-träna, is_busy()/create_worker() spärrar mot samtidiga workers, cancel() avbryter en pågående export, wait_for_export() flyttad hit; schemaläggaren använder samma flöde.
4. training_view.py: delegerar start och wait_for_export till TrainingService.
5. background_task.py: _done sätts efter finished.emit(), och instansen hålls vid liv tills GUI-tråden kvitterat finished så den destrueras där.
6. Enhetstester för samtliga punkter.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
_write_manifest använder _metrics_path som reserv, main() sparar upplöst enhet i args.device och fel-tillståndet sätts efter reporter.stop()/join. TrainingWorker avkodar UTF-8 inkrementellt, läser kvarvarande stdout och behandlar CrashExit som misslyckad träning. TrainingService.start äger export-sen-träna, is_busy/create_worker spärrar mot samtidiga jobb, cancel avbryter en pågående export och wait_for_export flyttade dit. BackgroundTask sätter _done efter finished.emit() och håller instansen vid liv tills GUI-tråden kvitterat.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Träningsprocessen skriver rätt manifest, tål delade UTF-8-tecken och kraschade processer, export-sen-träna-flödet ligger på en plats med spärr mot samtidiga jobb, och BackgroundTask destrueras säkert på GUI-tråden. Verifierat med tests/test_training_process.py, test_training_worker.py, test_training_scheduler.py och test_background_task.py samt hela sviten.
<!-- SECTION:FINAL_SUMMARY:END -->
