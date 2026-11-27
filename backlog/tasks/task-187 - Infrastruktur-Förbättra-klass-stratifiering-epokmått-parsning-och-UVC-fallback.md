---
id: TASK-187
title: >-
  Infrastruktur - Förbättra klass-stratifiering, epokmått-parsning och
  UVC-fallback
status: To Do
assignee: []
created_date: '2026-11-27T15:42:12Z'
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
- [ ] #1 Stratifieringen i `export.py` tar hänsyn till per-klass-antal per split så sällsynta klasser fördelas jämnare mellan `train` och `val`
- [ ] #2 `class_names_from` och `read_classes` sorterar numeriska nycklar numeriskt och hanterar glesa/1-baserade dicts korrekt
- [ ] #3 `epoch_metrics.py` avvisar icke-ändliga tal (`inf`/`-inf`) med `math.isfinite` och stöder flush av sista raden vid EOF utan avslutande radbrytning
- [ ] #4 `UvcSource._open` applicerar vald `VideoMode`-upplösning även vid ren `CAP_DSHOW`-fallback
- [ ] #5 Enhetstester täcker samtliga förbättringar
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 Task description completed
- [ ] #2 Code reviewed for quality, simplicity, and maintainability
- [ ] #3 All tests pass
- [ ] #4 Documentation updated
- [ ] #5 Code committed
<!-- DOD:END -->
