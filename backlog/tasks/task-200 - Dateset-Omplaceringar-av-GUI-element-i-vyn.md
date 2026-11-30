---
id: TASK-200
title: Dateset - Omplaceringar av GUI element i vyn
status: Done
assignee: []
created_date: '2026-11-30T09:29:00Z'
updated_date: '2026-11-30T09:46:00Z'
labels: []
dependencies: []
modified_files:
  - xray_detector/ui/settings_dialog.py
  - xray_detector/ui/dataset_view.py
  - tests/test_dataset_variation_view.py
  - tests/test_dataset_sort.py
  - tests/test_dataset_toolbar.py
  - tests/test_settings_dialog.py
  - tests/test_form_width.py
  - docs/beteende.md
  - groma/systems/xray-detector/containers/gui-app/components/dataset-view.md
  - groma/systems/xray-detector/containers/gui-app/components/settings-dialog.md
ordinal: 829000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
1. Det är nu två rader med GUI element ovanför videofångsterna, det ska ändras så allt är på samma rad
2. Alla knappar till vänster om Inställningar förutom "Ta bort markerade" (d v s Utöka med bildvariationer, Återställ till original, Exportera COCO, Exportera YOLO, Importera, Ta bort oanvända klasser) ska flyttas in till dialogen Inställningar
3. Flytta ut Sortering från inställningar coh lägg direkt efter filtreringarna med label sortering och val nyast först / äldst först

Sammantaget ska det bli en rad med filtreringar och sortering till vänster och sedan knapparna Ta bort markerade, Inställningar samt knapp för växling av tema till höger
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
1. Samla datasetvyns rad: klass, bildtyp, datumintervall och sortering till vänster, Ta bort markerade, Inställningar och temaknappen till höger.
2. Flytta sorteringsvalet ur inställningarna till en combo i raden med etiketten Sortering; valet sparas som förut i dataset/sort_order och bygger om listan utan att läsa om datasetet.
3. Flytta Utöka med bildvariationer, Återställ till original, Exportera COCO, Exportera YOLO, Importera och Ta bort oanvända klasser till ett eget kort, DatasetActionSection, i datasetvyns inställningar; kortet lånar vyns knappar och vyn tar tillbaka dem när dialogen stängs.
4. Uppdatera testerna för raden, sorteringen och inställningsdialogen.
5. Uppdatera docs/beteende.md och groma-komponenterna dataset-view och settings-dialog.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Raden ovanför bilderna var två: en med datasetets knappar och en med filtren. Nu är det en rad: klass, bildtyp, datumintervall och Sortering till vänster, Ta bort markerade, Inställningar och temaknappen till höger. Sorteringsvalet flyttade ut ur inställningarna till en combo efter filtren (Sortering: Nyast först/Äldst först); valet sparas fortfarande i dataset/sort_order och bygger om listan ur det redan lästa datasetet, som filtren, så ingen bild läses om från disk (_on_sort_changed).

De sex övriga knapparna flyttade in i vyens inställningar i det nya kortet DatasetActionSection (Datasetåtgärder), med tre rader: utöka/återställ, exportera COCO/YOLO och importera, samt ta bort oanvända klasser. Kortet äger inga egna knappar: vyn skapar och äger dem, eftersom den slår av och på dem medan ett jobb kör, och kortet lånar dem medan dialogen är öppen. settings_button fick after_close=_detach_action_card som kopplas till dialogens finished, så knapparna är tillbaka i vyn innan Qt river dialogens barn (samma mönster som DetectionModelSection, TASK-196). DatasetSortSection togs bort, och BUTTON_GROUP_GAP med den, eftersom grupperingen i raden försvann.

Kortet använder LIST_MAX_WIDTH (640 px) i stället för FORM_MAX_WIDTH: raden med Utöka med bildvariationer och Återställ till original behöver bredden, annars klipps etiketterna (mätt 314 + 290 px plus mellanrum i den här miljöns teckenbredder). Det följer ModelSection, som redan har den bredare maxbredden för sin knapprad.

Verifiering: tests/test_dataset_toolbar.py (åtta tester: vyn har en rad och sedan bildlistan, radens ordning från Klass till temaknappen, de sex knapparna utanför raden, kortet först i dialogen, kortet synligt i dialogen, kortet tillbaka efter stängning, knapparna fungerar efter stängning) samt uppdaterade tests/test_dataset_sort.py (combon sparar valet, listar båda ordningarna, återanvänder det lästa datasetet), tests/test_settings_dialog.py och tests/test_form_width.py. Hela sviten: 1241 passed, 1 skipped; ruff utan anmärkning.

Kontrollerat utöver testerna: datasetvyn renderad med en rad (Klass, Bildtyp, Datumintervall, från/till, Sortering, stretch, Ta bort markerade, Inställningar, tema) och dialogen renderad med kortet 634x207 px där alla knappar får sin fulla bredd. Modalkedjan provad med riktig exec: inställningsdialogen är modal, och Utöka med bildvariationer inifrån den öppnar VariationDialog som synlig och klickbar ovanpå; efter stängning är kortet tillbaka hos vyn och knapparna kvar i kortet.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Datasetvyns två rader är nu en: filtren och den utflyttade väljaren Sortering till vänster, Ta bort markerade, Inställningar och temaknappen till höger. De sex andra knapparna – utöka, återställ, exportera COCO/YOLO, importera och ta bort oanvända klasser – ligger i vyens inställningar i kortet Datasetåtgärder, som lånar vyns knappar så att de fortfarande kan slås av medan ett jobb kör och kommer tillbaka när dialogen stängs. Sorteringen sparar som förut i dataset/sort_order men bygger nu om listan ur det lästa datasetet i stället för att läsa om det. Verifierat med åtta nya tester i tests/test_dataset_toolbar.py, uppdaterade sorterings-, inställnings- och breddtester, renderade bilder av vyn och dialogen, provad modalkedja med riktig exec och hela sviten (1241 passed, 1 skipped; ruff utan anmärkning). docs/beteende.md och groma-komponenterna dataset-view och settings-dialog är uppdaterade. Committad i de7e9fa.
<!-- SECTION:FINAL_SUMMARY:END -->
