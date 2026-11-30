---
id: TASK-195
title: Detektion - Flytta och storleksändra detektionsytan i bilden
status: Done
assignee:
  - '@vibe'
created_date: '2026-11-29T22:01:00Z'
updated_date: '2026-11-29T22:21:00Z'
labels: []
dependencies: []
references:
  - xray_detector/ui/stream_panel.py
  - xray_detector/ui/detection_view.py
  - xray_detector/ui/settings_dialog.py
  - tests/test_detection_region.py
priority: medium
type: feature
ordinal: 642000
---

## Description

<!-- SECTION:DESCRIPTION:BEGIN -->
TASK-193 gav varje strömpanel en rektangulär yta som detektionen och bildfångsten begränsas till, och TASK-194 flyttade inställningen till detektionsvyns inställningsdialog. Ytan ritas med ett drag, men en yta som sitter nästan rätt går bara att ändra genom att rita en helt ny rektangel eller genom att räkna om pixlarna i dialogens fyra fält. I annoteringsvyn går en annoteringsruta att flytta med ett drag och storleksändra med handtagen i hörnen och kanterna, så samma sak saknas för detektionsytan som är ett lika direkt objekt i bilden. Det här är ett komplement till TASK-193 och TASK-194: den ritade ytan ska gå att justera direkt i videobilden, utan att gå via dialogens fält.
<!-- SECTION:DESCRIPTION:END -->

## Acceptance Criteria
<!-- AC:BEGIN -->
- [x] #1 En befintlig detektionsyta flyttas med ett drag inuti ytan och följer pekaren medan draget pågår
- [x] #2 Ytan har handtag i hörn och kanter som ändrar storlek med ett drag, och ytan blir aldrig mindre än MIN_REGION_SIZE
- [x] #3 En flyttad eller storleksändrad yta stannar innanför bilden, sparas för panelen och styr detektion och fångst direkt
- [x] #4 Ändringen slår igenom i den andra panelen när Samma yta för båda bildkällorna är ikryssad
- [x] #5 Pekaren visar vad ett drag gör, och i markeringsläget Rita i bilden ritar ett drag fortfarande en ny yta
- [x] #6 Enhetstester verifierar flytten, storleksändringen, klippningen mot bilden, pekarna och att ytan sparas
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
1. VideoDisplay i ui/stream_panel.py: lägen för idle, rita, flytta och storleksändra, handtag i hörn och kanter och en förhandsvisning av ytan under draget.
2. Samma uppdelning som i annoteringsvyn: pekaren följer vad ett drag gör, ytan klipps mot bilden och minsta storlek är MIN_REGION_SIZE.
3. StreamPanel: en flyttad eller storleksändrad yta sparas som en ritad, utan att lämna markeringsläget i onödan.
4. SettingsDialog: knappens tooltip säger att en befintlig yta går att flytta och storleksändra.
5. Tester i tests/test_detection_region.py för flytt, storleksändring, klippning, pekare, sparning och delad yta.
6. Dokumentation i docs/beteende.md.
<!-- SECTION:PLAN:END -->

## Implementation Notes

<!-- SECTION:NOTES:BEGIN -->
VideoDisplay har nu fyra lägen: idle, rita, flytta och storleksändra. Ett tryck i en befintlig yta flyttar den (pekarens plats i ytan sparas som offset, så ytan inte hoppar), ett tryck på något av de åtta handtagen i hörn och kanter ändrar storlek med MIN_REGION_SIZE som minsta mått, och ett drag i markeringsläget ritar fortfarande en helt ny yta. Under draget ritas en förhandsvisning (_preview) i stället för den sparade ytan; först vid släppet sparas ytan via region_selected, så en inställningsskrivning och en worker-uppdatering sker per drag i stället för per musrörelse. Ett tryck utan rörelse jämförs med den sparade ytan och sparar inget. Pekaren följer vad ett drag skulle göra (SizeAll, SizeFDiag, SizeBDiag, SizeHor, SizeVer och Cross i markeringsläget) via setMouseTracking. _adjustable() kräver att bilden finns kvar, så ett tryck i widgetens hörn när panelen visar ett meddelande inte startar ett drag (utan skyddet delade _to_image med noll). Handtagen ritas fyllda med SELECTED_BORDER och en mörk ram. StreamPanel._on_region_selected lämnar bara markeringsläget när det var aktivt. Verifierat med 48 tester i tests/test_detection_region.py (15 nya), hela sviten 1214 passed, 1 skipped, ruff check, samt en manuell körning med riktiga QTest-händelser: flytt gav Region(24, 18, 16, 12), storleksändring av nedre högra hörnet gav Region(16, 12, 29, 26), och den renderade bilden visar ramen med åtta handtag och dämpad bild utanför.

