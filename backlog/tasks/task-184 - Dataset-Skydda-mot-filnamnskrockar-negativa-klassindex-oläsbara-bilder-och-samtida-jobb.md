---
id: TASK-184
title: >-
  Dataset - Skydda mot filnamnskrockar, negativa klassindex, oläsbara bilder och
  samtida jobb
status: To Do
assignee: []
created_date: '2026-11-27T15:42:07Z'
labels: []
dependencies: []
references:
  - xray_detector/ui/dataset_view.py
  - xray_detector/infrastructure/dataset_store/store.py
  - xray_detector/infrastructure/dataset_store/external.py
  - xray_detector/infrastructure/dataset_store/import_dataset.py
  - xray_detector/infrastructure/dataset_store/export.py
  - xray_detector/infrastructure/dataset_store/yolo.py
  - xray_detector/infrastructure/dataset_store/pending.py
priority: medium
type: bug
ordinal: 476000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Flera dataintegritets- och kraschrisker finns i datasethanteringen: `DatasetView._add_capture_card` ger ohanterat `KeyError` om en bildfil saknas eller är oläsbar, och muterande åtgärder (radering, återställning, rensa klasser) körs synkront utan att blockeras av pågående bakgrundsjobb. I `dataset_store` lindas negativa klassindex (`-1`) runt till sista klassen i `store.py` och `external.py`, `import_yolo` skriver över etiketter för bilder med samma filstam (`foo.jpg`/`foo.png`), `add_samples`/`add_variations` kan krocka med importerade `img_NNNNNN.png`, `export_yolo` skriver absoluta sökvägar i `train.txt`/`val.txt`, `yolo.py` skriver oskärmad YAML-sökväg icke-atomiskt, och `save_pending` krockar inom samma millisekund.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 `DatasetView` hanterar saknade eller oläsbara bildfiler utan `KeyError` och blockerar samtida muteringar medan export-, import- eller variationsjobb körs
- [ ] #2 Negativa klassindex valideras med `0 <= index < len(names)` i både `store.py` och `external.py`
- [ ] #3 `import_yolo`, `add_samples`, `add_variations` och `save_pending` förhindrar filnamns- och etikettkrockar
- [ ] #4 `export_yolo` skriver relativa bildsökvägar i `train.txt`/`val.txt` så exporten är flyttbar, och `yolo.py` skärmar `path:` samt skriver atomiskt
- [ ] #5 Enhetstester täcker saknad bild, negativa klassindex, filnamnskrockar och portabel YOLO-export
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 Task description completed
- [ ] #2 Code reviewed for quality, simplicity, and maintainability
- [ ] #3 All tests pass
- [ ] #4 Documentation updated
- [ ] #5 Code committed
<!-- DOD:END -->
