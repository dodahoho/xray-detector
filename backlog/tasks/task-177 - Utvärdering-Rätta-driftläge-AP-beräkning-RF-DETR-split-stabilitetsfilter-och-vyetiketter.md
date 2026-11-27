---
id: TASK-177
title: >-
  Utvärdering - Rätta driftläge, AP-beräkning, RF-DETR-split, stabilitetsfilter
  och vyetiketter
status: To Do
assignee: []
created_date: '2026-11-27T15:41:15Z'
labels: []
dependencies: []
references:
  - xray_detector/infrastructure/training/metrics.py
  - xray_detector/application/evaluation.py
  - tests/test_evaluation.py
priority: high
type: bug
ordinal: 469000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Utvärderingsrapporten ger felaktiga siffror på flera punkter: `threshold_for_recall` returnerar alltid 0.01 eftersom loopen går i stigande ordning, `_class_ap` saknar precisionshölje och `match_counts` sorterar inte efter konfidens, RF-DETR-utvärdering på `val` använder 2-vägsdelning och läcker träningsbilder, videostabiliteten räknar ofiltrerade 0.01-detektioner, och `view_labels` skapar spökvyer (`vy 3`, `vy 4`, ...) för syntetiska bilder. Dessutom skriver `save_evaluation` icke-atomiskt, `evaluate_source` saknar validering av `images_dir` och `source.kind`, och `dataset_frames` är oanvänd död kod.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 `threshold_for_recall` returnerar den högsta konfidenströskeln som når `target_recall` (inte alltid 0.01)
- [ ] #2 `_class_ap` använder monotont precisionshölje och `match_counts` sorterar filtrerade förutsägelser i fallande konfidensordning
- [ ] #3 RF-DETR-utvärdering på split `val` använder `valid`-mängden från 3-vägsdelningen utan överlapp mot `train`
- [ ] #4 `evaluate_detections` filtrerar förutsägelser på `threshold` innan `track_lengths` beräknas
- [ ] #5 `view_labels` tilldelar bara `vy 1..N` till icke-syntetiska bilder och låter syntetiska variationer ärva rotbildens vy
- [ ] #6 `save_evaluation` använder `atomic_write_json`, `evaluate_source` validerar `images_dir` och okänd `source.kind`, och död kod `dataset_frames` tas bort eller återanvänds
- [ ] #7 Enhetstester täcker samtliga korrigeringar
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 Task description completed
- [ ] #2 Code reviewed for quality, simplicity, and maintainability
- [ ] #3 All tests pass
- [ ] #4 Documentation updated
- [ ] #5 Code committed
<!-- DOD:END -->
