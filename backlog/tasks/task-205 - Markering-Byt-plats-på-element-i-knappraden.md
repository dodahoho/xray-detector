---
id: TASK-205
title: Markering - Byt plats på element i knappraden
status: Done
assignee: []
created_date: '2026-11-30T14:34:00Z'
updated_date: '2026-11-30T14:39:00Z'
labels: []
dependencies: []
references:
  - annotation-view
modified_files:
  - xray_detector/ui/annotation_view.py
  - tests/test_annotation_toolbar.py
  - docs/beteende.md
type: enhancement
ordinal: 834000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
I vyn Markering ska knapparna Spara och Avbryt byta plats med kontrollerna för att välja samt lägga till/ta bort objektklass. Alltså knapparna spara/avbryt ska vara till vänster och kontrollerna för objektklass ska vara till höger (i en egen grupp med lite padding till knappen Inställningar)
<!-- SECTION:DESCRIPTION:END -->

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
1. Byt plats i annoteringsvyns översta rad: Spara till dataset och Avbryt först till vänster, en stretch, sedan klassväljaren med + och − till höger.
2. Ge klassgruppen lite luft till Inställningar med en egen konstant, så gruppen syns för sig.
3. Nytt test i tests/test_annotation_toolbar.py som låser radens ordning och mellanrummet.
4. Uppdatera docs/beteende.md och groma-komponenten annotation-view.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Raden i annoteringsvyn är ombytt: Spara till dataset och Avbryt står först till vänster, därefter en stretch, och klassvalet – etiketten Klass:, väljaren och +/− – ligger till höger. Klassgruppen har 24 px luft (CLASS_GROUP_GAP) till Inställningar, och temaknappen står kvar sist. Samma mönster som BUTTON_GROUP_GAP i datasetvyn hade före TASK-200, och samma konstantvärde, så en grupp i en rad syns på samma sätt i båda vyerna.

Verifierat med fyra nya tester i tests/test_annotation_toolbar.py: raden börjar med Spara och Avbryt, klassgruppen följer efter stretchen med etiketten först, mellanrummet före Inställningar är CLASS_GROUP_GAP och temaknappen står efter, och i den renderade raden ligger åtgärderna till vänster om klassvalet med luften till Inställningar större än mellanrummet mellan + och −. Hela sviten: 1278 passed, 1 skipped; ruff utan anmärkning.

Kontrollerat utöver testerna: vyn renderad i 1200 px bredd (Spara 11 px, Avbryt 170 px, stretch 537 px, Klass: 794 px, väljare 829 px, + 924 px, − 966 px, luft 24 px, Inställningar 1032 px, tema 1139 px) och i 760 px bredd, där raden fortfarande ryms (radens minimum 641 px) utan att något klipps. Inställningar är avstängd i båda bilderna eftersom annoteringsvyn ännu inte har några egna inställningar; det är oförändrat.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Annoteringsvyns översta rad har bytt plats på grupperna: Spara till dataset och Avbryt står först till vänster, och klassvalet – Klass:, väljaren och +/− – ligger till höger efter en stretch, i en egen grupp med 24 px luft (CLASS_GROUP_GAP) till Inställningar. Temaknappen står kvar sist. Den fria ytan hamnar mellan åtgärderna och klassvalet, och raden ryms fortfarande i ett smalt fönster (minimum 641 px). Verifierat med fyra nya tester i tests/test_annotation_toolbar.py, renderade bilder av raden i 1200 och 760 px bredd och hela sviten (1278 passed, 1 skipped; ruff utan anmärkning). docs/beteende.md är uppdaterad i avsnittet Markera och i GUI-element; arkitekturen är oförändrad, så groma-komponenten annotation-view behövde ingen ändring. Committad i babe7f1.
<!-- SECTION:FINAL_SUMMARY:END -->
