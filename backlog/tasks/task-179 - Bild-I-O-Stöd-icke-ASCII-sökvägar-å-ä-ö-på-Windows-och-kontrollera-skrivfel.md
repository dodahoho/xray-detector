---
id: TASK-179
title: >-
  Bild-I/O - Stöd icke-ASCII-sökvägar (å, ä, ö) på Windows och kontrollera
  skrivfel
status: Done
assignee: []
created_date: '2026-11-27T15:41:19Z'
updated_date: '2026-11-27T18:52:00Z'
labels: []
dependencies: []
references:
  - xray_detector/infrastructure/dataset_store/store.py
  - xray_detector/infrastructure/dataset_store/pending.py
  - xray_detector/infrastructure/dataset_store/import_dataset.py
  - xray_detector/infrastructure/dataset_store/external.py
  - xray_detector/application/evaluation.py
priority: high
type: bug
ordinal: 655000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
OpenCV:s `cv2.imread` och `cv2.imwrite` fallerar tyst på Windows för sökvägar med svenska tecken (`å`, `ä`, `ö`). Dessutom kontrolleras aldrig returvärdet från `cv2.imwrite` i `store.py` och `pending.py`, vilket gör att metadata och etikettfiler skrivs trots att PNG-filen misslyckades.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Bildläsning och bildskrivning fungerar för sökvägar med `å`, `ä`, `ö` på Windows i `dataset_store` och `evaluation`
- [x] #2 Misslyckad bildskrivning höjer ett fel i stället för att tyst skriva metadata för saknade bildfiler
- [x] #3 Enhetstester verifierar läsning och skrivning under en sökväg med svenska tecken samt felhantering vid misslyckad skrivning
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [x] #1 Task description completed
- [x] #2 Code reviewed for quality, simplicity, and maintainability
- [x] #3 All tests pass
- [x] #4 Documentation updated
- [x] #5 Code committed
<!-- DOD:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Ny modul dataset_store/image_io.py läser och skriver bilder via Path.read_bytes/write_bytes och cv2.imdecode/imencode, så sökvägar med å/ä/ö fungerar på Windows. write_image höjer OSError vid fel, och store/pending skriver label- och metadatafiler först efter bilden. Anropen i store, pending, external, import_dataset och evaluation går genom modulen.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Bild-I/O går nu genom Python:s filhantering, så svenska tecken i sökvägen fungerar och ett misslyckat skrivfel höjs i stället för att tyst skriva metadata. Verifierat med tests/test_image_io.py (7 tester) och hela sviten.
<!-- SECTION:FINAL_SUMMARY:END -->
