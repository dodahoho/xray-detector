---
id: TASK-203
title: Namngivning flikar
status: Done
assignee:
  - '@vibe'
created_date: '2026-11-30T13:22:00Z'
updated_date: '2026-11-30T14:12:00Z'
labels: []
dependencies: []
priority: high
type: enhancement
ordinal: 832000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
Detektion -> Detektera
Annotation -> Markera
Dataset -> Bilder
Träning -> Träna

Uppdatera även dokumentation och andra referenser som påverkas
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Flikarna heter Detektera, Markera, Bilder och Träna, och genvägarna är Alt+D, Alt+M, Alt+B och Alt+T
- [x] #2 Mnemonikbokstäverna är unika inom varje vy, så de knappar som delade bokstav med flikraden har fått en ny bokstav
- [x] #3 Testerna för flikraden, genvägarna och knapptexterna är uppdaterade och hela sviten går igenom
- [x] #4 docs/beteende.md, groma-beskrivningarna och kodkommentarerna som namnger flikarna är uppdaterade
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
1. main_window.py: flikarna blir mnemonic(Detektera, D), (Markera, M), (Bilder, B), (Träna, T); docstringarna som räknar upp flikarna uppdateras.
2. Mnemonik som krockar med de nya flikbokstäverna flyttas: Ta bort markerade B->O i datasetvyn, Importera M->P i datasetvyn, Ta bort träning B->O i träningsvyn och Schemalägg träning M->S i träningsvyn. Dialognamnens bokstäver rörs inte, eftersom dialogerna är egna fönster.
3. Tester: test_shortcuts (flikraden, Alt-bokstäverna, knappgenvägarna), test_lifecycle (Alt+B-krocken), test_dataset_selection, test_dataset_card_click och test_training_scheduler.
4. Dokumentation: docs/beteende.md (lägena, enkelt/avancerat och tangentbordstabellen), docs/arkitektur.md och app_mode.py.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Flikraden: Detektera (D), Markera (M), Bilder (B), Träna (T). Fyra knappar flyttades för att inte krocka med flikraden: Ta bort markerade B->O och Importera M->P i datasetvyn, Ta bort träning b->O och Schemalägg träning M->S i träningsvyn. Dialogernas mnemonik rördes inte, eftersom en dialog är ett eget fönster.

Uppdaterat: main_window.py, app_mode.py, dataset_view.py, training_history.py, training_view.py, detection_view.py (docstring), docs/beteende.md, groma via CLI (main-window, gui-app) samt testerna test_shortcuts, test_lifecycle, test_dataset_selection, test_dataset_card_click, test_training_scheduler och test_training_pause.

Verifierat: uv run pytest -n 4 gav 1267 passed, 1 skipped; uv run ruff check är ren.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Flikraden heter nu Detektera, Markera, Bilder och Träna med genvägarna Alt+D, Alt+M, Alt+B och Alt+T. Fyra knappar flyttades för att bokstäverna ska vara unika inom varje vy: datasetvyns Ta bort markerade B->O och Importera M->P, träningsvyns Ta bort träning b->O och Schemalägg träning M->S. Dialogernas mnemonik är orörd, eftersom en dialog är ett eget fönster.

Verifierat med uv run pytest -n 4: 1274 passed, 1 skipped, och uv run ruff check utan anmärkning. Testerna som bär beviset är test_tab_row_shows_mnemonics och test_alt_letter_switches_tab (flikraden och Alt+D/M/B/T), test_mnemonics_are_unique_per_view, test_buttons_register_their_mnemonic (Alt+O och Alt+P), test_the_schedule_button_does_not_collide_with_the_bilder_tab (Alt+S), samt knapptexterna i test_dataset_selection och test_training_scheduler.

docs/beteende.md (lägena, enkelt/avancerat och tangentbordstabellen), groma-beskrivningarna för main-window och gui-app via CLI, och kodkommentarerna är uppdaterade. Ingen andra granskare har läst diffen; DoD 2 vilar på egen genomgång.
<!-- SECTION:FINAL_SUMMARY:END -->
