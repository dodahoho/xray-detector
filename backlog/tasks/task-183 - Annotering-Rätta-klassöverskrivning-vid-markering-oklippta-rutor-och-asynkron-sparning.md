---
id: TASK-183
title: >-
  Annotering - Rätta klassöverskrivning vid markering, oklippta rutor och
  asynkron sparning
status: To Do
assignee: []
created_date: '2026-11-27T15:42:06Z'
labels: []
dependencies: []
references:
  - xray_detector/ui/annotation_view.py
  - xray_detector/ui/main_window.py
priority: medium
type: bug
ordinal: 475000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
I `AnnotationView` triggar `_on_selection_changed` signalen `currentTextChanged` på `class_combo`, vilket skriver över klassen på en markerad ruta i den andra canvasen och smutsar ned vyn vid rent klick. Ritning och storleksändring klipper inte rutor mot bildens gränser, `mouseReleaseEvent` sätter `dirty` även utan förflyttning, och tömning/sparning lämnar kvar `ZoomOverlay` och `selected`. I `MainWindow` ignorerar `_leave_annotation` returvärdet från `save()`, en ny fångst under pågående sparning kan rensas bort när föregående sparning blir klar, `closeEvent` anropar `mark_clean()` i stället för `discard_pending()`, och flikindex `1` är hårdkodat.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [ ] #1 Markering av en ruta i en canvas ändrar aldrig klass på rutor i andra canvasen och markerar inte vyn som ändrad utan verklig ändring
- [ ] #2 Ritade och storleksändrade rutor klipps alltid inom bildens bredd och höjd, och en tom canvas döljer `ZoomOverlay` och rensar `selected`
- [ ] #3 `_leave_annotation` respekterar returvärdet från `save()`, och ny fångst eller öppning från dataset väntar in pågående sparning innan ny bild laddas
- [ ] #4 `closeEvent` kastar osparad pending-grupp med `discard_pending()` vid Kasta och använder `self._annotation_tab` i stället för hårdkodat index `1`
- [ ] #5 Enhetstester täcker markering, koordinatklippning, dirty-tillstånd och sparningsflöde
<!-- AC:END -->

## Definition of Done
<!-- DOD:BEGIN -->
- [ ] #1 Task description completed
- [ ] #2 Code reviewed for quality, simplicity, and maintainability
- [ ] #3 All tests pass
- [ ] #4 Documentation updated
- [ ] #5 Code committed
<!-- DOD:END -->
