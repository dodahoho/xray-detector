---
id: TASK-187
title: >-
  Infrastruktur - Förbättra klass-stratifiering, epokmått-parsning och
  UVC-fallback
status: Done
assignee:
  - '@vibe'
created_date: '2026-11-27T15:42:12Z'
updated_date: '2026-11-27T18:52:00Z'
labels: []
dependencies: []
references:
  - xray_detector/infrastructure/dataset_store/export.py
  - xray_detector/infrastructure/detectors/base.py
  - xray_detector/infrastructure/dataset_store/yolo.py
  - xray_detector/infrastructure/training/epoch_metrics.py
  - xray_detector/infrastructure/video/source.py
priority: low
type: enhancement
ordinal: 479000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Tre kvalitetsförbättringar i infrastrukturlagret: stratifieringen i `export.py` balanserar bara total fyllnadsgrad per split och kan lämna `val` utan exempel för sällsynta klasser; `class_names_from` och `read_classes` sorterar strängnycklar lexikografiskt och komprimerar glesa klass-dicts; `epoch_metrics.py` släpper igenom `inf` till JSON och tappar sista CSV-raden om filen saknar avslutande radbrytning; `UvcSource._open` tappar vald `VideoMode`-upplösning i den sista `CAP_DSHOW`-fallbacken.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Stratifieringen i `export.py` tar hänsyn till per-klass-antal per split så sällsynta klasser fördelas jämnare mellan `train` och `val`
- [x] #2 `class_names_from` och `read_classes` sorterar numeriska nycklar numeriskt och hanterar glesa/1-baserade dicts korrekt
- [x] #3 `epoch_metrics.py` avvisar icke-ändliga tal (`inf`/`-inf`) med `math.isfinite` och stöder flush av sista raden vid EOF utan avslutande radbrytning
- [x] #4 `UvcSource._open` applicerar vald `VideoMode`-upplösning även vid ren `CAP_DSHOW`-fallback
- [x] #5 Enhetstester täcker samtliga förbättringar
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
1. export.py: _assign tar hänsyn till per-klass-antal per split, så en sällsynt klass hamnar i både train och val.
2. domain/dataset.py: names_from_dict sorterar numeriskt och behåller platsen för glesa/1-baserade dicts; class_names_from och read_classes använder den.
3. epoch_metrics.py: _number avvisar icke-ändliga tal med math.isfinite; MetricsTail.read_new_rows(final=True) flushar sista raden vid EOF utan radbrytning.
4. source.py: UvcSource applicerar vald VideoMode även i den sista CAP_DSHOW-fallbacken.
5. Enhetstester för samtliga förbättringar.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
_next_split väger in hur många av gruppens klasser delen saknar, så två sällsynta klasser hamnar i både train och val. names_from_dict sorterar numeriskt och behåller platsen för glesa index; class_names_from och read_classes använder den. _number avvisar icke-ändliga tal med math.isfinite och MetricsTail.read_new_rows(final=True) flushar sista raden vid EOF. UvcSource._apply_mode sätter vald upplösning och format även i den sista CAP_DSHOW-fallbacken.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Stratifieringen fördelar sällsynta klasser jämnare, klassnamnen följer indexen, epokmåtten tål inf och filer utan avslutande radbrytning, och UVC-fallbacken behåller vald upplösning. Verifierat med tests/test_dataset_import.py, test_dataset_store.py, test_model_classes.py, test_epoch_metrics.py och test_video_modes.py samt hela sviten.
<!-- SECTION:FINAL_SUMMARY:END -->
