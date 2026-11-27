---
id: TASK-179
title: >-
  Bild-I/O - Stöd icke-ASCII-sökvägar (å, ä, ö) på Windows och kontrollera
  skrivfel
status: To Do
assignee: []
created_date: '2026-11-27T15:41:19Z'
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
ordinal: 471000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
OpenCV:s `cv2.imread` och `cv2.imwrite` fallerar tyst på Windows för sökvägar med svenska tecken (`å`, `ä`, `ö`). Dessutom kontrolleras aldrig returvärdet från `cv2.imwrite` i `store.py` och `pending.py`, vilket gör att metadata och etikettfiler skrivs trots att PNG-filen misslyckades.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Bildläsning och bildskrivning fungerar för sökvägar med `å`, `ä`, `ö` på Windows i `dataset_store` och `evaluation`
- [ ] #2 Misslyckad bildskrivning höjer ett fel i stället för att tyst skriva metadata för saknade bildfiler
- [ ] #3 Enhetstester verifierar läsning och skrivning under en sökväg med svenska tecken samt felhantering vid misslyckad skrivning
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 Task description completed
- [ ] #2 Code reviewed for quality, simplicity, and maintainability
- [ ] #3 All tests pass
- [ ] #4 Documentation updated
- [ ] #5 Code committed
<!-- DOD:END -->
