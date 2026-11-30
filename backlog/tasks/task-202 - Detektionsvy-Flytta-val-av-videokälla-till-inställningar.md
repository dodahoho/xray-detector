---
id: TASK-202
title: Detektionsvy - Flytta val av videokälla till inställningar
status: Done
assignee:
  - '@vibe'
created_date: '2026-11-30T13:01:00Z'
updated_date: '2026-11-30T14:12:00Z'
labels: []
dependencies: []
priority: high
type: enhancement
ordinal: 831000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Den dropdown som nu finns i övre högra hörnet av respektive videokälla kan flyttas in till Inställningar för detektionsvyn
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Källväljaren för respektive videokälla ligger i detektionsvyns inställningar och inte längre i panelens översta rad
- [x] #2 Valet fungerar som förut: UVC-kamera, videofil, Öppna videofil... och Ingen videokälla startar strömmen, och valet sparas vid stängning
- [x] #3 Väljaren kommer tillbaka till vyn när dialogen stängs, så vyn, uppspelningen och sparandet fungerar mellan gångerna
- [x] #4 Nya tester täcker att väljaren ligger i dialogen, att den syns där, att den kommer tillbaka och att ett val startar strömmen, och hela sviten går igenom
- [x] #5 docs/beteende.md och groma-beskrivningarna beskriver var källväljaren finns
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
1. settings_dialog.py: nytt kort SourceSection(FormCard) med en rad per videokälla, som lånar panelernas källväljare medan dialogen är öppen, samma mönster som DetectionModelSection (TASK-196).
2. stream_panel.py: source_combo ligger inte längre i panelens översta rad, utan blir kvar som panelens widget (gömd) och lämnas till kortet. Panelen får lämna_ och ta_tillbaka-metoder.
3. detection_view.py: källkortet läggs i _settings_sections() och after_close lämnar tillbaka både modellkortet och källväljarna innan dialogen rivs.
4. Tester: test_detection_toolbar får fall för att väljaren lämnat raden, syns i dialogen och kommer tillbaka; test_shortcuts Space-fallet byter fält till en ComboBox som finns kvar i vyn.
5. docs/beteende.md: raden och källväljarens plats.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Kortet SourceSection ägs av vyn och skapas i DetectionView.__init__ efter panelerna, som model_card (TASK-196): det syns bara i dialogen och vyn tar tillbaka det i after_close innan Qt river dialogens barn. Panelerna bygger sina källväljare som förut och lämnar dem via source_selector(), så signalen, sparandet och restore_settings är oförändrade.

Kortet visar väljarna själv: panelen håller dem gömda mellan gångerna, och hide() sätter en flagga som en layout inte rensar.

En första variant skapade kortet per dialogöppning; då kunde en anropare som slängde sektionslistan riva panelernas väljare med sig (test_class_filter föll). Kortet ägs därför av vyn.

Verifierat: uv run pytest -n 4 gav 1273 passed, 1 skipped; uv run ruff check är ren. Nya fall i tests/test_detection_toolbar.py, och Space-fallet i tests/test_shortcuts.py prövar nu upplösningsväljaren eftersom källväljaren lämnat vyn.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Valet av videokälla låg i panelens övre högra hörn och ligger nu i detektionsvyns inställningar: kortet Videokälla med en väljare per panel, direkt under modellkortet. Panelens rad visar kvar bildfrekvens, upplösning och pixelformat.

Kortet ägs av vyn och skapas efter panelerna, som modellkortet (TASK-196). Panelen bygger väljaren och lämnar den via source_selector(); signalen, sparandet och restore_settings är oförändrade, så ett annat val startar strömmen direkt och valet gäller vid nästa start. Vyn tar tillbaka kortet i after_close innan Qt river dialogens barn.

Verifierat med uv run pytest -n 4 (1274 passed, 1 skipped) och uv run ruff check (rent). Nya fall i tests/test_detection_toolbar.py visar att väljaren lämnat radens widgetar, att båda väljarna syns i dialogen, att kortet kommer tillbaka till vyn, att samma väljare används mellan två öppningar, att ett val startar strömmen och att valet sparas. En offscreen-rendering av dialogen bekräftade att kortet ritas med två väljare och att radens widgetar är [maximera, Spara markering, fps-etikett, mellanrum, upplösning, format].

Kvar att känna till: dialogen har ingen rullista och växer med korten; den var redan före den här ändringen högre än en 1080p-skärm på en del maskiner, och det är oförändrat men blir något mer märkbart. Ingen andra granskare har läst diffen; DoD 2 vilar på egen genomgång.
<!-- SECTION:FINAL_SUMMARY:END -->
