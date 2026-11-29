---
id: TASK-194
title: Detektion - Ställ in detektionsytan i inställningarna
status: Done
assignee:
  - '@vibe'
created_date: '2026-11-29T14:42:00Z'
updated_date: '2026-11-29T14:55:00Z'
labels: []
dependencies: []
references:
  - xray_detector/ui/settings_dialog.py
  - xray_detector/ui/detection_view.py
  - xray_detector/ui/stream_panel.py
modified_files:
  - xray_detector/ui/settings_dialog.py
  - xray_detector/ui/detection_view.py
  - xray_detector/ui/stream_panel.py
  - xray_detector/ui/video_settings.py
  - tests/test_detection_region.py
  - docs/beteende.md
priority: medium
type: feature
ordinal: 483000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
TASK-193 lade ytan i strömpanelens rad med knapparna Yta och Rensa, vilket gör GUI:t tyngre. Inställningen hör hemma i detektionsvyns inställningar tillsammans med tröskeln och klassmärket: top-left (x, y) och storlek (bredd, höjd) i bildens pixlar, med en kryssruta som ger båda bildkällorna exakt samma yta. Det ska fortfarande gå att rita ytan direkt i bilden, men från dialogen, och dialogen ska komma tillbaka med de nya värdena ifyllda när rektangeln är ritad.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 Detektionsytan ställs in i detektionsvyns inställningsdialog med top-left (x, y) och storlek (bredd, höjd) i bildens pixlar
- [x] #2 En kryssruta ger båda bildkällorna exakt samma yta; utan kryssrutan ställs varje bildkälla in för sig
- [x] #3 Knappen Rita i bilden stänger dialogen och sätter panelen i markeringsläge; när rektangeln är ritad öppnas dialogen igen med de nya värdena ifyllda
- [x] #4 Ytan kan tas bort från dialogen och då används hela bilden igen
- [x] #5 Enhetstester verifierar fälten, kryssrutan, ritflödet och att ytan fortfarande styr detektion och fångst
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
1. RegionSection i settings_dialog.py: kryssruta för samma yta, x/y/bredd/höjd per bildkälla och knapparna Rita i bilden/Rensa.
2. video_settings.py: spara och läs flaggan för samma yta.
3. StreamPanel: ta bort Yta/Rensa ur raden och exponera start/stopp av markeringsläget samt bildens storlek.
4. DetectionView: bygger sektionen, håller den delade ytan, startar markeringen och öppnar dialogen igen när ytan är ritad.
5. Tester och dokumentation uppdateras.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
Detektionsytan ligger nu i RegionSection i detektionsvyns inställningar: X, Y, Bredd och Höjd i bildens pixlar, en kryssruta för samma yta i båda panelerna och knapparna Rita i bilden/Rensa yta. Rita i bilden stänger dialogen via before_open i settings_button, sätter panelen i markeringsläge och vyn öppnar dialogen igen när region_selected har gett en yta. Knapparna Yta och Rensa är borta ur strömpanelens rad. Den delade ytan kopieras mellan panelerna i DetectionView._on_region_changed och flaggan sparas i detection/region_shared. Verifierat med tests/test_detection_region.py (33 tester), hela sviten 1199 passed, 1 skipped, ruff check, samt en manuell körning av hela ritflödet som gav dialogen tillbaka med (16, 12, 16, 12).
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Detektionsytan ställs nu in i detektionsvyns inställningar: X, Y, bredd och höjd i bildens pixlar, med en kryssruta för samma yta i båda bildkällorna. Rita i bilden stänger dialogen, sätter panelen i markeringsläge och öppnar dialogen igen med den ritade rektangeln ifylld; Rensa yta tar bort ytan. Knapparna Yta och Rensa är borta ur strömpanelens rad. Fälten klipps mot bildens storlek, och vid delad yta kopieras värdet till båda panelerna. Verifierat med 33 tester i tests/test_detection_region.py, hela sviten 1199 passed, 1 skipped, ruff check, och en manuell körning av hela ritflödet som gav dialogen tillbaka med (16, 12, 16, 12). Kvarvarande risk: dialogen blir cirka 290 px högre och kan behöva rulla på en liten skärm.
<!-- SECTION:FINAL_SUMMARY:END -->
