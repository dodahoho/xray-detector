---
id: TASK-178
title: >-
  Dataset - Rätta färgaugmentering som inverterar mörka pixlar vid negativ
  ljusstyrka
status: To Do
assignee: []
created_date: '2026-11-27T15:41:17Z'
labels: []
dependencies: []
references:
  - xray_detector/infrastructure/dataset_store/augment.py
priority: high
type: bug
ordinal: 470000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
`adjust_color` använder `cv2.convertScaleAbs`, som tar absolutbeloppet före klippning till [0, 255]. När `brightness` är negativ (vilket inträffar i hälften av färgvariationerna) speglas mörka pixlar som täta röntgenobjekt upp till ljusgrått i stället för att klippas mot 0.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Negativ ljusstyrka i `adjust_color` klipper värden under 0 till 0 utan att invertera mörka pixlar
- [ ] #2 Positiv ljusstyrka och kontraständring ger oförändrat korrekt resultat klippt till [0, 255] i uint8
- [ ] #3 Enhetstest verifierar att svarta och mörka pixlar förblir 0 vid negativ `brightness`
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 Task description completed
- [ ] #2 Code reviewed for quality, simplicity, and maintainability
- [ ] #3 All tests pass
- [ ] #4 Documentation updated
- [ ] #5 Code committed
<!-- DOD:END -->