Oberoende granskning av ändringen gav tre fel, alla rättade: (1) det nya testet för att handtagen göms i markeringsläget läste en pixel på handtagets kantlinje i stället för i fyllningen, så det var plattformsberoende och föll under offscreen; (2) samma tests negativa kontroll jämförde en pixel som aldrig är blå i något läge och bevisade därför ingenting; (3) med fast tolerans på 8 px runt åtta handtag hade en yta som är liten på skärmen inget fritt inre, så ett drag i mitten storleksändrade i stället för att flytta. Rättningar: testet läser nu (95, 45) inne i fyllningen, _hit_handle använder _handle_tolerance(rect) = max(1, min(8, min(bredd, höjd) // 4)) så toleransen krymper med ytan, och _display_rect golvar bredd och höjd till minst 1 px så en yta mindre än en skärmpixel ändå syns och går att greppa. Nya tester: test_a_small_region_can_be_moved, test_a_region_smaller_than_a_screen_pixel_is_still_drawn och det rättade test_the_handles_are_hidden_in_selection_mode; alla tre faller om beteendet tas bort och passerar med det. Granskaren verifierade också 288 klippkombinationer, fuzz med 720 händelser, en sparning per drag och att rätt handtag träffas för alla åtta. Slutläge: 51 tester i tests/test_detection_region.py (18 nya), hela sviten 1217 passed, 1 skipped, ruff check rent, både windows- och offscreen-plattformen. Kvar: en yta vars rektangel är under cirka 8 px på skärmen kan storleksändras men inte flyttas, eftersom detektionsvyn visar hela bilden utan zoom.
<!-- SECTION:NOTES:END -->

## Final Summary

<!-- SECTION:FINAL_SUMMARY:BEGIN -->
Detektionsytan går nu att justera direkt i videobilden: ett drag inuti ytan flyttar den och åtta handtag i hörn och kanter ändrar storlek, som för en annoteringsruta i annoteringsvyn. Ytan följer pekaren under draget, eftersom en förhandsvisning ritas i stället för den sparade ytan, men sparas först när draget släpps, så en inställningsskrivning och en worker-uppdatering sker per drag. Den stannar innanför bilden och blir aldrig mindre än MIN_REGION_SIZE. Pekaren visar vad ett drag gör, handtagen göms i markeringsläget så Rita i bilden fortfarande ritar en helt ny yta, och toleransen kring handtagen krymper med ytan så en liten yta går att flytta från mitten. Sparningen per panel och den delade ytan fungerar som förut. Verifierat med 51 tester i tests/test_detection_region.py (18 nya, som alla faller om beteendet tas bort), hela sviten 1217 passed, 1 skipped, ruff check, både windows- och offscreen-plattformen, en manuell körning med riktiga QTest-händelser och en oberoende granskning som hittade tre fel som rättats och verifierats om. Kvarvarande risk: en yta vars rektangel blir under cirka 8 px på skärmen kan storleksändras men inte flyttas, eftersom detektionsvyn visar hela bilden utan zoom, och en minimal yta längst ut i bilden kan ritas 1 px utanför bildrutan.
<!-- SECTION:FINAL_SUMMARY:END -->
