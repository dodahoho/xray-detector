---
id: TASK-183
title: >-
  Annotering - Rätta klassöverskrivning vid markering, oklippta rutor och
  asynkron sparning
status: Done
assignee:
  - '@vibe'
created_date: '2026-11-27T15:42:06Z'
updated_date: '2026-11-27T18:52:00Z'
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
- [x] #1 Markering av en ruta i en canvas ändrar aldrig klass på rutor i andra canvasen och markerar inte vyn som ändrad utan verklig ändring
- [x] #2 Ritade och storleksändrade rutor klipps alltid inom bildens bredd och höjd, och en tom canvas döljer `ZoomOverlay` och rensar `selected`
- [x] #3 `_leave_annotation` respekterar returvärdet från `save()`, och ny fångst eller öppning från dataset väntar in pågående sparning innan ny bild laddas
- [x] #4 `closeEvent` kastar osparad pending-grupp med `discard_pending()` vid Kasta och använder `self._annotation_tab` i stället för hårdkodat index `1`
- [x] #5 Enhetstester täcker markering, koordinatklippning, dirty-tillstånd och sparningsflöde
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
1. AnnotationView._on_selection_changed: blockera class_combo-signalerna så ett radval inte skriver över klassen på rutor i andra canvasen eller smutsar ned vyn.
2. AnnotationCanvas: klipp ritade och storleksändrade rutor mot bildens mått (_clamp_to_image), och sätt dirty först när flytten/ändringen faktiskt ändrade rutan (_drag_changed).
3. AnnotationCanvas.clear(): tömmer bild, rutor, selected och döljer ZoomOverlay; används av load_captures och _on_saved.
4. AnnotationView.load_captures väntar in en pågående sparning innan nya bilder laddas.
5. MainWindow._leave_annotation respekterar save()-returvärdet; closeEvent använder discard_pending() vid Kasta och self._annotation_tab i stället för index 1.
6. Enhetstester för markering, klippning, dirty-tillstånd och sparningsflöde.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
_on_selection_changed blockerar class_combo-signalerna, så ett radval bara visar klassen. AnnotationCanvas klipper ritade och storleksändrade rutor med _clamp_to_image, sätter dirty först när _drag_changed är sant och har clear() som döljer ZoomOverlay och rensar selected. load_captures väntar in en pågående sparning. MainWindow._leave_annotation returnerar save() och closeEvent använder discard_pending() samt self._annotation_tab.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Annoteringen skriver inte längre över klasser i den andra bilden, rutorna hålls inom bilden, ett rent klick smutsar inte ned vyn och stängningsflödet kastar den osparade fångsten. Verifierat med tests/test_annotation_canvas.py, test_annotation_classes.py och test_annotation_navigation.py samt hela sviten.
<!-- SECTION:FINAL_SUMMARY:END -->
