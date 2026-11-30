---
id: TASK-181
title: >-
  Utvärderingsdialog och historik - Förhindra samtidig GPU-körning och asynkrona
  källfel
status: Done
assignee: []
created_date: '2026-11-27T15:41:22Z'
updated_date: '2026-11-27T18:52:00Z'
labels: []
dependencies: []
references:
  - xray_detector/ui/training_history.py
  - xray_detector/ui/evaluation_dialog.py
priority: high
type: bug
ordinal: 653000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
I `TrainingHistoryView._on_selection_changed` återaktiveras `evaluate_button` vid varje radklick även när 0 rader är ibockade eller träning pågår, vilket kringgår GPU-spärren. I `EvaluationDialog` förblir källväljarna aktiva under körning så att `_on_evaluated` kan visa resultat mot fel källa, stängning via Stäng/Esc (`reject()`) kringgår `closeEvent` så dialogen stängs medan bakgrundskörningen fortsätter, `_fill_splits` kraschar om `runs` är tom, och stängda dialoger frigörs inte ur minnet.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Radklick i `TrainingHistoryView` aktiverar aldrig `evaluate_button` när träning pågår eller när inga körningar är ibockade
- [x] #2 Källkontroller i `EvaluationDialog` är inaktiverade under pågående utvärdering och resultat/status använder exakt den källa som utvärderades
- [x] #3 Stängning via Stäng-knapp eller Esc väntar in pågående utvärdering på samma sätt som fönsterstängning
- [x] #4 `EvaluationDialog` hanterar tom `runs`-lista utan krasch och frigörs med `deleteLater()`/`WA_DeleteOnClose` när den stängs
- [x] #5 Enhetstester verifierar knapptillstånd under träning, källbyte och dialogstängning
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
TrainingHistoryView._on_selection_changed anropar _update_check_state i stället för att sätta knappen själv, så varken ett radklick eller en pågående träning kan kringgå spärren. EvaluationDialog låser källväljarna under körningen, sparar _evaluated_source och använder den i tabell, grafer och status, väntar in körningen även i reject(), tål tom runs-lista och får WA_DeleteOnClose.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
GPU-spärren kan inte längre kringgås och dialogen visar alltid resultatet för källan som kördes. Verifierat med tests/test_evaluation.py och tests/test_evaluation_dialog.py samt hela sviten.
<!-- SECTION:FINAL_SUMMARY:END -->
