---
id: TASK-178
title: >-
  Dataset - Rätta färgaugmentering som inverterar mörka pixlar vid negativ
  ljusstyrka
status: Done
assignee: []
created_date: '2026-11-27T15:41:17Z'
updated_date: '2026-11-27T18:52:00Z'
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
- [x] #1 Negativ ljusstyrka i `adjust_color` klipper värden under 0 till 0 utan att invertera mörka pixlar
- [x] #2 Positiv ljusstyrka och kontraständring ger oförändrat korrekt resultat klippt till [0, 255] i uint8
- [x] #3 Enhetstest verifierar att svarta och mörka pixlar förblir 0 vid negativ `brightness`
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
adjust_color klipper nu mot [0, 255] med np.clip i stället för cv2.convertScaleAbs, så en negativ ljusstyrka mörknar bilden i stället för att spegla mörka pixlar. Testerna test_negative_brightness_keeps_dark_pixels_dark och test_positive_brightness_and_contrast_are_clipped_to_uint8 verifierar båda riktningarna.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Negativ ljusstyrka klipper nu mot 0 i stället för att ta absolutbeloppet, så täta röntgenobjekt förblir mörka. Verifierat med tests/test_dataset_variations.py (34 tester) och hela sviten (1154 passed, 1 skipped).
<!-- SECTION:FINAL_SUMMARY:END -->
