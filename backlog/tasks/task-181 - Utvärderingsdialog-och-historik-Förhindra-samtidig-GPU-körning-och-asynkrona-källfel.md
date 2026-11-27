---
id: TASK-181
title: >-
  Utvärderingsdialog och historik - Förhindra samtidig GPU-körning och asynkrona
  källfel
status: To Do
assignee: []
created_date: '2026-11-27T15:41:22Z'
labels: []
dependencies: []
references:
  - xray_detector/ui/training_history.py
  - xray_detector/ui/evaluation_dialog.py
priority: high
type: bug
ordinal: 473000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
I `TrainingHistoryView._on_selection_changed` återaktiveras `evaluate_button` vid varje radklick även när 0 rader är ibockade eller träning pågår, vilket kringgår GPU-spärren. I `EvaluationDialog` förblir källväljarna aktiva under körning så att `_on_evaluated` kan visa resultat mot fel källa, stängning via Stäng/Esc (`reject()`) kringgår `closeEvent` så dialogen stängs medan bakgrundskörningen fortsätter, `_fill_splits` kraschar om `runs` är tom, och stängda dialoger frigörs inte ur minnet.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Radklick i `TrainingHistoryView` aktiverar aldrig `evaluate_button` när träning pågår eller när inga körningar är ibockade
- [ ] #2 Källkontroller i `EvaluationDialog` är inaktiverade under pågående utvärdering och resultat/status använder exakt den källa som utvärderades
- [ ] #3 Stängning via Stäng-knapp eller Esc väntar in pågående utvärdering på samma sätt som fönsterstängning
- [ ] #4 `EvaluationDialog` hanterar tom `runs`-lista utan krasch och frigörs med `deleteLater()`/`WA_DeleteOnClose` när den stängs
- [ ] #5 Enhetstester verifierar knapptillstånd under träning, källbyte och dialogstängning
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 Task description completed
- [ ] #2 Code reviewed for quality, simplicity, and maintainability
- [ ] #3 All tests pass
- [ ] #4 Documentation updated
- [ ] #5 Code committed
<!-- DOD:END -->
