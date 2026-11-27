---
id: TASK-184
title: >-
  Dataset - Skydda mot filnamnskrockar, negativa klassindex, oläsbara bilder och
  samtida jobb
status: Done
assignee:
  - '@vibe'
created_date: '2026-11-27T15:42:07Z'
updated_date: '2026-11-27T18:52:00Z'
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
- [x] #1 `DatasetView` hanterar saknade eller oläsbara bildfiler utan `KeyError` och blockerar samtida muteringar medan export-, import- eller variationsjobb körs
- [x] #2 Negativa klassindex valideras med `0 <= index < len(names)` i både `store.py` och `external.py`
- [x] #3 `import_yolo`, `add_samples`, `add_variations` och `save_pending` förhindrar filnamns- och etikettkrockar
- [x] #4 `export_yolo` skriver relativa bildsökvägar i `train.txt`/`val.txt` så exporten är flyttbar, och `yolo.py` skärmar `path:` samt skriver atomiskt
- [x] #5 Enhetstester täcker saknad bild, negativa klassindex, filnamnskrockar och portabel YOLO-export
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
1. store.py load_dataset och external.py: validera 0 <= index < len(names) så ett negativt klassindex inte lindas runt till sista klassen.
2. import_dataset._file_name: undvik även krock på label-stammen (foo.jpg/foo.png delar foo.txt).
3. store.py add_samples/add_variations: välj ett ledigt img_NNNNNN-namn så importerade filer inte skrivs över.
4. export.py _write_image_list: relativa bildsökvägar så exporten är flyttbar.
5. yolo.py write_data_yaml: skärm path-värdet och skriv atomiskt.
6. pending.save_pending: ledigt grupp-id även inom samma millisekund.
7. dataset_view: _add_capture_card tål saknad/oläsbar bild, och radering/återställning/klassrensning blockeras medan export-, import- eller variationsjobb kör.
8. Enhetstester för samtliga fall.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
load_dataset och external validerar 0 <= index < len(names). import_dataset._file_name undviker krock på label-stammen. store._free_image_name ger nya bilder ett ledigt filnamn. _write_image_list skriver relativa sökvägar. write_data_yaml skärmar path som JSON-sträng och skriver via atomic_write_text. save_pending väljer ett ledigt grupp-id. DatasetView tål saknade bilder (_thumbnail_pixmap med None) och blockerar radering, återställning och klassrensning medan ett export-, import- eller variationsjobb kör.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Datasetet skyddas nu mot negativa klassindex, filnamnskrockar, oläsbara bilder och samtidiga jobb, och YOLO-exporten är flyttbar. Verifierat med tests/test_dataset_store.py, test_dataset_import.py, test_atomic_json.py, test_dataset_layout.py och test_export_split.py samt hela sviten.
<!-- SECTION:FINAL_SUMMARY:END -->
