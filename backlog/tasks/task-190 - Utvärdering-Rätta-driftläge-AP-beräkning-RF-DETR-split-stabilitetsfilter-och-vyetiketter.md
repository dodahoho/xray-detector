---
id: TASK-190
title: >-
  Utvärdering - Rätta driftläge, AP-beräkning, RF-DETR-split, stabilitetsfilter
  och vyetiketter
status: Done
assignee:
  - '@vibe'
created_date: '2026-11-27T15:41:15Z'
updated_date: '2026-11-27T18:52:00Z'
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
- [x] #1 `threshold_for_recall` returnerar den högsta konfidenströskeln som når `target_recall` (inte alltid 0.01)
- [x] #2 `_class_ap` använder monotont precisionshölje och `match_counts` sorterar filtrerade förutsägelser i fallande konfidensordning
- [x] #3 RF-DETR-utvärdering på split `val` använder `valid`-mängden från 3-vägsdelningen utan överlapp mot `train`
- [x] #4 `evaluate_detections` filtrerar förutsägelser på `threshold` innan `track_lengths` beräknas
- [x] #5 `view_labels` tilldelar bara `vy 1..N` till icke-syntetiska bilder och låter syntetiska variationer ärva rotbildens vy
- [x] #6 `save_evaluation` använder `atomic_write_json`, `evaluate_source` validerar `images_dir` och okänd `source.kind`, och död kod `dataset_frames` tas bort eller återanvänds
- [x] #7 Enhetstester täcker samtliga korrigeringar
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
1. threshold_for_recall: returnera högsta tröskel som når target_recall (iterera alla steg, behåll sista träffen).
2. _class_ap: monotont precisionshölje över insamlade precision/recall-punkter. match_counts: sortera filtrerade förutsägelser i fallande konfidens.
3. subset_images: ta family och använd valid från train_val_test_split för rfdetr; evaluate_run skickar run.family.
4. evaluate_detections: filtrera på threshold före track_lengths (ny helper filtered()).
5. view_labels: bara icke-syntetiska bilder får vy 1..N; syntetiska ärver rotbildens vy.
6. save_evaluation använder atomic_write_json; evaluate_source validerar images_dir och okänd source.kind; ta bort död dataset_frames.
7. Uppdatera/addera enhetstester i tests/test_evaluation.py och tests/test_dataset_store.py.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
threshold_for_recall returnerar den högsta tröskeln som når target_recall. _class_ap använder ett monotont precisionshölje och match_counts sorterar filtrerade förutsägelser i fallande konfidens. subset_images tar family och använder valid från 3-vägsdelningen för rfdetr. evaluate_detections filtrerar på threshold före track_lengths. view_labels ger bara originalbilder vy 1..N och låter syntetiska bilder ärva rotbildens vy. save_evaluation använder atomic_write_json, evaluate_source validerar images_dir och source.kind, och döda dataset_frames är borttagen.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Utvärderingsrapporten visar rätt driftläge, AP, RF-DETR-delmängd, stabilitet och vyetiketter, och rapporten skrivs atomiskt med validerade källor. Verifierat med tests/test_evaluation.py och tests/test_dataset_store.py samt hela sviten.
<!-- SECTION:FINAL_SUMMARY:END -->
